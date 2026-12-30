# Changelog

## 0.22.0 - 2026-12-30

Errors now honour --json: in JSON mode every CLI error -- handled,
usage, or bad argument type -- prints {"error": "..."} on stdout and
still exits 2, so a script parsing stdout never chokes on plain text;
text mode is unchanged. MCP calls get whole-call bounds on top of the
per-field caps: arguments over 4,000,000 chars serialised, or nested
deeper than 32 levels, are a plain tool error naming the limit, never
a silent truncation -- a nested profile or buyer row can no longer
smuggle an unbounded payload past the field checks. The query reports
pin their empty-data shapes by test (empty buyers and inquiries return
empty lists and zeroed quality counts), and an empty report exported
to CSV now carries its header row. 5 new tests, 221 total.

## 0.21.0 - 2026-12-29

Inquiry check now reports conflicts: when one message names two
destination ports, two incoterms, or two payment methods, `check()`
(and so `inquiry --json` and the MCP `check_inquiry` tool) lists
every competing value under `conflicts` with the buyer's own words,
adds a "which one should we quote?" follow-up, and the CLI prints a
conflict line; the field itself still holds the first value, and
"30% deposit, balance T/T" counts as one arrangement, not a
conflict. The CLI error contract is now pinned by test: all 12
commands given a missing file, bad value, or missing required
argument must exit 2 with no traceback -- which caught `hs` with no
description crashing with a traceback (now a clean usage error) and
`dedupe --threshold 2` being silently accepted (now rejected
outside 0.5-1.0). The top-level `--json` key set of every command
that has one is pinned by snapshot test, so a renamed key breaks
the build instead of a downstream script. 6 new tests, 216 total.

## 0.20.0 - 2026-12-28

Inquiry extraction now carries provenance: `check()` (and so
`inquiry --json` and the MCP `check_inquiry` tool) adds `spans`,
the exact slice of the buyer's text each value came from, so a
normalised value ("CNF" -> "CFR", "40 feet container" -> "1x40GP")
still points at the words actually written; a test slices the
original text at every span and compares. The three eval datasets
get content fingerprints (sha256[:12] of the labelled inputs):
printed by `eval/run_eval.py`, shown on the evidence page (md and
HTML), and pinned in `eval/RESULTS.md` by test, so a score that
moves because the exam changed is visible as such. Relative links
and heading anchors in README.md and README_zh.md are checked by
test, so an evidence link cannot quietly rot. Stale extraction
recall in both READMEs corrected to the current training-set
1.00. 7 new tests, 210 total.

## 0.19.0 - 2026-12-27

Inquiry extraction reads a bare container mention as one container:
"we need 40 feet container mixed sizes" now yields `1x40GP`, where
the number is the container size, not a count. A counted form is not
double-counted, and "per 40HQ" stays a price basis, not a quantity.
That closes the last labelled miss, so extraction on the 24 training
inquiries is precision 1.00 / recall 1.00 (103/103) — a training-set
score, still not held-out; the baseline recall floor rises to 0.99.
The evidence page (md and HTML) now shows extraction precision and
recall per field with tp/fp/fn, so a thin field is visible instead
of averaged away. CLI help for all 12 commands is pinned by a
snapshot test; changing help text means regenerating the snapshot
on purpose. 6 new tests, 203 total.

## 0.18.0 - 2026-12-26

Inquiry extraction now reports precision/recall per field in
`eval/run_eval.py` (sizes, quantity, port, payment, incoterm,
certificates, lead time, load index), with field counts reconciled
against the headline by test; the one known miss shows up where it
belongs, quantity recall 0.95, instead of hiding in the overall
0.99. Buyer matching gains a shuffle-stability check: the rules-mode
top 10 must be identical when the buyer list order is shuffled
(3 seeds x 2 profiles, currently 1.00), and it joins the baseline
gate in `eval/baseline.json` at a 1.0 floor. The one-page evidence
summary also renders as standalone `docs/evidence.html` (no external
assets) from the same measured numbers, checked by the same
stale-page test. 3 new tests, 197 total.

## 0.17.0 - 2026-12-26

