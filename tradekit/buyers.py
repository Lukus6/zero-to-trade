"""Rank buyers for a seller profile and explain each score.

Two signals:

* rules: hard gates (category, required certificates) and soft points for
  market, size overlap, order size and price band. Every point comes with
  a reason string, so a salesperson can see why a buyer is on the list.
* BM25 over the buyer's own description, using words from the seller
  profile. It picks up things the structured fields miss ("mining",
  "fleet", "retreading").

The soft-point weights start as hand-set defaults. Given a history of
past buyers marked won or lost, ``learn_weights`` refits them with a
small logistic regression (standard library only), pulled toward the
defaults so a thin history cannot swing the ranking. The hard gates are
never learned away: a buyer who fails one is out whatever the weights
say, and gated-out history rows do not train the model either.

Contacts are only passed through when they carry a public business
source. Anything marked personal, or without a source, is dropped.
"""
import math

from .bm25 import BM25

BANDS = ["budget", "mid", "premium"]
BLOCKED_SOURCES = ("github",)

# Soft-score features, each in [0, 1]. Weights are points out of 100.
FEATURES = ("market", "sizes", "moq", "capacity", "price", "type")
DEFAULT_WEIGHTS = {"market": 25.0, "sizes": 30.0, "moq": 10.0,
                   "capacity": 10.0, "price": 15.0, "type": 10.0}
# No single feature may dominate the ranking, learned or supplied.
MAX_WEIGHT = 50.0
# Below this much labelled history the defaults stay; a handful of deals
# says more about luck than about which feature closes.
MIN_HISTORY = 20
MIN_PER_CLASS = 5


def _public_contacts(buyer):
    out = []
    for c in buyer.get("contacts", []):
        src = (c.get("source") or "").lower()
        if not src or c.get("personal") or any(b in src for b in BLOCKED_SOURCES):
            continue
        out.append(c)
    return out


def check_weights(weights):
    """Validate a weights dict and return it normalised to sum 100.

    Unknown features, negative or non-numeric values are an error, not
    silently dropped: a typo in a weights file should stop the run, not
    quietly rank buyers on half the intended score.
    """
    if not isinstance(weights, dict) or not weights:
        raise ValueError("weights must be a non-empty JSON object")
    unknown = sorted(set(weights) - set(FEATURES))
    if unknown:
        raise ValueError("unknown weight feature(s): " + ", ".join(unknown)
                         + " (known: " + ", ".join(FEATURES) + ")")
    out = {}
    for name in FEATURES:
        value = weights.get(name, 0.0)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"weight {name} is not a number: {value!r}")
        if value < 0:
            raise ValueError(f"weight {name} is negative: {value}")
        out[name] = float(value)
    total = sum(out.values())
    if total <= 0:
        raise ValueError("weights sum to zero; nothing left to rank on")
    out = {name: 100.0 * value / total for name, value in out.items()}
    # Cap after normalising, handing the excess to the uncapped
    # features; capping before normalising would let renormalisation
    # push a weight back over the cap.
    for _ in range(len(FEATURES)):
        over = [name for name in FEATURES if out[name] > MAX_WEIGHT]
        rest = [name for name in FEATURES
                if out[name] <= MAX_WEIGHT and out[name] > 0]
        if not over or not rest:
            break
        excess = sum(out[name] - MAX_WEIGHT for name in over)
        for name in over:
            out[name] = MAX_WEIGHT
        rest_total = sum(out[name] for name in rest)
        for name in rest:
            out[name] += excess * out[name] / rest_total
    return {name: round(value, 2) for name, value in out.items()}


