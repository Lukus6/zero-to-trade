"""Signal-based prospecting: the right event + the right person.

Platforms sell traffic: you wait for inquiries, or pay to be seen.
This module ranks buyers the other way round. A buyer is worth a
first touch when two things are true at the same time:

1. Something just changed there -- a new branch, a bigger warehouse,
   a purchasing hire, a lost agency, a new fleet. Change creates a
   buying window; a static company list does not.
2. You can name the decision maker and say how you know.

Scoring is deterministic rules, not a model guess, so every point
can be explained to the person who has to send the message.
Certificates stay a hard gate, same as `match`: if the buyer needs
a certificate the seller does not hold, no signal fixes that.
"""
from datetime import date

# Buying-window strength by event type. Expansion and people changes
# open budgets; awards and press mentions mostly do not.
EVENT_WEIGHT = {
    "new_branch": 30,
    "warehouse_expansion": 30,
    "purchasing_hire": 28,
    "agency_change": 26,
    "fleet_expansion": 26,
    "new_tender": 24,
    "funding": 18,
    "award": 6,
    "press": 4,
}

FRESH_DAYS = 90          # events older than this are history, not signal
DECISION_ROLES = ("owner", "director", "purchasing", "procurement",
                  "import", "general manager", "founder")


def _days_ago(event_date, today):
    if isinstance(event_date, str):
        event_date = date.fromisoformat(event_date)
    return (today - event_date).days


def score_buyer(buyer, seller, today=None):
    """Score one buyer 0-100 with reasons. Returns dict; score None
    means hard-excluded (certificate gate), with the reason given."""
    today = today or date.today()
    held = {c.upper() for c in seller.get("certificates", [])}
    needed = {c.upper() for c in buyer.get("certificates_needed", [])}
    missing = sorted(needed - held)
    if missing:
        return {"name": buyer["name"], "country": buyer.get("country", ""),
                "score": None, "excluded": "needs " + ", ".join(missing),
                "reasons": []}

    score, reasons = 0, []

    # 1. The event: type strength, decayed by age.
    ev = buyer.get("event") or {}
    weight = EVENT_WEIGHT.get(ev.get("type"), 0)
    age = _days_ago(ev["date"], today) if ev.get("date") else None
    if weight and age is not None and 0 <= age <= FRESH_DAYS:
        pts = round(weight * (1 - age / (FRESH_DAYS * 2)))
        score += pts
        reasons.append(f"{ev['type'].replace('_', ' ')} {age}d ago (+{pts})")
    elif weight:
        reasons.append(f"event too old ({age}d) (+0)")

    # 2. The person: a named decision maker beats a generic inbox.
    person = buyer.get("decision_maker") or {}
    role = (person.get("role") or "").lower()
    if person.get("name") and any(r in role for r in DECISION_ROLES):
        score += 25
        reasons.append(f"decision maker named: {person['role']} (+25)")
        if person.get("verified"):
            score += 10
            reasons.append("identity verified from a public source (+10)")
    elif person.get("name"):
        score += 8
        reasons.append(f"contact named, role unclear: {person.get('role','?')} (+8)")
    else:
        reasons.append("no named decision maker (+0)")

    # 3. Fit: category and market the seller actually serves.
    cats = {c.lower() for c in seller.get("categories", [])}
    if (buyer.get("category") or "").lower() in cats:
        score += 20
        reasons.append(f"category fit: {buyer['category']} (+20)")
    markets = {m.lower() for m in seller.get("target_markets", [])}
    if (buyer.get("country") or "").lower() in markets:
        score += 15
        reasons.append(f"target market: {buyer['country']} (+15)")

    return {"name": buyer["name"], "country": buyer.get("country", ""),
            "score": min(score, 100), "excluded": None,
            "reasons": reasons,
            "event": ev, "decision_maker": person,
            "channel": buyer.get("channel", "email")}


def rank(buyers, seller, today=None, top=None):
    """Ranked, non-excluded buyers, best signal first."""
    rows = [score_buyer(b, seller, today=today) for b in buyers]
    rows = [r for r in rows if r["score"] is not None]
    rows.sort(key=lambda r: -r["score"])
    return rows[:top] if top else rows


def first_touch(row, seller):
    """Draft a first-touch message from the signal itself.

    Rules baked in from practice: reference the event (proof you did
    homework), confirm category fit, ask for WhatsApp, never quote
    a price in message one -- a price with no spec just gets shopped
    around. The draft is for a human to edit and send.
    """
    person = row.get("decision_maker") or {}
    ev = row.get("event") or {}
    greet = f"Hi {person['name'].split()[0]}," if person.get("name") else "Hi,"
    hook = {
        "new_branch": "saw you opened a new branch",
        "warehouse_expansion": "saw you expanded your warehouse",
        "purchasing_hire": "saw your team is growing its purchasing side",
        "agency_change": "saw your distribution setup is changing",
        "fleet_expansion": "saw your fleet is growing",
        "new_tender": "saw your recent tender notice",
    }.get(ev.get("type"), "came across your company")
    product = seller.get("product", "truck tyres (TBR)")
    return (
        f"{greet} {hook} -- congratulations. "
        f"We supply {product} to distributors in {row.get('country','your market')} "
        f"and work container by container. "
        f"Is {product.split('(')[0].strip()} something your team buys direct? "
        f"If yes, happy to share specs and a first-container quote on WhatsApp."
    )
