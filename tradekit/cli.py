"""Command line: python -m tradekit <command> ..."""
import argparse
import json
import sys

from . import __version__, agent, buyers, dedup, hs, inquiry, load, mcp, pi, query, quote, signals, sizes


def _fail(json_mode, message):
    """One error, exit 2. In --json mode the error is JSON on stdout,
    so a script parsing stdout never chokes on plain text; otherwise
    it is the usual one line on stderr."""
    if json_mode:
        print(json.dumps({"error": message}, ensure_ascii=False))
    else:
        print(f"error: {message}", file=sys.stderr)
    return 2


class _Parser(argparse.ArgumentParser):
    json_errors = False

    def error(self, message):
        if self.json_errors:
            print(json.dumps({"error": message}, ensure_ascii=False))
            raise SystemExit(2)
        super().error(message)


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def cmd_match(a):
    seller = _json(a.profile)
    data = _json(a.buyers)
    weights = None
    if a.history and a.weights:
        return _fail(a.json, "--history and --weights are "
                     "alternatives; pick one")
    if a.weights:
        weights = buyers.check_weights(_json(a.weights))
    if a.history:
        log = sys.stderr if a.json else sys.stdout
        report = buyers.learn_weights(seller, _json(a.history))
        weights = report["weights"]
        print(f"weights from history: {report['n']} usable rows "
              f"({report['won']} won, {report['lost']} lost, "
              f"{report['gated_out']} gated out)", file=log)
        if report["fallback"]:
            print("  " + report["fallback"], file=log)
        else:
            print("  learned: " + ", ".join(
                f"{k} {v:g}" for k, v in weights.items()), file=log)
            print(f"  5-fold CV AUC: default "
                  f"{report['cv_auc_default']}, learned "
                  f"{report['cv_auc_learned']} (rows the fit did not see)", file=log)
        if a.weights_out:
            with open(a.weights_out, "w", encoding="utf-8") as f:
                json.dump(weights, f, indent=2)
                f.write("\n")
            print(f"  wrote {a.weights_out}", file=log)
    elif a.weights_out:
        return _fail(a.json, "--weights-out needs --history")
    rows = buyers.rank(seller, data, mode=a.mode, top=a.top,
                       weights=weights)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    for i, r in enumerate(rows, 1):
        print(f"{i:>2}. {r['score']:.3f}  {r['name']} ({r['country']})")
        if r["reasons"]:
            print("      " + "; ".join(r["reasons"]))
        for c in r["contacts"]:
            print(f"      {c['type']}: {c['value']}  [{c['source']}]")
    gone = buyers.excluded(seller, data)
    if gone and a.mode != "bm25":
        print(f"\n{len(gone)} filtered out: " +
              ", ".join(f"{n} ({why})" for n, why in gone[:5]) +
              (" ..." if len(gone) > 5 else ""))
        summary = buyers.excluded_summary(seller, data)
        print("excluded by reason: " +
              ", ".join(f"{why} x{n}" for why, n in summary.items()))


def cmd_dedupe(a):
    if not 0.5 <= a.threshold <= 1.0:
        return _fail(a.json, "--threshold must be between 0.5 and 1.0")
    data = _json(a.buyers)
    merged, report = dedup.dedupe(data, threshold=a.threshold)
    if a.dry_run and a.out:
        return _fail(a.json, "--dry-run writes nothing; drop --out")
    if a.out and not a.dry_run:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
            f.write("\n")
    if a.json:
        print(json.dumps({"buyers": merged, "merged_groups": report},
                         indent=2, ensure_ascii=False))
        return
    print(f"{len(data)} records in, {len(merged)} buyers out, "
          f"{len(report)} duplicate group(s) merged")
    for g in report:
        print(f"  {g['kept']}: {g['merged_from']} records "
              f"from rows {g['source_indices']} "
              f"({'; '.join(g['reasons'])})")
        if g["aliases"]:
            print("    also listed as: " + ", ".join(g["aliases"]))
        for c in g["conflicts"]:
            print("    conflict, check by hand: " + c)
    if a.dry_run:
        print("dry run: nothing written")
    elif a.out:
        print(f"wrote {a.out}")