def features(seller, buyer):
    """Soft-score features for one buyer, or (None, gate reason).

    Returns (dict feature -> [0, 1], reasons). A hard-gate failure
    returns (None, [reason]) and no feature values at all.
    """
    if not set(seller["categories"]) & set(buyer["categories"]):
        return None, ["category mismatch"]
    missing = set(buyer.get("certs_required", [])) - set(seller.get("certs", []))
    if missing:
        return None, ["needs " + ", ".join(sorted(missing))]
    reasons = []
    feat = dict.fromkeys(FEATURES, 0.0)
    if buyer["country"] in seller.get("markets", []):
        feat["market"] = 1.0
        reasons.append(f"target market ({buyer['country']})")
    want = set(buyer.get("sizes", []))
    have = set(seller.get("sizes", []))
    if want:
        feat["sizes"] = len(want & have) / len(want)
        if feat["sizes"]:
            reasons.append(f"sizes {len(want & have)}/{len(want)} match")
    order = buyer.get("typical_order_containers")
    if order is not None:
        if order >= seller.get("moq_containers", 1):
            feat["moq"] = 1.0
            reasons.append(f"orders {order} ctr, meets MOQ")
        if order <= seller.get("capacity_containers_month", 999):
            feat["capacity"] = 1.0
        else:
            reasons.append("order larger than monthly capacity")
    if buyer.get("price_band") and seller.get("price_band"):
        gap = abs(BANDS.index(buyer["price_band"]) - BANDS.index(seller["price_band"]))
        feat["price"] = {0: 1.0, 1: 7.0 / 15.0}.get(gap, 0.0)
        if gap == 0:
            reasons.append(f"{buyer['price_band']} price band")
    if buyer.get("type") in ("importer", "distributor", "wholesaler"):
        feat["type"] = 1.0
        reasons.append(buyer["type"])
    return feat, reasons


def rule_score(seller, buyer, weights=None):
    feat, reasons = features(seller, buyer)
    if feat is None:
        return None, reasons
    w = check_weights(weights) if weights is not None else DEFAULT_WEIGHTS
    return round(sum(w[name] * feat[name] for name in FEATURES), 6), reasons


def _auc(scores, labels):
    """Rank AUC with ties counted half; None if a class is empty."""
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0
               for p in pos for n in neg)
    return round(wins / (len(pos) * len(neg)), 3)


def _fit(rows, labels, prior_strength=8.0, steps=600, rate=0.5):
    """Logistic regression by gradient descent, pulled toward the
    default weights (the prior). rows are feature dicts in [0, 1].

    Coefficients start at default/25 so a perfect buyer starts near
    logit 2; the L2 pull toward that start is what keeps a small or
    one-sided history from producing extreme weights.
    """
    start = {name: DEFAULT_WEIGHTS[name] / 25.0 for name in FEATURES}
    coef = dict(start)
    bias = -2.0
    n = len(rows)
    for _ in range(steps):
        grad = dict.fromkeys(FEATURES, 0.0)
        grad_bias = 0.0
        for row, y in zip(rows, labels):
            z = bias + sum(coef[name] * row[name] for name in FEATURES)
            err = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z)))) - y
            grad_bias += err
            for name in FEATURES:
                grad[name] += err * row[name]
        bias -= rate * grad_bias / n
        for name in FEATURES:
            pull = prior_strength * (coef[name] - start[name]) / n
            coef[name] -= rate * (grad[name] / n + pull)
    return coef, bias


def _coef_to_weights(coef):
    # A feature that predicts losing gets zero points, never negative:
    # the score stays explainable as points earned, and check_weights
    # caps and renormalises.
    return check_weights({name: max(0.0, coef[name]) * 25.0
                          for name in FEATURES})


