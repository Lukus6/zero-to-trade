"""Score dedupe on hand-labelled synthetic pairs.

The pairs are made up, so this measures whether the rules behave as
intended on the cases they were written for. It is not accuracy on
a real buyer list, and the README says so next to the numbers.
Run: python3 eval/dedup_eval.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tradekit import dedup  # noqa: E402


def b(name, country="Kenya", email=None, phone=None, website=None):
    contacts = []
    if email:
        contacts.append({"type": "email", "value": email, "source": "web"})
    if phone:
        contacts.append({"type": "phone", "value": phone, "source": "fair"})
    if website:
        contacts.append({"type": "website", "value": website,
                         "source": "web"})
    return {"name": name, "country": country, "contacts": contacts}


# (a, b, same_buyer)
PAIRS = [
    (b("Kilima Truck Parts Ltd"), b("KILIMA TRUCK PARTS"), True),
    (b("Kilima Truck Parts, LLC"), b("Kilima Truck Parts"), True),
    (b("Société Pneu Dakar", "Senegal"), b("Societe Pneu Dakar", "Senegal"), True),
    (b("Alpha & Beta Tyres"), b("Alpha and Beta Tyres Ltd"), True),
    (b("KTP East Africa", email="info@kilima.example"),
     b("Kilima Truck Parts", email="sales@kilima.example"), True),
    (b("Alpha Tyres", phone="+254 700 111 222"),
     b("Alpha Tire Co", phone="254700111222"), True),
    (b("Kilima Truck Parts"), b("Kilima Truck Part"), True),
    (b("Gulf Road Supply LLC", "UAE"), b("Gulf Road Supply", "UAE"), True),
    (b("Kilima Truck Parts", "Kenya"), b("Kilima Truck Parts", "Tanzania"), False),
    (b("Kilima Truck Parts"), b("Kilima Tyre Centre"), False),
    (b("Alpha Tyres", email="alpha@gmail" + ".com"),
     b("Beta Tyres", email="beta@gmail" + ".com"), False),
    (b("Truck Parts Ltd"), b("Truck Parts LLC"), False),
    (b("Alpha Tyres", phone="+000 0000 0000"),
     b("Beta Motors", "Uganda", phone="+000 0000 0000"), False),
    (b("Dar Tyre Centre", "Tanzania"), b("Dar Truck Parts", "Tanzania"), False),
    (b("Apapa Wheels Ltd", "Nigeria"), b("Apapa Tyre Depot", "Nigeria"), False),
    (b("Santos Pneus", "Brazil"), b("Santos Pneus Comercio", "Brazil"), False),
    # Hard cases added 2026-12-25: each one is a merge a looser rule
    # would get wrong, or a spelling variant a stricter one misses.
    (b("Al-Noor Tyres Ltd", "UAE"), b("Al Noor Tyres", "UAE"), True),
    (b("Rhein Reifen GmbH", "Germany"), b("Rhein Reifen", "Germany"), True),
    (b("KTP East Africa", website="https://www.kilima.example/about"),
     b("Kilima Truck Parts", website="kilima.example"), True),
    (b("Alpha Tyres", phone="1234567"),
     b("Beta Motors", "Uganda", phone="1234567"), False),
    (b("Alpha Tyres", email="alpha@outlook" + ".com"),
     b("Beta Tyres", email="beta@outlook" + ".com"), False),
    (b("Kilima Truck Part", "Kenya"),
     b("Kilima Truck Parts", "Tanzania"), False),
    (b("Global Trading Ltd", "Kenya"),
     b("Global Trading LLC", "Uganda"), False),
    (b("Mombasa Tyre Centre"), b("Mombasa Truck Centre"), False),
]


def scores():
    """(precision, recall, tp, fp, fn, tn) on the labelled pairs."""
    tp = fp = fn = tn = 0
    for a, bb, same in PAIRS:
        got = dedup.pair_reason(a, bb) is not None
        if got and same:
            tp += 1
        elif got:
            fp += 1
        elif same:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    return precision, recall, tp, fp, fn, tn


def main():
    tp = fp = fn = tn = 0
    for a, bb, same in PAIRS:
        got = dedup.pair_reason(a, bb) is not None
        if got and same:
            tp += 1
        elif got:
            fp += 1
            print("false merge:", a["name"], "/", bb["name"])
        elif same:
            fn += 1
            print("missed:", a["name"], "/", bb["name"])
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    print(f"{len(PAIRS)} labelled synthetic pairs: "
          f"precision {precision:.2f}, recall {recall:.2f} "
          f"(tp {tp}, fp {fp}, fn {fn}, tn {tn})")


if __name__ == "__main__":
    main()