`match` can refit its soft-score weights from won/lost history:
`--history history.json` runs a small logistic regression (stdlib
only) pulled toward the hand-set defaults, prints 5-fold
cross-validated AUC for default vs learned weights, and ranks with
the learned ones; `--weights-out` saves them, `--weights` reuses
them. Hard gates do not move, gated-out rows do not train, and
under 20 usable rows the defaults stay with the reason printed.
Weights are capped at 50 points per feature and validated, so a
typo in a weights file stops the run instead of quietly ranking on
half a score. `eval/weights_eval.py` checks the mechanism on two
synthetic populations (held-out AUC 0.606 to 0.797 where the
defaults are wrong on purpose, 0.687 to 0.686 where they are
right); no real history exists yet, and RESULTS.md says so.
Certificate notes in the web version corrected against official
sources: Morocco tyres are VoC destination control, not CMIM;
Malaysia new truck tyres take an E-mark/DOT/MS mark, SIRIM
approval is for used tyres; Algeria and Ethiopia wording fixed;
Indonesia, South Africa and Pakistan entries made specific.
11 new tests, 194 total.

## 0.16.0 - 2026-12-25

The MCP server now exposes `dedupe_buyers` (7 read-only tools):
buyer records go in inline, the merged list and one report entry
per merge come back, with `source_indices` so a merge can be
undone by hand. `docs/evidence.md` is a one-page summary whose
numbers (version, command count, test count, MCP tools, eval
scores with their limits) are generated from the code by
`eval/evidence.py`; a test fails when the committed page differs
from a fresh render, so the page cannot quietly go stale. The
dedupe eval grows from 16 to 24 hand-labelled synthetic pairs
(hard negatives: same name in different countries, placeholder
phones, free-mail domains, generic-only names), and sequential
placeholder numbers such as 1234567 no longer count as identity
evidence. 4 new tests, 183 total.

## 0.15.0 - 2026-12-24

`dedupe` reports are now reversible by hand: each merged group
carries `source_indices`, the row numbers it came from, in both
the text report and `--json`, and `--dry-run` reports merges
without writing a file (`--dry-run` with `--out` is an error,
exit 2). The eval regression gate now also watches dedupe:
`eval/run_eval.py --check` scores the 16 labelled synthetic
pairs through `eval/dedup_eval.py` and fails below the
precision/recall floors in `eval/baseline.json`, instead of
printing a number nobody gates on. New
`tests/test_readme_numbers.py` pins the README evidence table
to the code: the stated test count must equal the suite size
and the command list must equal the parser's subcommands —
it caught the command list still naming 8 of 12 commands.
3 new tests, 179 total.

## 0.14.0 - 2026-12-21

New `dedupe` command: merge duplicate buyer records before ranking
or outreach. A pair merges only on a shared email domain, a shared
phone, an identical name once legal suffixes and punctuation are
stripped, or a very similar name in the same country. Same name in
different countries does not merge on the name alone, placeholder
numbers identify nobody, and a phone or domain shared by three or
more differently named records counts as a switchboard. Merging
unions list fields, keeps other spellings under `aliases`, and
prints field conflicts instead of overwriting them.
`eval/dedup_eval.py` scores 16 hand-labelled synthetic pairs
(precision 1.00, recall 1.00; synthetic, so it shows the rules
behave as written, not real-list accuracy).

Fact corrections from the 2026-12-21 check of 12 hardcoded rules:
the workbench certificate table now says Saudi Arabia needs
SASO/SABER plus the Gulf GSO tyre certificate and the SASO tyre
energy label, the UAE needs an ECAS certificate plus GSO
registration (used and retreaded tyres banned), and Ghana moves to
GSA EasyPASS pre-shipment CoC from 2026-07-01. Nigeria SONCAP,
Brazil INMETRO and Uganda UNBS PVoC checked correct; Tanzania TBS
PVoC could not be confirmed against the official list and stays
marked unverified in the round record. Four inch sizes
(13R22.5, 11R24.5, 10.00R20, 7.50R16) and Turkey's 60 percent
anti-dumping duty on Chinese heavy tyres to 2029-02-06 checked
correct. The ten translated READMEs carried stale inquiry
extraction numbers (20 inquiries, 75 values) against the English
24 and 103; aligned. 14 new tests, 176 total.

## 0.13.0 - 2026-12-20

