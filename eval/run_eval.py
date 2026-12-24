"""Offline evaluation: python eval/run_eval.py [--check]

--check compares the headline metrics against eval/baseline.json and
 exits 1 if any falls below its floor, so a change that quietly makes
matching or extraction worse fails instead of just printing a smaller
number. Floors sit just under the current scores; raising one is a
 deliberate edit to baseline.json, in the same commit as the improvement.
"""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tradekit import buyers, inquiry  # noqa: E402

try:
    import dedup_eval  # noqa: E402  (run as eval/run_eval.py)
except ImportError:  # imported as a module from the repo root
    import importlib.util
    _spec = importlib.util.spec_from_file_location(
        "dedup_eval", os.path.join(ROOT, "eval", "dedup_eval.py"))
    dedup_eval = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(dedup_eval)


def ndcg(rels, ideal, k):
    dcg = sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(rels[:k]))
    idcg = sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(sorted(ideal, reverse=True)[:k]))
    return dcg / idcg if idcg else 0.0


def eval_match():
    data = json.load(open(os.path.join(ROOT, "data/buyers.example.json")))
    labels = json.load(open(os.path.join(ROOT, "eval/buyer_labels.json")))
    res = {}
    for mode in ("bm25", "rules", "hybrid"):
        p5s, nd = [], []
        for prof, lab in labels.items():
            if prof.startswith("_"):
                continue
            seller = json.load(open(os.path.join(ROOT, prof)))
            ranked = buyers.rank(seller, data, mode=mode, top=len(data))
            rels = [lab.get(r["name"], 0) for r in ranked]
            p5s.append(sum(1 for r in rels[:5] if r > 0) / 5)
            nd.append(ndcg(rels, list(lab.values()), 10))
        res[mode] = (sum(p5s) / len(p5s), sum(nd) / len(nd))
    return res


def _pairs(d):
    out = set()
    for k, v in d.items():
        for x in (v if isinstance(v, list) else [v]):
            out.add((k, str(x).lower()))
    return out


def eval_extract():
    tp = fp = fn = 0
    misses = []
    rows = 0
    for line in open(os.path.join(ROOT, "data/inquiries.example.jsonl")):
        rows += 1
        row = json.loads(line)
        got = _pairs(inquiry.extract(row["text"]))
        want = _pairs(row["expected"])
        tp += len(got & want)
        fp += len(got - want)
        fn += len(want - got)
        for m in sorted(want - got):
            misses.append(("missed", m, row["text"][:60]))
        for m in sorted(got - want):
            misses.append(("extra", m, row["text"][:60]))
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    return p, r, tp, fp, fn, misses, rows


def metrics():
    """Headline numbers the baseline gate watches."""
    match = eval_match()
    p, r, *_ = eval_extract()
    dp, dr, *_ = dedup_eval.scores()
    return {"match_rules_p_at_5": match["rules"][0],
            "match_rules_ndcg10": match["rules"][1],
            "extract_precision": p,
            "extract_recall": r,
            "dedup_precision": dp,
            "dedup_recall": dr}


def check(m, baseline):
    """Return a list of failures; empty means every floor is met."""
    fails = []
    for k, floor in baseline.items():
        if k.startswith("_"):
            continue
        if k not in m:
            fails.append(f"{k}: not measured")
        elif m[k] < floor:
            fails.append(f"{k}: {m[k]:.3f} below floor {floor}")
    return fails


if __name__ == "__main__":
    print("buyer matching (2 profiles x 30 buyers, hand labels)")
    print(f"  {'mode':<8} P@5    nDCG@10")
    for mode, (p5, nd) in eval_match().items():
        print(f"  {mode:<8} {p5:.2f}   {nd:.3f}")
    p, r, tp, fp, fn, misses, rows = eval_extract()
    print(f"\ninquiry extraction ({rows} inquiries, {tp + fn} labelled values)")
    print(f"  precision {p:.2f}  recall {r:.2f}  (tp {tp}, fp {fp}, fn {fn})")
    for kind, (field, val), text in misses:
        print(f"  {kind:<6} {field}={val!r}  <- {text}")
    dp, dr, dtp, dfp, dfn, dtn = dedup_eval.scores()
    print(f"\ndedupe ({len(dedup_eval.PAIRS)} labelled synthetic pairs)")
    print(f"  precision {dp:.2f}  recall {dr:.2f}  "
          f"(tp {dtp}, fp {dfp}, fn {dfn}, tn {dtn})")

    if "--check" in sys.argv[1:]:
        baseline = json.load(open(os.path.join(ROOT, "eval/baseline.json")))
        fails = check(metrics(), baseline)
        for f in fails:
            print(f"FAIL {f}")
        print("eval gate: " + ("FAIL" if fails else "ok"))
        sys.exit(1 if fails else 0)
