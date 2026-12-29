"""Pull the deal facts out of a buyer's inquiry and say what is missing.

Regex only, on purpose: it runs offline, it is predictable, and every
value it returns can be pointed at in the original text. The score is a
rough "how quotable is this" number, not a probability.
"""
import re

from .sizes import find_sizes_with_spans

PORTS = [
    "Mombasa", "Dar es Salaam", "Lagos", "Apapa", "Tema", "Lome", "Cotonou",
    "Abidjan", "Dakar", "Douala", "Durban", "Maputo", "Djibouti", "Port Sudan",
    "Jebel Ali", "Dubai", "Dammam", "Jeddah", "Sohar", "Umm Qasr", "Aqaba",
    "Bandar Abbas", "Karachi", "Chittagong", "Colombo", "Callao", "Guayaquil",
    "Buenaventura", "Santos", "Manzanillo", "Iquique", "Valparaiso",
    "Puerto Cortes", "Kingston", "Freetown", "Monrovia", "Conakry", "Luanda",
    "Walvis Bay", "Beira", "Alexandria", "Tripoli", "Misrata", "Casablanca",
]
INCOTERMS = ["EXW", "FCA", "FOB", "CFR", "CNF", "C&F", "CIF", "DAP", "DDP"]

_QTY = re.compile(
    r"(?P<n>\d+|one|two|three|four|five)\s*(?:x\s*)?"
    r"(?P<unit>(?:20|40)\s*'?\s*(?:ft\s*|feet\s*)?(?:GP|HC|HQ|DC)?\s*(?:containers?|ctns?)|"
    r"(?:20|40)\s*'?\s*(?:GP|HC|HQ)|containers?|pcs|pieces|units|tyres|tires)",
    re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
# A container named with no count in front of it ("we need 40 feet
# container mixed sizes", "a 40ft container") still means one
# container. The counted form above cannot see it: there the number
# is the container size, not the count. "per 40HQ" is a price basis,
# not an order quantity, so that prefix is excluded at match time.
_BARE_CONTAINER = re.compile(
    r"\b(?:20|40)\s*'?\s*(?:ft\s*|feet\s*)?(?:GP|HC|HQ|DC)?\s*containers?\b|"
    r"\b(?:20|40)\s*(?:GP|HC|HQ)\b", re.I)
_COUNTED_PREFIX = re.compile(
    r"(?:\d+|one|two|three|four|five|per)\s*x?\s*$", re.I)
_PAY = [
    (r"\bL\s*/?\s*C\b(?=\s*(?:at|\d|$|,|\.))|\bL/C\b|letter of credit", "L/C"),
    (r"\bD\s*/\s*P\b", "D/P"),
    (r"\bCAD\b|cash against documents", "CAD"),
    (r"\d{1,2}\s*%\s*(?:deposit|advance)", "T/T deposit"),
    (r"\bT\s*/?\s*T\b|telegraphic|bank transfer|wire transfer", "T/T"),
    (r"western union", "Western Union"),
]
# Load index / speed symbol as written after a size: "152/148M" (dual,
# single/dual fitment), "156/150 L", or a single "152M". The speed
# letter is required, which is what keeps "315/80" in a size from
# matching. Speed symbols run A-Z with a few gaps; accept the letters
# actually used on truck and car tyres.
_LOAD_INDEX = re.compile(
    r"\b(1[0-6]\d|170)\s*/\s*(1[0-6]\d|170)\s*([A-NP-Z])\b|"
    r"\b(1[0-6]\d|170)\s*([A-NP-Z])\b")
# Certificates a buyer names in the inquiry. Canonical names match the
# certs / certs_required vocabulary match uses, so an extracted value can
# go straight into that hard gate. "E-mark" is the ECE approval mark, so
# it canonicalises to ECE. DOT is uppercase-only: lowercase "dot" is
# ordinary English. JS (Jordan) is left out, too ambiguous as a word.
_CERTS = [
    (r"\bSONCAP\b", "SONCAP", re.I),
    (r"\bINMETRO\b", "INMETRO", re.I),
    (r"\bGCC\b", "GCC", re.I),
    (r"\bSASO\b", "SASO", re.I),
    (r"\bINEN\b", "INEN", re.I),
    (r"\bPSQCA\b", "PSQCA", re.I),
    (r"\bE[-\s]?mark\b|\bECE\b", "ECE", re.I),
    (r"\bD\.?O\.?T\.?\b", "DOT", 0),
]
_LEAD = re.compile(r"(?:within|in|before)\s+(\d{1,3})\s*(days|weeks|months)|"
                   r"(?:delivery|shipment|ship)\s+(?:in|by|before)\s+"
                   r"(january|february|march|april|may|june|july|august|"
                   r"september|october|november|december)", re.I)

WEIGHTS = {"sizes": 30, "quantity": 25, "port": 15, "incoterm": 15,
           "payment": 10, "lead_time": 5}

QUESTIONS = {
    "sizes": "Which sizes do you need (e.g. 315/80R22.5, 12R22.5), and any load index or pattern preference?",
    "quantity": "How many pieces per size, or how many containers in total?",
    "port": "Which destination port should we quote to?",
    "incoterm": "Do you want the price FOB China or CIF/CFR to your port?",
    "payment": "What payment terms do you normally use (for example 30% T/T deposit, balance against B/L copy)?",
    "lead_time": "When do you need the goods shipped?",
}


def _container_qty(n, unit):
    u = re.sub(r"\s|'", "", unit.upper())
    if u.startswith("20"):
        return f"{n}x20GP"
    if u.startswith("40"):
        return f"{n}x40HQ" if ("HQ" in u or "HC" in u) else f"{n}x40GP"
    if u.startswith("CONTAINER"):
        return f"{n}x container"
    return f"{n} pcs"


def _span(text, value, m):
    return {"value": value, "start": m.start(), "end": m.end(),
            "text": text[m.start():m.end()]}


def _extract_with_spans(text):
    """extract() plus provenance: for every value, the exact slice of
    the original text it came from. A normalised value ("CNF" ->
    "CFR", "40 feet container" -> "1x40GP") still points at the words
    the buyer actually wrote, so a human can check it in seconds."""
    out, spans = {}, {}

    def put(field, value, m):
        out[field] = value
        spans[field] = [_span(text, value, m)]

    def put_list(field, pairs):
        # pairs: [(value, match)] already deduped by value, in order
        if pairs:
            out[field] = [v for v, _ in pairs]
            spans[field] = [_span(text, v, m) for v, m in pairs]

    size_spans = find_sizes_with_spans(text)
    if size_spans:
        out["sizes"] = [s["value"] for s in size_spans]
        spans["sizes"] = size_spans
    load_index = []
    for m in _LOAD_INDEX.finditer(text):
        if m.group(1):
            v = f"{m.group(1)}/{m.group(2)}{m.group(3)}"
        else:
            v = f"{m.group(4)}{m.group(5)}"
        if v not in [x for x, _ in load_index]:
            load_index.append((v, m))
    put_list("load_index", load_index)
    hits = []
    for pat, label, flags in _CERTS:
        for m in re.finditer(pat, text, flags):
            hits.append((m.start(), label, m))
    certs = []
    for _, label, m in sorted(hits, key=lambda h: h[0]):
        if label not in [x for x, _ in certs]:
            certs.append((label, m))
    put_list("certificates", certs)
    qty = []
    for m in _QTY.finditer(text):
        n = m.group("n").lower()
        n = _WORDS.get(n, n)
        # skip numbers that are really part of a tyre size like "22.5 tires"
        before = text[max(0, m.start() - 2):m.start()]
        if before.endswith(("R", "/", ".")):
            continue
        v = _container_qty(int(n), m.group("unit"))
        if v not in [x for x, _ in qty]:
            qty.append((v, m))
    for m in _BARE_CONTAINER.finditer(text):
        # Already counted ("2x40HQ", "two 40ft containers") or a
        # price basis ("per 40HQ"): not a separate one-container order.
        if _COUNTED_PREFIX.search(text[:m.start()]):
            continue
        v = _container_qty(1, m.group(0))
        if v not in [x for x, _ in qty]:
            qty.append((v, m))
    put_list("quantity", qty)
    # Single-value fields: the first value found is the field value
    # (unchanged behaviour), but every other distinct value is kept
    # as a conflict. A buyer who changed their mind mid-email leaves
    # two ports / two terms / two payment methods in one message;
    # silently quoting the first is how wrong-port quotes happen.
    conflicts = []

    def put_single(field, pairs):
        # pairs: [(value, match)] distinct values, in text order
        if not pairs:
            return
        pairs = sorted(pairs, key=lambda p: p[1].start())
        put(field, pairs[0][0], pairs[0][1])
        if len(pairs) > 1:
            conflicts.append({
                "field": field,
                "values": [v for v, _ in pairs],
                "texts": [text[m.start():m.end()] for _, m in pairs],
            })

    low = text.lower()
    ports = []
    for p in PORTS:
        m = re.search(r"\b" + re.escape(p.lower()) + r"\b", low)
        if m:
            ports.append((p, m))
    put_single("port", ports)
    terms = []
    for t in INCOTERMS:
        m = re.search(r"(?<![A-Za-z])" + re.escape(t) + r"(?![A-Za-z])",
                      text, re.I if t != "CNF" else 0)
        if m:
            v = {"CNF": "CFR", "C&F": "CFR"}.get(t.upper(), t.upper())
            if v not in [x for x, _ in terms]:
                terms.append((v, m))
    put_single("incoterm", terms)
    pays = []
    for pat, label in _PAY:
        m = re.search(pat, text, re.I)
        if m and label not in [x for x, _ in pays]:
            pays.append((label, m))
    # "30% deposit, balance by T/T" is one arrangement, not two:
    # T/T deposit already implies T/T for the rest.
    if {"T/T deposit", "T/T"} <= {v for v, _ in pays}:
        pays = [(v, m) for v, m in pays if v != "T/T"]
    put_single("payment", pays)
    m = _LEAD.search(text)
    if m:
        put("lead_time", m.group(0).strip(), m)
    return out, spans, conflicts


def extract(text):
    return _extract_with_spans(text)[0]


def conflicts(text):
    """Distinct values competing for one single-value field.

    [{"field": "port", "values": ["Lagos", "Apapa"],
      "texts": ["Lagos", "Apapa"]}] -- values in text order, texts
    are the buyer's own words. Empty when nothing competes. The
    field itself still holds the first value; this list is the
    warning that the first value may not be the one meant.
    """
    return _extract_with_spans(text)[2]


def extract_spans(text):
    """Provenance for extract(): {field: [{value, start, end, text}]}.

    text[start:end] always equals the span's own "text" entry: the
    buyer's words, before normalisation.
    """
    return _extract_with_spans(text)[1]


def _norm_cert(name):
    n = str(name).strip().upper().replace("_", "-")
    return "ECE" if n in ("E-MARK", "E MARK", "EMARK") else n


def certificate_gap(text, profile):
    """Certificates the buyer names vs the ones the seller profile holds.

    Same canonical names match uses for its hard gate, so a gap here is
    the same gap that would filter the buyer out there. Profile certs
    are normalised (case, E-mark -> ECE); unknown names pass through
    upper-cased rather than being dropped silently.
    """
    required = extract(text).get("certificates", [])
    held = []
    for c in (profile or {}).get("certs", []):
        n = _norm_cert(c)
        if n not in held:
            held.append(n)
    return {"required": required, "held": held,
            "missing": [c for c in required if c not in held]}


def check(text, profile=None):
    fields, spans, conflict_list = _extract_with_spans(text)
    missing = [k for k in WEIGHTS if k not in fields]
    score = sum(w for k, w in WEIGHTS.items() if k in fields)
    follow_up = [QUESTIONS[k] for k in missing]
    for c in conflict_list:
        follow_up.append(
            f"Your message mentions both {' and '.join(c['values'])} "
            f"for {c['field']}; which one should we quote?")
    out = {
        "score": score,
        "fields": fields,
        "spans": spans,
        "conflicts": conflict_list,
        "missing": missing,
        "follow_up": follow_up,
    }
    if profile is not None:
        out["certificate_gap"] = certificate_gap(text, profile)
    return out


def reply_draft(text, name="there"):
    r = check(text)
    if not r["missing"] and not r["conflicts"]:
        return None
    lines = [f"Hi {name},", "",
             "Thanks for the inquiry. To get you an exact price I need a few details:"]
    lines += [f"{i}. {q}" for i, q in enumerate(r["follow_up"], 1)]
    lines += ["", "Once I have these I can send the quotation the same day."]
    return "\n".join(lines)
