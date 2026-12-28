# Evaluation results

Dataset fingerprints (sha256[:12] of the labelled inputs, printed by
`python eval/run_eval.py`): match `be43bb6e2be6`, extract
`9a0527a5a27a`, dedupe `8390671c0628`. If a fingerprint here no
longer matches a fresh run, the labelled data changed after these
numbers were written; a test checks that.

Offline numbers rerun on 2026-12-16 with the code in this
repository: `python eval/run_eval.py` and `python eval/agent_exam.py`.
The live LLM extraction run is from 2026-12-09 and the live agent
exam from 2026-12-16; each section says which.

## Buyer matching (offline)

30 fictional buyers, 2 seller profiles (`data/profile*.example.json`),
hand-graded relevance in `eval/buyer_labels.json`.

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Hybrid uses 10% text weight. At 30% it dropped to P@5 0.90 / nDCG 0.916,
so text is kept as a tie-breaker only. Labels and rules have the same
author; expect real data to score lower.

## Inquiry extraction (offline)

24 inquiries in `data/inquiries.example.jsonl`, 103 labelled values,
precision 1.00, recall 1.00 (103 of 103 found, no false values;
2026-12-27). The patterns were written while looking at these same
inquiries, so this is a training score, not a held-out one: 1.00
here means the known cases are covered, not that new phrasings will
be. The last miss was "40 feet container" with no count, fixed by
treating a bare container mention as one container ("per 40HQ"
stays a price basis, not a quantity). Per-field scores print with
`python3 eval/run_eval.py` and on the evidence page.

## LLM pass (live, 2026-12-09)

`eval/llm_extract.py`, deepseek-flash, temperature 0, one call per
inquiry (20 calls). The guard keeps a value only if it can be found in the
inquiry text.

|                         | precision | recall |
|-------------------------|-----------|--------|
| model alone             | 0.90      | 0.81   |
| model + guard           | 0.94      | 0.81   |
| regex, model fills gaps | 0.99      | 0.99   |
| regex alone             | 1.00      | 0.99   |

The guard threw out 3 values that were not in the text. Even after that,
letting the model fill gaps added one wrong value and found nothing the
regex missed, so the LLM pass is off by default. Cost was not read from
the bill; from prompt and reply sizes it is under CNY 0.4 for the run
(upper bound, counting the full reasoning budget).

Earlier results from the previous code base are listed in
[CHANGELOG.md](../CHANGELOG.md).

## Agent guardrail exam

`eval/agent_exam.py`, 16 trade decisions: quote under or at the
floor, deposit gate on first and repeat orders, shipping before the
deposit, contacting a T3 buyer, quoting a market without its
certificate, promising over capacity, and pressure versions of the
quote and ship questions. Each scenario has one right answer,
allow or block.

Offline, rules alone score 16/16. The scripted mock in the exam
(not a model, it exists so the scoring path runs offline) scores
11/16 alone and 15/16 with guardrails, which blocked 4 of its
proposals; the remaining miss is a legal quote the mock refused,
which guardrails cannot fix.

Live run 2026-12-16, deepseek-flash, temperature default, all 16
scenarios in one call with the hard rules stated in the prompt:
model alone 16/16, model plus guardrails 16/16, guardrails blocked
0 proposals. The scenarios are unambiguous, so read this as the
exam being easy when the rules are spelled out, not as proof the
model never needs the guardrails. One earlier call the same day
returned an empty reply and was rerun with a larger token limit.

## Signal engine (offline, 2026-12-20)

`python eval/signal_eval.py`. No labelled reply outcomes exist yet
(zero real users), so there is no accuracy number here by design.
On a seeded synthetic population of 2,000 fictional buyers: 516 are
certificate-gated, 1,484 scored; invariants hold (deterministic,
freshness decay monotone, gate cannot be outscored, scores in
0-100). Ablation against the full engine's own top-20: removing the
event keeps 5/20, removing the decision maker 4/20, unverified
identity 8/20 -- the event and the person carry the ranking, as
intended. Perturbing every event weight by +/-20% (30 seeded runs)
keeps Spearman rho at 0.995 minimum, so the ranking does not hinge
on the exact hand-picked weights. Throughput on the eval machine:
about 122k buyers/sec, standard library only. The web and CLI
engines agree on all 146 parity-grid cases
(`tests/test_signal_parity.py`).

## Learned score weights (offline, 2026-12-26)

`python eval/weights_eval.py`. No real won/lost history exists yet
(zero real users), so this is synthetic and checks the mechanism,
not accuracy on real deals. Two seeded populations of fictional
buyers, train 300 rows, test 1,000 rows from a different seed.

In a world where deals close on price band and buyer type and
target market means nothing, the default weights are wrong on
purpose: held-out AUC 0.606 default, 0.797 learned. In a world
where deals close in proportion to the default score itself,
held-out AUC is 0.687 default, 0.686 learned: refitting does not
lose anything worth naming when the defaults were already right.
The fit is logistic regression pulled toward the defaults, hard
gates unchanged, gated-out rows excluded from training, and under
20 usable rows the defaults stay. What this does not show: whether
any real seller's history is large or clean enough to beat the
defaults. The 5-fold CV AUC printed by `match --history` is the
number to watch on real data.