def cmd_inquiry(a):
    text = open(a.file, encoding="utf-8").read() if a.file else sys.stdin.read()
    profile = _json(a.profile) if a.profile else None
    r = inquiry.check(text, profile=profile)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return
    print(f"score {r['score']}/100")
    for k, v in r["fields"].items():
        print(f"  {k:<10} {', '.join(v) if isinstance(v, list) else v}")
    gap = r.get("certificate_gap")
    if gap and gap["missing"]:
        print("certificate gap: buyer needs " + ", ".join(gap["missing"]) +
              ", profile holds " + (", ".join(gap["held"]) or "none") +
              " -- quoting will not fix this")
    elif gap and gap["required"]:
        print("certificates ok: " + ", ".join(gap["required"]))
    for c in r["conflicts"]:
        print(f"conflict: {c['field']} mentions "
              + " and ".join(c["values"])
              + " -- confirm which one before quoting")
    if r["missing"]:
        print("missing: " + ", ".join(r["missing"]))
    if r["missing"] or r["conflicts"]:
        print("\n" + inquiry.reply_draft(text))


def _costs(a):
    return dict(inland_total=a.inland, port_total=a.port_fees,
                freight_total=a.freight, insurance_rate=a.insurance)


def cmd_quote(a):
    if a.breakeven:
        r = quote.breakeven_qty(a.offer, a.term, a.cost, **_costs(a))
        if a.json:
            print(json.dumps(r, indent=2))
            return
        if r["possible"]:
            print(f"breakeven {r['breakeven_qty']} pcs at {r['offer_unit']} "
                  f"{r['term']}: fixed {r['fixed_total']}, contribution "
                  f"{r['contribution_unit']}/pc, profit at that qty "
                  f"{r['profit_total_at_qty']}")
        else:
            print(f"no breakeven at {r['offer_unit']} {r['term']}: "
                  f"{r['reason']} (contribution {r['contribution_unit']}/pc)")
        return
    if a.offer is not None:
        r = quote.counter(a.offer, a.term, a.cost, a.qty, **_costs(a))
        if a.json:
            print(json.dumps(r, indent=2))
            return
        print(f"offer {r['offer_unit']} {r['term']}: logistics {r['logistics_unit']}/pc, "
              f"profit {r['profit_unit']}/pc = {r['profit_total']} total ({r['margin_pct']}%)")
        return
    r = quote.ladder(a.exw, a.qty, **_costs(a))
    if a.json:
        print(json.dumps(r, indent=2))
        return
    for t in quote.TERMS:
        print(f"  {t}  {r[t]:>10.2f}")
    print(f"  (insurance {r['insurance_unit']}/pc)")


def cmd_load(a):
    hist = _json(a.history) if a.history else None
    r = load.plan(a.size, a.container, unit_kg=a.kg, history=hist)
    if a.json:
        print(json.dumps(r, indent=2))
        return
    line = f"{r['size']} in {r['container']}: {r['pcs']} pcs"
    if r["calibrated"]:
        line += f" (geometry {r['geometric_pcs']} x {r['factor']} from {r['history_n']} past loads, {r['basis']})"
    else:
        line += f" (geometry only, {r['pattern']}; no history)"
    print(line)
    if "weight_kg" in r:
        print(f"  weight {r['weight_kg']:,} kg of {r['payload_kg']:,} kg payload, limited by {r['limited_by']}")
        if r["limited_by"] == "weight":
            print(f"  volume would fit {r['volume_pcs']} pcs; weight "
                  f"caps it at {r['weight_limit_pcs']}, so "
                  f"{r['removed_for_weight']} pcs have to come off")


def cmd_hs(a):
    if a.list:
        for code, desc in hs.list_all():
            print(f"  {code}  {desc}")
        return
    rows = hs.suggest(a.description)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    if not rows:
        print("no suggestion: say what kind of tyre or tube it is "
              "(new/retreaded/used, truck/car/tractor...)")
        return
    for r in rows:
        print(f"  {r['code']}  {r['description']}  [{r['confidence']}]")
        print(f"      {r['why']}")
    print("  suggestion only, not a customs ruling; "
          "confirm the 8-10 digit code with your broker")


