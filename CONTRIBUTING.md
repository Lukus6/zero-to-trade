# Developing zero-to-trade

Python 3.10+, standard library only, no network in the core. Clone
and run; there is nothing to install for development.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help
    python -m unittest discover -s tests -t .

## Before you change a rule

Rules here encode trade practice (certificate gates, 110% CIF
insurance, first-touch never quotes). A change has to say which
practice it follows and prove it did not make the numbers worse:

    python eval/run_eval.py --check   # matching + extraction floors
    python eval/agent_exam.py         # guardrail scenarios
    python eval/signal_eval.py --check  # signal invariants

If you touch the signal scoring in `tradekit/signals.py`, port the
same change to the engine block in `docs/signal.html`;
`tests/test_signal_parity.py` fails until web and CLI agree again
(it needs `node` on PATH; without node that one test skips).

## House rules

- Sample data stays fictional: `.example` domains, invented company
  names, no real emails or phone numbers anywhere (CI scans for them).
- New commands get documented in both READMEs; a test compares the
  documented command list against what argparse accepts.
- Every command supports `--json` and the exit-code contract
  (0 ok, 1 self-check failure, 2 bad input, one-line stderr).
- Numbers in docs must be reproducible by a command in the repo.
  If a metric has a caveat, the caveat goes next to the metric.
