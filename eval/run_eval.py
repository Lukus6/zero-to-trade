"""Offline evaluation: python eval/run_eval.py [--check]

--check compares the headline metrics against eval/baseline.json and
 exits 1 if any falls below its floor, so a change that quietly makes
matching or extraction worse fails instead of just printing a smaller
number. Floors sit just under the current scores; raising one is a
 deliberate edit to baseline.json, in the same commit as the improvement.
"""
import hashlib
import json
import math
import os
import random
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


def eval_extract_by_field():
    """Per-field precision/recall for inquiry extraction.

    The headline score can hide which field is leaking; this breaks
    tp/fp/fn out by field so a weak field (say, quantity) is visible
    instead of averaged away. Field totals sum to the headline counts.
    """
    counts = {}
    for line in open(os.path.join(ROOT, "data/inquiries.example.jsonl")):
        row = json.loads(line)
        got = _pairs(inquiry.extract(row["text"]))
        want = _pairs(row["expected"])
        for field, _val in got | want:
            counts.setdefault(field, [0, 0, 0])
        for field, _val in got & want:
            counts[field][0] += 1
        for field, _val in got - want:
            counts[field][1] += 1
        for field, _val in want - got:
            counts[field][2] += 1
    out = {}
    for field in sorted(counts):
        tp, fp, fn = counts[field]
        out[field] = (tp / (tp + fp) if tp + fp else 0.0,
                      tp / (tp + fn) if tp + fn else 0.0, tp, fp, fn)
    return out


def eval_match_shuffle_stable(seeds=(1, 7, 42)):
    """Share of (profile, seed) runs whose rules-mode top 10 is
    unchanged when the buyer list order is shuffled.

    Ranking must not depend on input order; if it drifts, the same
    list gives different answers on different days and nobody trusts
    it. Returns 1.0 when every shuffled run matches the base order.
    """
    data = json.load(open(os.path.join(ROOT, "data/buyers.example.json")))
    labels = json.load(open(os.path.join(ROOT, "eval/buyer_labels.json")))
    stable = total = 0
    for prof in labels:
        if prof.startswith("_"):
            continue
        seller = json.load(open(os.path.join(ROOT, prof)))
        base = [(r["name"], r["score"])
                for r in buyers.rank(seller, data, mode="rules", top=10)]
        for seed in seeds:
            shuffled = list(data)
            random.Random(seed).shuffle(shuffled)
            got = [(r["name"], r["score"]) for r in
                   buyers.rank(seller, shuffled, mode="rules", top=10)]
            total += 1
            stable += got == base
    return stable / total if total else 0.0


def _fingerprint(parts):
    """Short content hash over labelled-data bytes. If a score moves
    and the fingerprint moved too, the exam changed, not the code."""
    h = hashlib.sha256()
    for part in parts:
        h.update(part)
        h.update(b"\0")
    return h.hexdigest()[:12]


def _read(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return f.read()


def dataset_fingerprints():
    """One fingerprint per scored dataset, over exactly the labelled
    inputs each score is computed from."""
    labels = json.loads(_read("eval/buyer_labels.json"))
    match_parts = [_read("data/buyers.example.json"),
                   _read("eval/buyer_labels.json")]
    match_parts += [_read(p) for p in sorted(labels)
                    if not p.startswith("_")]
    return {
        "match": _fingerprint(match_parts),
        "extract": _fingerprint([_read("data/inquiries.example.jsonl")]),
        "dedupe": _fingerprint([json.dumps(
            dedup_eval.PAIRS, sort_keys=True,
            ensure_ascii=False).encode("utf-8")]),
    }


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
            "dedup_recall": dr,
            "match_shuffle_stable": eval_match_shuffle_stable()}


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
    print("  by field:")
    for field, (fp_, fr, ftp, ffp, ffn) in eval_extract_by_field().items():
        print(f"    {field:<16} precision {fp_:.2f}  recall {fr:.2f}  "
              f"(tp {ftp}, fp {ffp}, fn {ffn})")
    print(f"\nmatch shuffle stability (rules top 10, 3 seeds x 2 profiles): "
          f"{eval_match_shuffle_stable():.2f}")
    fp = dataset_fingerprints()
    print("\ndataset fingerprints (sha256[:12] of the labelled inputs; "
          "a changed fingerprint means the exam changed):")
    print("  " + ", ".join(f"{k} {v}" for k, v in fp.items()))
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