def cmd_size(a):
    r = sizes.info(a.size)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return
    print(f"{r['size']}: width {r['width_mm']} mm, "
          f"diameter {r['diameter_mm']} mm, rim {r['rim_in']} in")
    print("nearest on the same rim (width diff / diameter diff, mm):")
    for n in r["nearest"]:
        print(f"  {n['size']:<14} {n['width_diff_mm']:+} / "
              f"{n['diameter_diff_mm']:+}  [{n['source']}]")
    print("nearest by dimensions only; load index and rim width "
          "still have to match")


def cmd_mcp(a):
    if a.self_check:
        steps = mcp.self_check()
        for name, ok, detail in steps:
            print(f"{'ok  ' if ok else 'FAIL'} {name}"
                  + (f"  {detail}" if detail else ""))
        return 0 if all(ok for _, ok, _ in steps) else 1
    mcp.serve()
    return 0


def cmd_query(a):
    data = _json(a.file)
    if a.explain:
        con = query.connect(data)
        for line in query.explain(con):
            print(line)
        con.close()
        return
    if a.csv and a.json:
        raise ValueError("--csv and --json are alternatives; pick one")
    if a.csv and a.report == "all":
        raise ValueError("--csv needs one report, e.g. --report channel")
    r, truncated = query.truncate(query.report(data, a.report), a.limit)
    if a.csv:
        sys.stdout.write(query.to_csv(next(iter(r.values())),
                                      query.COLUMNS.get(a.report)))
        for name, (shown, total) in truncated.items():
            print(f"note: {name} truncated to {shown} of {total} rows "
                  f"(--limit {a.limit})", file=sys.stderr)
        return
    if a.json:
        if truncated:
            r = dict(r, _truncated={
                name: {"shown": shown, "total": total}
                for name, (shown, total) in truncated.items()})
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return
    for name, rows in r.items():
        print(f"[{name}]")
        if isinstance(rows, dict):
            for k, v in rows.items():
                print(f"  {k}: {v}")
        else:
            for row in rows:
                print("  " + "  ".join(f"{k}={v}" for k, v in row.items()))
        if name in truncated:
            shown, total = truncated[name]
            print(f"  ... truncated: showing {shown} of {total} rows "
                  f"(--limit {a.limit})")


def cmd_pi(a):
    html = pi.render(_json(a.order))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(html)


def cmd_agent(a):
    if a.rules:
        if a.json:
            print(json.dumps(list(agent.RULES), indent=2))
            return
        print("hard rules (a proposal that breaks one is blocked, "
              "never run; unknown action types are blocked too):")
        for r in agent.RULES:
            print(f"  {r['action']:<14} {r['rule']} "
                  f"[needs: {r['needs']}]")
        return
    text = open(a.file, encoding="utf-8").read() if a.file else None
    context = _json(a.context) if a.context else {}
    if a.profile:
        context.setdefault("certs_held", _json(a.profile).get("certs", []))
    memory = agent.Memory(a.memory) if a.memory else None
    model = agent.deepseek_model() if a.live else None
    r = agent.run(a.client, inquiry_text=text, context=context,
                  model=model, memory=memory)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False, default=str))
        return
    print(f"{r['client']} (stage: {r['stage']})")
    for step in r["plan"]:
        print(f"  next: {step['step']} -- {step['why']}")
    for b in r["blocked"]:
        print(f"  blocked: {b['action']} -- {'; '.join(b['reasons'])}")
    for e in r["errors"]:
        print(f"  error: {e}")
    if a.live:
        print(f"  model calls: {r['calls']}, est. tokens: {r['est_tokens']}")