def learn_weights(seller, history):
    """Refit soft-score weights from won/lost history.

    history rows are buyer dicts with a boolean ``won``. Rows that fail
    a hard gate are counted and excluded from training: the gate, not
    the weights, decided those. With too little usable history the
    defaults come back unchanged and ``fallback`` says why.

    The report carries 5-fold cross-validated AUC for the default and
    learned weights when there is enough data, so the gain (or its
    absence) is measured on rows the fit did not see.
    """
    rows, labels, gated = [], [], 0
    for buyer in history:
        if "won" not in buyer:
            raise ValueError("history row is missing 'won': "
                             + str(buyer.get("name", "?")))
        feat, _ = features(seller, buyer)
        if feat is None:
            gated += 1
            continue
        rows.append(feat)
        labels.append(1 if buyer["won"] else 0)
    won = sum(labels)
    report = {"n": len(rows), "won": won, "lost": len(rows) - won,
              "gated_out": gated, "weights": dict(DEFAULT_WEIGHTS),
              "fallback": None, "cv_auc_default": None,
              "cv_auc_learned": None}
    if len(rows) < MIN_HISTORY or min(won, len(rows) - won) < MIN_PER_CLASS:
        report["fallback"] = (
            f"only {len(rows)} usable rows ({won} won, "
            f"{len(rows) - won} lost); need {MIN_HISTORY} with "
            f"{MIN_PER_CLASS} of each, defaults kept")
        return report
    coef, _bias = _fit(rows, labels)
    try:
        report["weights"] = _coef_to_weights(coef)
    except ValueError:
        report["fallback"] = "fit produced no positive weights, defaults kept"
        return report
    # Deterministic 5-fold CV: fold by row index, no shuffling, so the
    # number reproduces exactly on the same file.
    default_scores, learned_scores = [], []
    for fold in range(5):
        train = [i for i in range(len(rows)) if i % 5 != fold]
        test = [i for i in range(len(rows)) if i % 5 == fold]
        fold_coef, _ = _fit([rows[i] for i in train],
                            [labels[i] for i in train])
        try:
            fold_weights = _coef_to_weights(fold_coef)
        except ValueError:
            fold_weights = DEFAULT_WEIGHTS
        for i in test:
            default_scores.append(sum(DEFAULT_WEIGHTS[k] * rows[i][k]
                                      for k in FEATURES))
            learned_scores.append(sum(fold_weights[k] * rows[i][k]
                                      for k in FEATURES))
    # Scores were appended fold by fold; rebuild labels in that order.
    cv_labels = [labels[i] for fold in range(5)
                 for i in range(len(rows)) if i % 5 == fold]
    report["cv_auc_default"] = _auc(default_scores, cv_labels)
    report["cv_auc_learned"] = _auc(learned_scores, cv_labels)
    return report


def profile_query(seller):
    parts = list(seller.get("categories", [])) + list(seller.get("sizes", []))
    parts += seller.get("keywords", [])
    return " ".join(parts)


def rank(seller, buyers, mode="rules", top=10, text_weight=0.1, weights=None):
    if mode not in ("rules", "bm25", "hybrid"):
        raise ValueError("mode must be rules, bm25 or hybrid")
    bm = BM25([b.get("description", "") for b in buyers])
    text = bm.scores(profile_query(seller))
    tmax = max(text) or 1.0
    rows = []
    for b, t in zip(buyers, text):
        rs, reasons = rule_score(seller, b, weights=weights)
        if mode == "bm25":
            s = t / tmax
        elif rs is None:
            continue
        elif mode == "rules":
            s = rs / 100
        else:
            s = (1 - text_weight) * rs / 100 + text_weight * t / tmax
        rows.append({
            "name": b["name"],
            "country": b["country"],
            "score": round(s, 3),
            "reasons": reasons if rs is not None else [],
            "contacts": _public_contacts(b),
            "_text": t,
        })
    # ties on score are broken by text relevance, then name
    rows.sort(key=lambda r: (-r["score"], -r["_text"], r["name"]))
    for r in rows:
        del r["_text"]
    return rows[:top]


def excluded(seller, buyers):
    """Buyers removed by a hard gate, with the reason."""
    out = []
    for b in buyers:
        rs, reasons = rule_score(seller, b)
        if rs is None:
            out.append((b["name"], reasons[0]))
    return out


def excluded_summary(seller, buyers):
    """Count hard-gate exclusions by reason, most common first.

    The ranked list alone does not say where the pool leaks: ten buyers
    dropped for one missing certificate is a different problem from ten
    dropped for category mismatch, and the fix differs (get the
    certificate, or stop sourcing that category).
    """
    counts = {}
    for _, why in excluded(seller, buyers):
        counts[why] = counts.get(why, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
