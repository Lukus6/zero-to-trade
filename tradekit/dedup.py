"""Find and merge duplicate buyer records.

The same company arrives under different spellings: a legal suffix
here, punctuation there, an accent dropped by one source and kept by
another, or a trading name next to the registered name with only the
email domain in common. Ranking such a list double-counts the buyer
and outreach can touch them twice.

Matching is deliberately conservative. A pair merges only on a shared
email domain, a shared phone number, an identical name once legal
suffixes and punctuation are stripped, or a very high name
similarity in the same country. Same name in different countries
does not merge on the name alone: that is as often two branches or
two unrelated firms as one buyer, and a wrong merge loses a real
lead, while a missed merge only leaves a duplicate to spot by eye.

Merging never drops information silently. List fields are unioned,
contacts are deduplicated by value, the longest description wins,
other spellings are kept under "aliases", and fields that disagree
(country, type, price band) are reported as conflicts instead of
being quietly overwritten.
"""
import re
import unicodedata
from difflib import SequenceMatcher

LEGAL_SUFFIXES = {
    "ltd", "limited", "llc", "inc", "corp", "corporation", "co",
    "company", "plc", "gmbh", "bv", "nv", "pty", "sdn", "bhd",
    "sarl", "sas", "srl", "spa", "sa", "ag", "oy", "ab", "as",
    "kk", "gk", "ooo", "zao", "fz", "fzc", "fzco", "dmcc",
}
# Words that carry no identity on their own. They stay in the name
# for similarity, but a match needs at least one token outside this
# set, so "Truck Parts Ltd" never merges with "Truck Parts LLC" in
# another town just because both are generic.
GENERIC = {
    "truck", "tyre", "tyres", "tire", "tires", "parts", "auto",
    "motor", "motors", "trading", "trade", "international",
    "global", "group", "holdings", "industries", "industrial",
    "commercial", "enterprise", "enterprises", "and", "the",
}
FREE_MAIL = {
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
    "163.com", "qq.com", "mail.ru", "proton.me", "icloud.com",
}
LIST_FIELDS = ("categories", "sizes", "certs_required")
# Sequential filler numbers pass the repeated-digit check above but
# identify nobody; sample exports are full of them.
_PLACEHOLDER_PHONES = {"1234567", "12345678", "123456789",
                       "1234567890", "0123456789", "9876543210"}


def normalize_name(name):
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    tokens = [t for t in s.split() if t not in LEGAL_SUFFIXES]
    return " ".join(tokens)


def _domains(buyer):
    out = set()
    for c in buyer.get("contacts", []):
        value = (c.get("value") or "").strip().lower()
        if c.get("type") == "email" and "@" in value:
            domain = value.rsplit("@", 1)[1]
            if domain and domain not in FREE_MAIL:
                out.add(domain)
        elif c.get("type") in ("website", "url"):
            host = re.sub(r"^https?://(www\.)?", "", value).split("/")[0]
            if host and "." in host:
                out.add(host)
    return out


def _phones(buyer):
    out = set()
    for c in buyer.get("contacts", []):
        if c.get("type") in ("phone", "whatsapp"):
            digits = re.sub(r"\D", "", c.get("value") or "")
            # Placeholder numbers (0000000, 1111111, 1234567) sit in
            # half the sample lists ever exported. They identify
            # nobody, and merging on them collapses the whole list.
            if len(digits) >= 7 and len(set(digits)) > 2 \
                    and digits not in _PLACEHOLDER_PHONES:
                out.add(digits)
    return out


def name_similarity(a, b):
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    return max(jaccard, SequenceMatcher(None, na, nb).ratio())


def pair_reason(a, b, threshold=0.88, ignore_domains=(), ignore_phones=()):
    """Why these two records are the same buyer, or None."""
    shared_domain = (_domains(a) & _domains(b)) - set(ignore_domains)
    if shared_domain:
        return "same domain " + sorted(shared_domain)[0]
    shared_phone = (_phones(a) & _phones(b)) - set(ignore_phones)
    if shared_phone:
        return "same phone"
    na, nb = normalize_name(a.get("name")), normalize_name(b.get("name"))
    if not na or not nb:
        return None
    distinctive = (set(na.split()) | set(nb.split())) - GENERIC
    if not distinctive:
        return None
    same_country = (a.get("country") or "").strip().lower() == \
        (b.get("country") or "").strip().lower()
    if na == nb:
        return "same name" if same_country else None
    if same_country and name_similarity(a["name"], b["name"]) >= threshold:
        return "similar name %.2f" % name_similarity(a["name"], b["name"])
    return None


def _groups(buyers, threshold):
    parent = list(range(len(buyers)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # A phone or domain shared by three or more differently named
    # records is shared infrastructure (a switchboard, a freight
    # forwarder, a marketplace relay), not one buyer. It stops
    # counting as identity evidence.
    def over_shared(keyfn):
        seen = {}
        for b in buyers:
            for k in keyfn(b):
                seen.setdefault(k, set()).add(normalize_name(b.get("name")))
        return {k for k, names in seen.items() if len(names) >= 3}
    ignore_d = over_shared(_domains)
    ignore_p = over_shared(_phones)
    reasons = {}
    for i in range(len(buyers)):
        for j in range(i + 1, len(buyers)):
            why = pair_reason(buyers[i], buyers[j], threshold,
                              ignore_d, ignore_p)
            if why:
                reasons.setdefault(i, []).append(why)
                parent[find(j)] = find(i)
    grouped = {}
    for i in range(len(buyers)):
        grouped.setdefault(find(i), []).append(i)
    return grouped, reasons


def merge_group(records):
    """One record from several spellings of the same buyer."""
    base = dict(max(records, key=lambda r: len(r.get("description", ""))))
    conflicts = []
    for field in ("country", "type", "price_band"):
        values = sorted({r[field] for r in records if r.get(field)})
        if len(values) > 1:
            conflicts.append(field + ": " + " vs ".join(values))
        if values and not base.get(field):
            base[field] = values[0]
    for field in LIST_FIELDS:
        merged = []
        for r in records:
            for v in r.get(field, []):
                if v not in merged:
                    merged.append(v)
        if merged:
            base[field] = merged
    orders = [r["typical_order_containers"] for r in records
              if r.get("typical_order_containers") is not None]
    if orders:
        base["typical_order_containers"] = max(orders)
    contacts, seen = [], set()
    for r in records:
        for c in r.get("contacts", []):
            key = (c.get("type"), (c.get("value") or "").strip().lower())
            if key not in seen:
                seen.add(key)
                contacts.append(c)
    if contacts:
        base["contacts"] = contacts
    aliases = sorted({r["name"] for r in records} - {base["name"]})
    if aliases:
        base["aliases"] = aliases
    if len(records) > 1:
        base["merged_from"] = len(records)
    return base, conflicts


def dedupe(buyers, threshold=0.88):
    """Return (merged_buyers, report). Report lists each merged
    group with the pair reasons and any field conflicts."""
    grouped, reasons = _groups(buyers, threshold)
    merged, report = [], []
    for root, idxs in sorted(grouped.items(), key=lambda kv: min(kv[1])):
        records = [buyers[i] for i in idxs]
        record, conflicts = merge_group(records)
        merged.append(record)
        if len(records) > 1:
            report.append({
                "kept": record["name"],
                "source_indices": list(idxs),
                "aliases": record.get("aliases", []),
                "merged_from": len(records),
                "reasons": sorted({why for i in idxs for why in reasons.get(i, [])}),
                "conflicts": conflicts,
            })
    return merged, report
