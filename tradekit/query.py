"""SQL analytics over inquiry/buyer data (SQLite, standard library only).

The point is answering the questions a seller actually asks every week --
where do inquiries drop out of the funnel, which channel brings buyers who
reach a quote, are we growing month over month, who are the top buyers --
with real SQL: CTEs, multi-table joins, GROUP BY aggregation, window
functions (RANK / LAG / NTILE), indexes with EXPLAIN QUERY PLAN, and
data-quality checks (nulls, duplicates, anomalies) run before any number
is trusted.

Input JSON shape:
  {"buyers": [{"id": 1, "name": "...", "country": "Kenya",
               "channel": "website"}, ...],
   "inquiries": [{"id": 1, "buyer_id": 1, "month": "2026-11",
                  "stage": "inquiry|quoted|negotiating|won|lost",
                  "qty_pcs": 500, "amount_usd": 42000}, ...]}
qty_pcs / amount_usd may be null; quality() reports that instead of
silently averaging over holes.
"""
import csv
import io
import sqlite3

STAGES = ("inquiry", "quoted", "negotiating", "won", "lost")

SCHEMA = """
CREATE TABLE buyers (
  id INTEGER PRIMARY KEY, name TEXT, country TEXT, channel TEXT);
CREATE TABLE inquiries (
  id INTEGER PRIMARY KEY, buyer_id INTEGER REFERENCES buyers(id),
  month TEXT, stage TEXT, qty_pcs INTEGER, amount_usd REAL);
CREATE INDEX idx_inq_buyer ON inquiries(buyer_id);
CREATE INDEX idx_inq_month_stage ON inquiries(month, stage);
CREATE INDEX idx_buyers_channel ON buyers(channel);
"""


def connect(data):
    """Load buyers/inquiries JSON into an in-memory SQLite database."""
    if not isinstance(data, dict) or "buyers" not in data \
            or "inquiries" not in data:
        raise ValueError("input must be {buyers: [...], inquiries: [...]}")
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    con.executemany(
        "INSERT INTO buyers VALUES (:id, :name, :country, :channel)",
        [{k: b.get(k) for k in ("id", "name", "country", "channel")}
         for b in data["buyers"]])
    con.executemany(
        "INSERT INTO inquiries VALUES "
        "(:id, :buyer_id, :month, :stage, :qty_pcs, :amount_usd)",
        [{k: i.get(k) for k in
          ("id", "buyer_id", "month", "stage", "qty_pcs", "amount_usd")}
         for i in data["inquiries"]])
    con.commit()
    return con


def _rows(con, sql, params=()):
    return [dict(r) for r in con.execute(sql, params)]


def funnel(con):
    """Current-stage distribution (CTE). Stage is where an inquiry
    sits now, not how far it ever got, so pct is share of total."""
    return _rows(con, """
      WITH counts AS (
        SELECT stage, COUNT(*) AS n FROM inquiries GROUP BY stage),
      ordered AS (
        SELECT stage, n,
               CASE stage WHEN 'inquiry' THEN 1 WHEN 'quoted' THEN 2
                          WHEN 'negotiating' THEN 3 WHEN 'won' THEN 4
                          WHEN 'lost' THEN 5 END AS ord
        FROM counts)
      SELECT stage, n,
             ROUND(100.0 * n / NULLIF(
               (SELECT SUM(n) FROM ordered), 0), 1)
               AS pct_of_total
      FROM ordered ORDER BY ord""")


def channel(con):
    """Per-channel funnel quality: join + GROUP BY + RANK window."""
    return _rows(con, """
      SELECT b.channel,
             COUNT(DISTINCT b.id) AS buyers,
             COUNT(i.id) AS inquiries,
             COALESCE(SUM(i.stage IN ('quoted','negotiating','won')),0) AS quoted_plus,
             COALESCE(SUM(i.stage = 'won'),0) AS won,
             ROUND(100.0 * COALESCE(SUM(i.stage = 'won'),0)
                   / NULLIF(COUNT(i.id), 0), 1) AS win_pct,
             COALESCE(SUM(CASE WHEN i.stage = 'won'
                               THEN i.amount_usd END), 0) AS won_usd,
             RANK() OVER (ORDER BY
               100.0 * COALESCE(SUM(i.stage = 'won'),0) / NULLIF(COUNT(i.id), 0)
               DESC) AS win_rank
      FROM buyers b LEFT JOIN inquiries i ON i.buyer_id = b.id
      GROUP BY b.channel
      ORDER BY win_rank, b.channel""")


def monthly(con):
    """Month-over-month inquiry volume and won amount (CTE + LAG)."""
    return _rows(con, """
      WITH m AS (
        SELECT month, COUNT(*) AS inquiries,
               SUM(stage = 'won') AS won,
               COALESCE(SUM(CASE WHEN stage = 'won'
                                 THEN amount_usd END), 0) AS won_usd
        FROM inquiries GROUP BY month)
      SELECT month, inquiries, won, won_usd,
             inquiries - LAG(inquiries) OVER (ORDER BY month)
               AS inquiries_delta,
             ROUND(100.0 * (inquiries
                     - LAG(inquiries) OVER (ORDER BY month))
                   / NULLIF(LAG(inquiries) OVER (ORDER BY month), 0), 1)
               AS inquiries_mom_pct
      FROM m ORDER BY month""")


