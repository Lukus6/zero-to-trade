# Architecture

zero-to-trade is one set of trade rules exposed four ways: a web
toolbox, a web workbench, a Python CLI, and an MCP server an AI client
can call. The rules live once, in `tradekit/`; every surface is a thin
shell over them. Where a surface must re-implement a rule (the signal
engine in the browser), a parity test locks the two implementations
together so they cannot drift.

```mermaid
flowchart TD
    subgraph rules["tradekit/ — the rules, stdlib only, no network"]
        SIG[signals.py<br/>buying-signal scoring]
        BUY[buyers.py + bm25.py<br/>buyer matching]
        INQ[inquiry.py<br/>inquiry extraction]
        QUO[quote.py / load.py / sizes.py<br/>CIF ladder, container load]
        HS[hs.py / pi.py / query.py<br/>HS codes, invoices, SQLite reports]
        AGT[agent.py<br/>stage planner + hard guardrails]
        MCP[mcp.py<br/>read-only MCP tools]
    end
    CLI[cli.py<br/>11 commands, --json, exit codes] --> rules
    WEB1[docs/signal.html<br/>signal toolbox] -. "JS port, parity-tested" .-> SIG
    WEB2[docs/index.html<br/>workbench, localStorage] --> rules
    CLIENT[AI client] --> MCP
    EVAL[eval/<br/>matching, extraction, agent exam,<br/>signal invariants] --> rules
    TESTS[tests/<br/>unit + parity + invariants] --> rules
    CI[GitHub Actions<br/>py3.10-3.13, eval gate,<br/>stdlib-only check, privacy scan] --> TESTS
    CI --> EVAL
```

## Design decisions, and what they cost

**Deterministic rules where money moves; models only behind a gate.**
Scoring, pricing, loading and certificate checks are plain rules with
printed reasons, because the person sending the message or the quote
has to defend the number. The one place a model may propose actions
(`agent --live`) every proposal is validated against six hard rules
before it runs, and a timeout or junk reply falls back to the rules
plan. Cost: rules need hand maintenance; the eval suite is how a rule
change proves it did not make matching or extraction worse.

**Certificates are a hard gate, never a score deduction.** A buyer who
needs SASO/SONCAP/INMETRO the seller does not hold is excluded with
the reason named, in `match`, in `signal`, and in the agent guardrails.
No signal strength or price fixes a missing certificate, so the code
refuses to pretend a low score is the same thing.

**Local-first, zero dependencies.** Python standard library only
(enforced in CI by an AST import check), no network calls in the core,
web data in the browser's localStorage. A trader's customer list is
the asset; it does not go to a platform server. Cost: no sync, no
multi-user; that is accepted, not an oversight.

**Same engine, two languages, one test.** `docs/signal.html` carries a
line-for-line JavaScript port of `tradekit/signals.py`, including
Python's half-to-even rounding (a warehouse expansion 9 days ago is
28 points, not 29). `tests/test_signal_parity.py` extracts the JS
block, runs it under node on a generated grid of 146 cases, and
compares score, exclusion and per-component points against Python.

**Freshness is a window, not a slope to zero.** Event points decay
linearly to half weight at 90 days, then drop to zero: an event older
than a quarter is history, not a buying window. The cliff is
deliberate and documented in `eval/signal_eval.py`, which also checks
decay monotonicity, determinism, gate behaviour, ablation (which
components carry the ranking) and weight sensitivity (Spearman rho
under +/-20% weight perturbation).

**Honest numbers.** Sample data is fictional (`.example` domains,
enforced by tests and a CI privacy scan for real emails/phones).
Matching and extraction labels were written by the same person as the
rules, and the README says so next to the metrics. There are zero
real users so far; nothing here claims otherwise. The code was
written with AI assistance; the business rules, the acceptance
checks and the decision of what not to build are the author's.

## Module map

| Module | Job | Notable mechanism |
|---|---|---|
| `signals.py` | rank buyers by buying signal | event weight x freshness decay, named/verified decision maker, certificate hard gate, every point explained |
| `buyers.py`, `bm25.py` | rank buyers for a seller profile | structured rules vs BM25 vs hybrid, exclusions counted by reason, contacts only with a source |
| `inquiry.py` | parse buyer inquiries | regex extraction of size/qty/port/terms/certificates, missing-field questions, certificate gap vs profile |
| `quote.py` | EXW to CIF, counter-offer, break-even | CIF insurance at 110% as a division, per-shipment costs spread over quantity |
| `load.py`, `sizes.py` | tyres per container | geometry count calibrated by median actual/geometry ratio from past loads, weight limit reported in full |
| `hs.py`, `pi.py`, `query.py` | HS suggestion, proforma invoice, inquiry analytics | totals recomputed never copied; SQLite in memory; data-quality report before win rates |
| `agent.py` | next-step planner | stage rules, optional model proposals, six hard guardrails with field-level verdict diffs |
| `mcp.py` | MCP server | read-only tools, inline JSON instead of file paths, argument validation, `--self-check` |
| `cli.py` | command surface | 11 commands, `--json` everywhere, exit codes 0/1/2, one-line errors |

## Verification

- `python -m unittest discover -s tests -t .` — unit, parity and
  invariant tests.
- `python eval/run_eval.py --check` — matching/extraction metrics
  against floors in `eval/baseline.json`; a regression exits 1.
- `python eval/agent_exam.py` — 16 guardrail scenarios, rules vs mock
  vs live model.
- `python eval/signal_eval.py` — signal invariants, decay table,
  ablation, sensitivity, throughput.
- CI runs all of the above on Python 3.10-3.13, plus the stdlib-only
  import check and the privacy scan.