def cmd_signal(a):
    data = _json(a.file)
    seller, rows_in = data["seller"], data["buyers"]
    rows = signals.rank(rows_in, seller, top=a.top)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    for i, r in enumerate(rows, 1):
        print(f"{i:>2}. {r['score']:>3}  {r['name']} ({r['country']}) via {r['channel']}")
        print("      " + "; ".join(r["reasons"]))
    gone = [signals.score_buyer(b, seller) for b in rows_in]
    gone = [g for g in gone if g["score"] is None]
    if gone:
        print("\nfiltered out: " + ", ".join(
            f"{g['name']} ({g['excluded']})" for g in gone))
    if rows and a.draft:
        print("\nfirst-touch draft for #1 (edit before sending):")
        print(signals.first_touch(rows[0], seller))


def build_parser(json_errors=False):
    p = _Parser(prog="tradekit")
    p.json_errors = json_errors
    p.add_argument("--version", action="version",
                   version=f"tradekit {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True,
                           parser_class=_Parser)

    m = sub.add_parser("match", help="rank buyers for your company profile")
    m.add_argument("profile")
    m.add_argument("buyers")
    m.add_argument("--mode", default="rules", choices=["rules", "bm25", "hybrid"])
    m.add_argument("--history",
                   help="JSON list of past buyers with \"won\": true/false; "
                        "refit the score weights from it before ranking")
    m.add_argument("--weights",
                   help="JSON object of score weights saved earlier "
                        "(feature -> points)")
    m.add_argument("--weights-out",
                   help="with --history: save the learned weights here")
    m.add_argument("--top", type=int, default=10)
    m.add_argument("--json", action="store_true")
    m.set_defaults(fn=cmd_match)

    q = sub.add_parser("inquiry", help="score an inquiry and draft follow-up questions")
    q.add_argument("file", nargs="?")
    q.add_argument("--json", action="store_true")
    q.add_argument("--profile",
                   help="seller profile JSON; warn if the buyer names a "
                        "certificate the profile does not hold")
    q.set_defaults(fn=cmd_inquiry)

    c = sub.add_parser("quote", help="EXW/FOB/CFR/CIF ladder, or profit on a counter-offer")
    c.add_argument("--qty", type=int,
                   help="quantity (not needed with --breakeven)")
    c.add_argument("--breakeven", action="store_true",
                   help="with --offer/--cost: smallest qty that "
                        "stops losing money at that price")
    c.add_argument("--exw", type=float, help="EXW unit price")
    c.add_argument("--offer", type=float, help="buyer's counter price per unit")
    c.add_argument("--term", default="CIF")
    c.add_argument("--cost", type=float, default=0.0, help="your unit cost (for --offer)")
    c.add_argument("--inland", type=float, default=0.0, help="trucking to port, per shipment")
    c.add_argument("--port-fees", type=float, default=0.0, help="THC, docs, customs, per shipment")
    c.add_argument("--freight", type=float, default=0.0, help="ocean freight, per shipment")
    c.add_argument("--insurance", type=float, default=0.0, help="rate, e.g. 0.003")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_quote)

    l = sub.add_parser("load", help="tyres per container")
    l.add_argument("size")
    l.add_argument("container", choices=sorted(load.CONTAINERS) + [k.lower() for k in load.CONTAINERS])
    l.add_argument("--kg", type=float, help="weight per tyre")
    l.add_argument("--history", help="JSON file of past loads")
    l.add_argument("--json", action="store_true")
    l.set_defaults(fn=cmd_load)

    i = sub.add_parser("pi", help="proforma invoice HTML from an order JSON")
    i.add_argument("order")
    i.add_argument("-o", "--out")
    i.set_defaults(fn=cmd_pi)

    h = sub.add_parser("hs", help="suggest an HS code for a tyre or tube")
    h.add_argument("description", nargs="?")
    h.add_argument("--list", action="store_true", help="print the whole table")
    h.add_argument("--json", action="store_true")
    h.set_defaults(fn=cmd_hs)

    z = sub.add_parser("size", help="tyre size dimensions and nearest sizes")
    z.add_argument("size")
    z.add_argument("--json", action="store_true")
    z.set_defaults(fn=cmd_size)

    y = sub.add_parser("query", help="SQL analytics: funnel/channel/monthly/tiers/quality")
    y.add_argument("file", help="JSON {buyers: [...], inquiries: [...]}")
    y.add_argument("--report", default="all",
                   choices=["all", "funnel", "channel", "monthly",
                            "tiers", "quality"])
    y.add_argument("--explain", action="store_true",
                   help="print EXPLAIN QUERY PLAN for the channel join")
    y.add_argument("--json", action="store_true")
    y.add_argument("--csv", action="store_true",
                   help="one report as CSV (needs --report, not all)")
    y.add_argument("--limit", type=int,
                   help="show at most N rows per report; "
                        "truncation is noted, never silent")
    y.set_defaults(fn=cmd_query)

    s2 = sub.add_parser("mcp", help="serve the tools over MCP (stdio)")
    s2.add_argument("--self-check", action="store_true",
                    help="run initialize, tools/list and one call per "
                         "tool, print ok/FAIL, then exit")
    s2.set_defaults(fn=cmd_mcp)

    g = sub.add_parser("agent", help="plan next steps for a client; "
                       "optionally let a model propose actions, checked "
                       "against the hard rules before anything runs")
    g.add_argument("client", nargs="?",
                   help="client name (not needed with --rules)")
    g.add_argument("--rules", action="store_true",
                   help="print the six hard rules and exit")
    g.add_argument("--file", help="file holding the client's latest inquiry")
    g.add_argument("--profile", help="seller profile JSON (certificates held)")
    g.add_argument("--context", help="JSON with floor_price, first_order, "
                   "deposit_received, capacity_containers_month")
    g.add_argument("--memory", help="client memory JSON file, created if absent")
    g.add_argument("--live", action="store_true",
                   help="ask the model (DEEPSEEK_API_KEY from the "
                        "environment); without it, rules only, offline")
    g.add_argument("--json", action="store_true")
    g.set_defaults(fn=cmd_agent)


    dd = sub.add_parser("dedupe", help="merge duplicate buyer records "
                        "(same company, different spellings)")
    dd.add_argument("buyers", help="buyer list JSON")
    dd.add_argument("--out", help="write the merged buyer list here")
    dd.add_argument("--dry-run", action="store_true",
                    help="report merges only, write nothing")
    dd.add_argument("--threshold", type=float, default=0.88,
                    help="name similarity needed to merge (default 0.88)")
    dd.add_argument("--json", action="store_true")
    dd.set_defaults(fn=cmd_dedupe)

    sg = sub.add_parser("signal", help="rank buyers by buying signal: "
                        "recent event + named decision maker")
    sg.add_argument("file", help="JSON {seller: {...}, buyers: [...]}")
    sg.add_argument("--top", type=int, default=10)
    sg.add_argument("--draft", action="store_true",
                    help="also draft a first-touch message for #1")
    sg.add_argument("--json", action="store_true")
    sg.set_defaults(fn=cmd_signal)

    for sub_parser in sub.choices.values():
        sub_parser.json_errors = json_errors
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in argv
    p = build_parser(json_mode)
    a = p.parse_args(argv)

    def usage(message):
        if json_mode:
            return _fail(True, message)
        p.error(message)  # exits 2

    if a.cmd == "quote" and a.offer is None and a.exw is None:
        return usage("quote needs --exw or --offer")
    if a.cmd == "quote" and a.breakeven and a.offer is None:
        return usage("--breakeven needs --offer and --cost")
    if a.cmd == "quote" and not a.breakeven and a.qty is None:
        return usage("quote needs --qty (or --breakeven)")
    if a.cmd == "agent" and not a.rules and not a.client:
        return usage("agent needs a client name (or --rules)")
    if a.cmd == "hs" and not a.list and not a.description:
        return usage("hs needs a description (or --list)")
    try:
        return a.fn(a) or 0
    except FileNotFoundError as e:
        return _fail(json_mode, f"no such file: {e.filename}")
    except json.JSONDecodeError as e:
        return _fail(json_mode,
                     f"not valid JSON ({e.msg}, line {e.lineno})")
    except KeyError as e:
        return _fail(json_mode, f"missing field: {e.args[0]}")
    except (ValueError, OSError) as e:
        return _fail(json_mode, str(e))


if __name__ == "__main__":
    main()