def tiers(con):
    """Buyer tiers by won amount: join + aggregate + CASE + NTILE/RANK."""
    return _rows(con, """
      WITH per_buyer AS (
        SELECT b.id, b.name, b.country, b.channel,
               COUNT(i.id) AS inquiries,
               COALESCE(SUM(i.stage = 'won'),0) AS won,
               COALESCE(SUM(CASE WHEN i.stage = 'won'
                                 THEN i.amount_usd END), 0) AS won_usd
        FROM buyers b LEFT JOIN inquiries i ON i.buyer_id = b.id
        GROUP BY b.id)
      SELECT name, country, channel, inquiries, won, won_usd,
             CASE WHEN won_usd >= 50000 THEN 'A'
                  WHEN won_usd >= 10000 THEN 'B'
                  WHEN inquiries > 0 THEN 'C' ELSE 'D' END AS tier,
             RANK() OVER (ORDER BY won_usd DESC) AS won_rank,
             NTILE(4) OVER (ORDER BY won_usd DESC) AS quartile
      FROM per_buyer ORDER BY won_usd DESC, name""")


def quality(con):
    """Data-quality checks: nulls, duplicates, orphans, anomalies."""
    checks = {
      "buyers_missing_channel":
        "SELECT COUNT(*) FROM buyers WHERE channel IS NULL OR channel=''",
      "inquiries_missing_amount":
        "SELECT COUNT(*) FROM inquiries WHERE amount_usd IS NULL",
      "inquiries_missing_qty":
        "SELECT COUNT(*) FROM inquiries WHERE qty_pcs IS NULL",
      "inquiries_unknown_stage":
        "SELECT COUNT(*) FROM inquiries WHERE stage NOT IN "
        "('inquiry','quoted','negotiating','won','lost')",
      "inquiries_orphan_buyer":
        "SELECT COUNT(*) FROM inquiries i LEFT JOIN buyers b "
        "ON b.id = i.buyer_id WHERE b.id IS NULL",
      "duplicate_buyer_names":
        "SELECT COUNT(*) FROM (SELECT name FROM buyers "
        "GROUP BY name HAVING COUNT(*) > 1)",
      "negative_or_zero_amount":
        "SELECT COUNT(*) FROM inquiries WHERE amount_usd <= 0",
      "won_without_amount":
        "SELECT COUNT(*) FROM inquiries "
        "WHERE stage = 'won' AND (amount_usd IS NULL OR amount_usd <= 0)",
    }
    return {k: con.execute(sql).fetchone()[0] for k, sql in checks.items()}


def explain(con):
    """EXPLAIN QUERY PLAN for the channel join; proves index usage."""
    plan = _rows(con, "EXPLAIN QUERY PLAN " + """
      SELECT b.channel, COUNT(i.id) FROM buyers b
      JOIN inquiries i ON i.buyer_id = b.id
      WHERE i.month = ? GROUP BY b.channel""", ("2026-11",))
    return [r["detail"] for r in plan]


REPORTS = {"funnel": funnel, "channel": channel, "monthly": monthly,
           "tiers": tiers, "quality": quality}

# Column order of each list report, so an empty report still has a
# known shape (and a CSV header) instead of collapsing to nothing.
COLUMNS = {
    "funnel": ["stage", "n", "pct_of_total"],
    "channel": ["channel", "buyers", "inquiries", "quoted_plus", "won",
                "win_pct", "won_usd", "win_rank"],
    "monthly": ["month", "inquiries", "won", "won_usd",
                "inquiries_delta", "inquiries_mom_pct"],
    "tiers": ["name", "country", "channel", "inquiries", "won",
              "won_usd", "tier", "won_rank", "quartile"],
}


def truncate(result, limit):
    """Cap each list report at limit rows.

    Returns (capped, truncated) where truncated maps report name to
    (shown, total) for every report that lost rows, so callers can
    say so instead of silently dropping the tail. The quality report
    is a dict of counts and is never truncated.
    """
    if limit is None:
        return result, {}
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")
    capped, truncated = {}, {}
    for name, rows in result.items():
        if isinstance(rows, list) and len(rows) > limit:
            capped[name] = rows[:limit]
            truncated[name] = (limit, len(rows))
        else:
            capped[name] = rows
    return capped, truncated


def report(data, name="all", limit=None):
    con = connect(data)
    try:
        if name == "all":
            full = {k: fn(con) for k, fn in REPORTS.items()}
        elif name not in REPORTS:
            raise ValueError(f"unknown report {name!r}; "
                             f"choose from {sorted(REPORTS)} or all")
        else:
            full = {name: REPORTS[name](con)}
    finally:
        con.close()
    return truncate(full, limit)[0]


def to_csv(rows, columns=None):
    """One report as CSV text, for pasting into a spreadsheet or weekly.

    List reports (funnel/channel/monthly/tiers) keep their column order;
    the quality report is a dict and becomes check,count rows. None
    becomes an empty cell, not the text "None".
    """
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    if isinstance(rows, dict):
        w.writerow(["check", "count"])
        for k, v in rows.items():
            w.writerow([k, v])
    elif rows:
        w.writerow(list(rows[0]))
        for row in rows:
            w.writerow(["" if row[k] is None else row[k] for k in rows[0]])
    elif columns:
        w.writerow(columns)
    return buf.getvalue()
