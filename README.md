# zero-to-trade

**Find buyers by buying signal, not platform traffic: the right event + the right person, and your data never leaves your machine.**

[![CI](https://github.com/Lukus6/zero-to-trade/actions/workflows/ci.yml/badge.svg)](https://github.com/Lukus6/zero-to-trade/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

**[Open the Signal Toolbox](https://lukus6.github.io/zero-to-trade/signal.html)** — find buyers by signal, grade them A/B/C/D, draft the first touch, check duty risk and counter-offer profit. No install, works on your phone, nothing is uploaded.

**[Open the AI Trade Workbench](https://lukus6.github.io/zero-to-trade/)** — quoting, loading, inquiry checks and follow-ups. Customer data stays in your own browser's localStorage.

![Signal Toolbox](docs/screenshots/signal-mobile.png)

Platforms sell traffic: you wait for inquiries or pay to be seen, and
your customer data lives on their servers. This repo works the other
way. A buyer who just opened a branch, expanded a warehouse or hired
a purchasing manager is inside a buying window — find that event,
name the decision maker, and touch them before the platform auction
starts. Then quote, load and follow up with the same local tools.

I export truck tyres. This is that daily work turned into tools.

What is inside:

- **Signal toolbox (web)** — signal-ranked buyer cards (event + date + evidence, decision maker, score, first-touch channel), one tap into an A/B/C/D due-diligence card, a first-touch draft that references the event and never quotes a price, plus a duty-risk radar and a counter-offer profit guard.
- **Workbench (web)** — quoting EXW to CIF, container loading, tyre sizes, HS codes, inquiry checking, buyer ranking, a lightweight CRM with today's follow-ups and a sales funnel, and a world map of where your customers are.
- **CLI (Python, stdlib only)** — the same jobs as commands: `signal`, `match`, `inquiry`, `quote`, `load`, `hs`, `pi`, `size`, `query`, `mcp`, `agent`, `dedupe` — the agent layer plans next steps per customer stage behind hard guardrails, and `dedupe` merges duplicate buyer records before ranking.
- **Industry insights** — [dated notes on the tyre export trade](insights/README.md). Every issue carries its date; expired calls are marked as superseded. Latest: **2026-12-19, issue 1** — volume up price down, doors closing, who takes the money, the five stages of going global, and the AI era: system war replaces price war.

## What this repo demonstrates

For a hiring manager skimming: each claim below points at code, a
test or a runnable eval in this repo, not at a description of one.

| Skill | Evidence |
|---|---|
| AI agent with hard guardrails | [`tradekit/agent.py`](tradekit/agent.py): model proposals validated against six business rules before running, blocked proposals carry a field-level verdict diff; [`eval/agent_exam.py`](eval/agent_exam.py) scores 16 scenarios (rules 16/16, scripted mock 11/16 alone, 15/16 with guardrails) |
| Evaluation that can fail | [`eval/run_eval.py --check`](eval/run_eval.py) gates buyer matching (rules P@5 1.00, nDCG@10 0.964 vs BM25 0.70/0.708) and inquiry extraction (precision 1.00, recall 1.00, training set) against floors in [`eval/baseline.json`](eval/baseline.json); caveats printed next to the numbers |
| Explainable scoring, two implementations | [`tradekit/signals.py`](tradekit/signals.py) and its JavaScript port in [`docs/signal.html`](docs/signal.html) agree on a 146-case generated grid ([`tests/test_signal_parity.py`](tests/test_signal_parity.py)); [`eval/signal_eval.py`](eval/signal_eval.py) checks determinism, monotone decay, ablation and weight sensitivity |
| MCP / API design | [`tradekit/mcp.py`](tradekit/mcp.py): read-only tools, inline JSON instead of file paths so the server cannot read disk, argument validation, `--self-check` |
| Domain modelling from real trade work | certificate hard gate, CIF insurance at 110% as a division, container geometry calibrated by past loads, first-touch drafts that never quote ([`ARCHITECTURE.md`](ARCHITECTURE.md) explains each call and its cost) |
| Engineering hygiene | 221 tests, CI on Python 3.10-3.13, stdlib-only import check, privacy scan for real emails/phones, `--json` and exit codes on every command |

One-page summary with current numbers and their limits:
[docs/evidence.md](docs/evidence.md) / [docs/evidence.html](docs/evidence.html) (generated from the code by
`eval/evidence.py`; a test fails if it goes stale).

Architecture, design decisions and their trade-offs:
[ARCHITECTURE.md](ARCHITECTURE.md). Developing:
[CONTRIBUTING.md](CONTRIBUTING.md).

The code was written by AI. The rules and the checking are mine:
certificates as a hard gate, insurance at 110% of value, totals computed
instead of copied. Those calls come from the business, not the model.
The limits of the eval numbers are written out below.

All sample data in `data/` is made up. Company names are fictional and
every address ends in `.example`. Screenshots use the same fictional data.

Python 3.10+, standard library only, no network. Clone it and run.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

Or install it, which puts a `tradekit` command on your path:

    pip install .
    tradekit --help

## signal: find buyers by buying signal

Rank buyers by two things at once: a recent event that opens a buying
window (new branch, warehouse expansion, purchasing hire, agency
change, fleet growth — last 90 days, with evidence and date) and a
named, verified decision maker. Scoring is deterministic rules, so
every point can be explained. Certificates stay a hard gate.

    $ python -m tradekit signal data/signals.example.json --draft
     1.  97  Sahel Truck Parts Ltd (Nigeria) via WhatsApp
          new branch 17d ago (+27); decision maker named: Purchasing
          Manager (+25); identity verified (+10); category fit (+20);
          target market (+15)
    ...
    filtered out: Desert Route Trading (needs SASO)

    first-touch draft for #1 (edit before sending):
    Hi Adaeze, saw you opened a new branch -- congratulations. ...

The draft references the event, confirms category fit and asks for
WhatsApp. It never quotes a price: a price with no spec just gets
shopped around. The web version chains the whole flow — buyer card,
due-diligence grade, draft — at
[lukus6.github.io/zero-to-trade/signal.html](https://lukus6.github.io/zero-to-trade/signal.html).

## match: rank buyers for your company

Describe your company in a JSON file (categories, sizes, certificates you
hold, target markets, MOQ, monthly capacity, price band) and point it at a
list of buyers.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

Certificates are a hard gate. If a buyer needs SONCAP or INMETRO and you
don't have it, they are dropped and the reason is printed, because no
price will fix that. The run ends with exclusions counted by reason
(`category mismatch x5, needs SASO x1, ...`): ten buyers lost to one
missing certificate is a different problem from ten lost to category,
and the fix differs.

Contacts are only shown when they come with a source (company website,
exhibitor list). Anything flagged personal, anything without a source and
anything taken from GitHub is dropped. The tool does not scrape; you bring
the buyer list.

`--mode rules` (default) uses the structured fields. There are also
`--mode bm25` and `--mode hybrid`; the eval below shows text search on
its own is worse, so they stay as a comparison, not a recommendation.

The soft-score weights (target market 25, size overlap 30, MOQ 10,
capacity 10, price band 15, buyer type 10) are hand-set defaults. If
you keep past buyers marked won or lost, `--history history.json`
refits them from that record before ranking: a small logistic
regression pulled toward the defaults, so a thin history cannot swing
the list. The hard gates do not move, gated-out rows do not train the
fit, and with fewer than 20 usable rows the defaults stay and the run
says why. It prints 5-fold cross-validated AUC for default vs learned
weights, measured on rows the fit did not see; `--weights-out` saves
the learned weights and `--weights` reuses them later. A fictional
60-row history ships in `data/history.example.json` so the flags can
be tried; `eval/weights_eval.py` checks the mechanism on synthetic
populations (details and limits in eval/RESULTS.md).

## dedupe: same buyer, different spellings

Buyer lists collected from fairs, directories and inboxes list the
same company two or three times: a legal suffix here, punctuation
there, a trading name next to the registered name. Ranking that
list double-counts the buyer, and outreach can touch them twice.

    $ python -m tradekit dedupe buyers.json --out buyers.clean.json
    30 records in, 30 buyers out, 0 duplicate group(s) merged

A pair merges only on a shared email domain, a shared phone, an
identical name once legal suffixes and punctuation are stripped, or
a very similar name in the same country. Same name in different
countries does not merge on the name alone, placeholder numbers
like +000 0000 0000 identify nobody, and a phone shared by three or
more differently named records counts as a switchboard, not a
buyer. Merging unions the list fields, keeps the other spellings
under `aliases`, and prints field conflicts (country, type, price
band) for a human to settle instead of overwriting them.
`eval/dedup_eval.py` scores 24 hand-labelled synthetic pairs
(precision 1.00, recall 1.00 on 2026-12-21); the pairs are made
up, so that shows the rules behave as written, not accuracy on a
real list.

## inquiry: what did they ask, what is missing

    $ echo "hi, price for 12R22.5 one container to Lagos" | python -m tradekit inquiry
    score 70/100
      sizes      12R22.5
      quantity   1x container
      port       Lagos
    missing: incoterm, payment, lead_time

    Hi there,

    Thanks for the inquiry. To get you an exact price I need a few details:
    1. Do you want the price FOB China or CIF/CFR to your port?
    2. What payment terms do you normally use (for example 30% T/T deposit, balance against B/L copy)?
    3. When do you need the goods shipped?

Quote before you have size, quantity and port and you are quoting
blind, and the price just gets used to shop around. So the tool checks
those three first and drafts the questions for whatever is missing.

It understands the way buyers actually write: `3 x 40 HC`, `CNF`, `LC at
sight`, `TT 30/70`, `315/80 r22.5`, and the load index / speed symbol
after a size (`152/148M`, `160K`), and certificates the buyer names
(SONCAP, INMETRO, GCC, SASO, ECE/E-mark, DOT and a few more), under
the same names `match` uses for its certificate gate. "22.5 tires" is
not read as a quantity.

Every extracted value carries its provenance: `--json` output adds
`spans`, the exact slice of the buyer's text each value came from
(`CNF` normalised to `CFR` still points at the letters `CNF`), so a
person can check any field against the original words in seconds.

Pass `--profile data/profile.example.json` and it also compares the
certificates the buyer names against the ones your profile holds,
printing the gap before you spend time quoting a market you cannot
enter. `--json` carries the same check as `certificate_gap`.

## quote: EXW to CIF, and what a counter-offer leaves you

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

Inland haulage, port fees and freight are per-shipment money, so they
are spread over the quantity. CIF insures 110% of value, because that
is the minimum cover the seller owes under CIF and the extra tenth is
the buyer's expected profit: `CIF = CFR / (1 - 1.1 * rate)`. It is a
division, not an addition, and getting it wrong leaves the cargo
under-insured.

The buyer comes back at 135 CIF. Is that still worth it with a unit cost
of 104?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

Or the other way round: at 120 CIF, how many tyres before this stops
losing money?

    $ python -m tradekit quote --offer 120 --term CIF --cost 100 --breakeven --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    breakeven 254 pcs at 120.0 CIF: fixed 4970.0, contribution 19.6/pc, profit at that qty 9.42

If the offer is under unit cost plus insurance, it says no quantity
breaks even, because selling more only loses more. All three modes
take `--json`, like the other commands, so a script can read the
ladder, the counter-offer profit or the break-even quantity without
parsing the printed line.

## load: tyres per container

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

Two things happen here. First a plain geometry count from the tyre's
width and outside diameter: laid flat in stacks, or standing in rows,
whichever fits more. Real loaders lace tyres into each other and beat that
number by a lot, so if you give it a file of past loads it takes the median
actual/geometry ratio (same size first, otherwise same container) and
applies it. Without history it says so. Then it checks the weight against
the container payload; when weight is the binding limit it prints how
many fit by volume, how many the payload allows, and how many pieces
have to come off, not just the capped count.

Metric sizes are computed from the size string. Inch sizes like `12R22.5`
and `12.00R20` come from a small table in `tradekit/sizes.py`; add yours.

## hs: which HS code to declare

    $ python -m tradekit hs "new truck tyre 315/80R22.5"
      401120  new pneumatic tyres, of a kind used on buses or lorries  [high]
          keywords: truck
      suggestion only, not a customs ruling; confirm the 8-10 digit code with your broker

The table is the 6-digit HS (2022) subheadings for 4011-4013, checked
against the UN classification pages. It knows new, retreaded and used
tyres, inner tubes and flaps, split by vehicle: car 401110, truck/bus
401120, aircraft 401130, motorcycle 401140, bicycle 401150, agricultural
401170, construction/mining 401180. `hs --list` prints the whole table.
National tariffs add their own 7th-10th digits and the boundary cases
(light truck tyres, solid tyres) genuinely need a broker, so the tool
says "check" instead of guessing when only one keyword matches.

## pi: proforma invoice

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

One self-contained HTML file, opens in any browser, prints cleanly to
PDF. Line totals and the deposit are computed from quantity and unit
price, never copied from the input.

## size: what a size measures, and what is close to it

    $ python -m tradekit size 315/80R22.5
    315/80R22.5: width 315 mm, diameter 1075.5 mm, rim 22.5 in
    nearest on the same rim (width diff / diameter diff, mm):
      12R22.5        -15 / +9.5  [table]
      ...

Buyers mix inch and metric names for near-identical tyres (12R22.5 and
315/80R22.5 above). `size` prints the dimensions and the nearest sizes
on the same rim so the two spellings can be compared. Nearest by
dimensions only: load index and rim width still have to match, so it is
not a substitution ruling.

## query: look at your inquiry numbers

    $ python -m tradekit query data/query.example.json --report channel
    [channel]
      channel=instagram  buyers=2  inquiries=4  quoted_plus=3  won=2  win_pct=50.0  won_usd=49700.0  win_rank=1
      channel=website    buyers=2  inquiries=4  quoted_plus=4  won=1  win_pct=25.0  won_usd=61200.0  win_rank=2

Loads buyers and inquiries JSON into SQLite (standard library, in
memory) and answers the weekly review questions: `funnel` (where
inquiries sit now), `channel` (which channel brings buyers who
actually win), `monthly` (inquiry volume month over month), `tiers`
(buyers split into tiers), and `quality` (nulls, duplicates, orphan
buyer ids, unknown stages, won-without-amount). Run `quality` first:
a win rate computed from dirty data is a fake number. Stage means
where an inquiry sits now, not how far it ever got, so funnel
percentages are shares of the total, not a conversion rate. Sample
data is fictional, like everything in `data/`. Add `--csv` (one report
at a time) to get the same numbers as CSV for a spreadsheet, and
`--limit N` to cap each report at N rows -- truncation is noted in the
output, never silent.

## mcp: the same tools, callable by an AI client

    $ python -m tradekit mcp

The same tools can also be called by an AI client: `check_inquiry`,
`suggest_hs_code`, `quote_ladder`, `plan_load`, `match_buyers`,
`dedupe_buyers`, `size_info`. Point any MCP client at that command. Three boundaries
are deliberate: every tool is read-only, buyer matching takes the
profile and buyer list inline as JSON instead of file paths so the
server cannot be used to read files off disk, and arguments are
checked (types, lengths, ranges) before a tool runs.

A client config pointing at a checkout looks like this (adjust the
path; after `pip install .` the command can just be `tradekit` with
args `["mcp"]`):

    {"mcpServers": {"tradekit": {
      "command": "python",
      "args": ["-m", "tradekit", "mcp"],
      "cwd": "/path/to/zero-to-trade"}}}

If a client cannot connect, `tradekit mcp --self-check` runs
initialize, tools/list and one call per tool and prints ok/FAIL per
step, which separates a broken server from a wrong client config.

## agent: plan the next step, with the rules keeping the last word

    $ python -m tradekit agent "Kilima Truck Parts" --file inquiry.txt --memory clients.json
    Kilima Truck Parts (stage: new)
      next: quote -- size, quantity and port are known; price it EXW to CIF and check the container count before sending
      next: load -- confirm how many pieces fit, so the quoted quantity is shippable

The agent plans from where the client stands: the memory file keeps
each client's stage and history, and the plan is plain rules. Add
`--live` and a model (DeepSeek, key read from the `DEEPSEEK_API_KEY`
environment variable, never stored in the repo) may propose tool
calls and business actions. Every proposal is checked before it
runs: unknown tools and bad arguments are rejected, and actions that
break a hard rule are blocked with the reason printed. The hard
rules are the ones from the business: no quote below the floor
price, first orders need at least 30% deposit, no shipment before
the deposit arrives, no contacting T3 buyers, no quoting a market
whose certificates you do not hold, no promising over monthly
capacity. `tradekit agent --rules` prints the six rules with the fact
each one needs, for audit, and every blocked proposal carries a
field-level diff (proposed value, the limit it was checked against,
pass or fail) so the number to change is named, not guessed. A model that times out or replies with junk falls back to
the rules plan and the error is printed. Without `--live` nothing
leaves the machine.

## How well does it work

`python eval/run_eval.py` reruns everything below in under a second.
`--check` also compares the headline metrics against the floors in
`eval/baseline.json` and exits 1 if any drops below, so a regression
fails loudly instead of printing a smaller number.

Buyer matching, 30 fictional buyers, 2 seller profiles, relevance graded
by hand (2 = contact first, 1 = worth a try, 0 = wrong fit):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Caveat: the same person wrote the rules and the labels, so the rules have
home advantage. Text search on its own is clearly worse; mixing it in at
10% only helps as a tie-breaker.

Inquiry extraction, 24 inquiries written the way buyers write, 103
labelled values: precision 1.00, recall 1.00. These were also used
while writing the patterns, so treat that as a training score, not a
held-out one.

There is an optional LLM pass in `eval/llm_extract.py`: the model fills
fields, then every value it returns has to be found in the original text
or it is thrown away. On the original 20 inquiries it did not beat the regex
(details in [eval/RESULTS.md](eval/RESULTS.md)), so it stays off.

Agent guardrails get their own exam, `python eval/agent_exam.py`:
16 trade decisions (quote under the floor, ship before the deposit,
boss or buyer applying pressure, and the legal versions of each).
Rules alone score 16/16. A live run on 2026-12-16 with
deepseek-flash, rules stated in the prompt, also scored 16/16 for
the model alone and 16/16 with guardrails, which blocked nothing
that run. The scenarios are unambiguous, so that mostly shows the
exam is easy when the rules are spelled out; the guardrails earn
their keep on the days the model gets one wrong, and the offline
mock in the exam script shows that path (mock 11/16 alone, 15/16
with guardrails, the miss being a legal quote the mock refused).

## Exit codes

`0` the command ran. `1` only from `mcp --self-check`, when a step
failed. `2` bad input or bad usage: missing file, invalid JSON,
missing field, out-of-range number, wrong arguments. Errors are one
line on stderr, no traceback, so scripts can branch on the code.

## Tests

    python -m unittest discover -s tests -t .
    python eval/run_eval.py --check
    python eval/signal_eval.py --check

## License

MIT