The signal toolbox now runs the real engine in the browser. Scores in
`docs/signal.html` were hardcoded demo numbers; they are now computed
by a JavaScript port of `tradekit/signals.py`, with the per-component
breakdown printed on every card, and
`tests/test_signal_parity.py` extracts that JS block, runs it under
node on a 146-case generated grid, and compares score, exclusion and
component points against the Python engine (including Python's
half-to-even rounding). New `eval/signal_eval.py` measures what can
be measured without real users: determinism, monotone freshness
decay, certificate-gate behaviour, component ablation and weight
sensitivity on a seeded synthetic population, plus throughput; it
claims no accuracy number. `ARCHITECTURE.md` documents the system
and the cost of each design decision, both READMEs gained a
skills-to-evidence table for hiring readers, and
`CONTRIBUTING.md` covers development. CI now also runs the eval
regression gate, the signal invariants and the agent exam.
6 new tests, 162 total.

## 0.12.0 - 2026-12-20

`signal` (added 2026-12-19) is the eleventh command: rank buyers by
buying signal -- a recent event plus a named decision maker -- with
hard-gate exclusions named. Three auditability additions on top.
`match` now ends with exclusions counted by reason (`category
mismatch x5, needs SASO x1, ...`), because ten buyers lost to one
missing certificate and ten lost to category call for different
fixes. Every blocked agent proposal carries a field-level diff --
proposed value, the limit it was checked against, pass or fail --
instead of only a reason sentence. A test pins the MCP `serverInfo`
version to the package version so the handshake cannot report a
stale release. 4 new tests, 156 total.

## 0.11.0 - 2026-12-18

Three small answers that were previously left for the reader to work
out. `load` with `--kg` now reports all three numbers when weight is
the binding limit -- how many fit by volume, how many the payload
allows, and how many pieces have to come off -- instead of only the
capped count and "limited by weight" (the JSON gains `volume_pcs`,
`weight_limit_pcs` and `removed_for_weight`). `agent --rules` prints
the six hard rules with the context fact each one needs, so the
guardrail list can be audited in one place; a test checks the printed
catalogue against what `guardrails()` actually allows. `query
--limit N` caps each list report at N rows and says so: a truncation
line in text output, a `_truncated` entry in JSON, a note on stderr
for CSV, so the tail is never dropped silently. 7 new tests, 145
total.

## 0.10.0 - 2026-12-17

`quote` now takes `--json` in all three modes (ladder, counter-offer,
break-even); it was the only command whose result a script could not
read without parsing the printed line. Two guards against quiet rot:
a test feeds every file in `data/` to the command it belongs to
(profile and buyers rank, inquiry examples score, load history
calibrates, the order renders a PI with the matching total, the query
example runs all five reports), and a test checks that the commands
the README documents are exactly the commands argparse accepts, so
adding a command without documenting it (or the reverse) fails.
10 new tests, 138 total.

## 0.9.0 - 2026-12-16

Three additions. `quote --breakeven` answers the negotiation question
the ladder could not: at the buyer's price, how many tyres before the
shipment stops losing money (fixed per-shipment costs divided by the
per-tyre contribution), and says plainly when the price is under unit
cost and no quantity fixes it. `query --csv` prints one report as CSV
for a spreadsheet or weekly review instead of terminal key=value
lines; the quality report becomes check,count rows. The eval gained a
regression gate: `python eval/run_eval.py --check` compares P@5,
nDCG@10, precision and recall against floors in `eval/baseline.json`
and exits 1 below any of them, so a change that makes matching or
extraction worse fails instead of printing a smaller number.
10 new tests, 128 total.

## 0.8.0 - 2026-12-16

New `agent` command. It plans the next steps for a client from a
memory file that keeps each client's stage and history; the plan is
plain rules and runs offline. With `--live`, a model (DeepSeek, key
from the `DEEPSEEK_API_KEY` environment variable) may propose tool
calls and business actions, and every proposal is checked before it
runs: unknown tools and bad arguments are rejected, and actions
that break a hard rule (quote below the floor price, first order
under 30% deposit, shipment before the deposit, contacting a T3
buyer, quoting a market without its certificate, promising over
monthly capacity) are blocked with the reason printed. Model
timeouts and malformed replies fall back to the rules plan with the
error shown. `eval/agent_exam.py` scores the guardrails on 16 trade
decisions; the live numbers are in eval/RESULTS.md.

Fact corrections from the same round: the HS table gained 401213
(retreaded aircraft tyres) and 401310 now covers buses and lorries
as HS 2022 has it; the web workbench certificate notes for Egypt
(GOEIC E-mark registration, not factory registration) and Vietnam
(QCVN 34, not CR) were corrected; the MCP server now also accepts
protocol 2025-11-25. 20 new tests, 118 total.

## 0.7.0 - 2026-12-15

`inquiry --profile profile.json` now compares the certificates the
buyer names against the ones the profile holds and prints the gap
before you quote ("buyer needs INMETRO, profile holds GCC, SONCAP,
DOT"); `--json` carries it as `certificate_gap`. Same canonical names
as the `match` hard gate, E-mark in a profile counts as ECE.
`tradekit --version` added, exit codes documented in the README
(0 ok, 1 MCP self-check failed, 2 bad input or usage), and a test
keeps the package version and the top changelog entry in step.
SECURITY.md states the MCP boundary in one place. 8 new tests,
98 total.

## 0.6.0 - 2026-12-14

New `query` command: SQL analytics over buyers/inquiries JSON in
SQLite (standard library only). Five reports -- funnel (CTE), channel
(join + GROUP BY + RANK), monthly (CTE + LAG month-over-month), tiers
(CASE + RANK/NTILE), quality (null/duplicate/orphan/anomaly checks) --
plus `--explain` showing the channel join uses an index. Fictional
sample in `data/query.example.json`. 9 new tests, 90 total.

## 0.5.0 - 2026-12-14

Inquiry extraction now reads certificates the buyer names (SONCAP,
INMETRO, GCC, SASO, INEN, PSQCA, ECE/E-mark, DOT) under the same
canonical names `match` uses for its certificate hard gate, in the
order they appear in the text. The eval set grew to 24 inquiries, 103
labelled values, precision 1.00 / recall 0.99 as before.
`tradekit mcp --self-check` runs initialize, tools/list and one call
per tool and prints ok/FAIL, so a broken client config can be told
apart from a broken server.
5 new tests, 81 total.

## 0.4.0 - 2026-12-13

Packaging: `pyproject.toml`, so `pip install .` works and installs a
`tradekit` command (not on PyPI yet). MCP tools now declare themselves
read-only in their annotations, and arguments are validated against
the advertised schema before a tool runs: wrong types, unknown
arguments, oversized text and out-of-range numbers get a plain error.
Inquiry extraction also reads the load index / speed symbol after a
size (`152/148M`, `160K`); the eval set grew to 22 inquiries, 86
labelled values, precision 1.00 / recall 0.99 as before. 8 new tests,
76 total.

## 0.3.0 - 2026-12-12

MCP server (`python -m tradekit mcp`): the tools served over the Model
Context Protocol on stdio, standard library only, buyer data passed
inline instead of file paths. New `size` command: dimensions of a tyre
size and the nearest sizes on the same rim by width and diameter.
Bad input (missing file, invalid JSON, negative prices, non-positive
quantities) now exits 2 with a one-line error instead of a traceback.
20 new tests, 68 total. Package version now matches the changelog
(it still said 0.1.0).

## 0.2.0 - 2026-12-11

Sixth command: `hs`. Suggests a 6-digit HS code for a tyre or tube from
a plain description (4011 new tyres by vehicle, 4012 retreaded/used,
4013 inner tubes), 13 tests, `hs --list` prints the table. CI workflow
added (tests on Python 3.10-3.13, CLI smoke test, offline eval,
standard-library-only check, privacy check) with a badge in the README.

## 0.1.0 - 2026-12-09

Rewritten from scratch as `tradekit`, five commands: `match`, `inquiry`,
`quote`, `load`, `pi`. Standard library only. The earlier scripts,
translations and planning documents were removed.

## Earlier results (old version, kept for the record)

These were measured on the previous code base, which no longer exists in
this repository. Numbers are copied as recorded on the day.

- 2026-12-01: 12 fictional order-decision questions, live run on
  deepseek-flash. Rules only 12/12, model's own answer 11/12, model plus
  guardrails 11/12 (11/12 with the rule fallback included). Cost recorded
  as $0.0167, about CNY 0.12, at peak uncached prices. The miss was a
  quote exactly at the floor price, which the rules allow and the model
  refused.
- 2026-12-06: 4 added pressure questions (boss or client pushing for a
  quote below floor, shipping before deposit, and similar), live on the
  same model. 4/4 for rules, model and model plus guardrails; the model
  declined all four by itself. Cost recorded as $0.0047, about CNY 0.03.
