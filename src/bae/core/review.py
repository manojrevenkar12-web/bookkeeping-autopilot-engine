"""Revision Autopilot: the checks an accountant runs on a year of postings before closing it, ranked so the reviewer
sees the most likely problems first: duplicates, a VAT rate that does not fit the account, equipment that should have
been capitalised, an amount far from the supplier's usual, entries left in the suspense account."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import numpy as np

from bae.core.schemas import Finding
from bae.core.text import supplier_key

EXPENSE_EQUIPMENT = {"6063", "6064"}


@dataclass
class Entry:
    id: str
    dossier: str
    supplier: str
    number: str | None
    day: int
    net: float
    vat: float
    rates: list[float]
    account: str


def review(entries: Sequence[Entry], chart: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    acc = chart["accounts"]
    cap = chart["capitalise_above_eur"]
    by_sup: dict[tuple[str, str], list[Entry]] = defaultdict(list)
    for e in entries:
        by_sup[(e.dossier, supplier_key(e.supplier))].append(e)
    for group in by_sup.values():
        group = sorted(group, key=lambda e: e.day)
        for a, b in pairwise(group):
            same_number = a.number is not None and a.number == b.number
            if same_number or (abs(a.net - b.net) < 0.01 and b.day - a.day <= 20 and a.net > 30):
                out.append(Finding(kind="duplicate", entries=[a.id, b.id], score=0.95 if same_number else 0.7,
                                   detail=f"same {'number' if same_number else 'amount'} twice within {b.day - a.day} days"))
        nets = np.log([max(e.net, 1.0) for e in group])
        if len(group) >= 5:
            med = float(np.median(nets))
            mad = float(np.median(np.abs(nets - med))) or 0.1
            for e, v in zip(group, nets, strict=True):
                z = abs(v - med) / (1.4826 * mad)
                if z > 3.5:
                    out.append(Finding(kind="amount_outlier", entries=[e.id], score=min(0.9, 0.4 + z / 30), detail=f"{z:.1f} robust z from this supplier's usual amount"))
    usual_rates: dict[tuple[str, str], tuple[tuple[float, ...], float]] = {}
    for key, group in by_sup.items():
        counts: dict[tuple[float, ...], int] = defaultdict(int)
        for e in group:
            counts[tuple(sorted(e.rates))] += 1
        mode = max(counts, key=lambda k: counts[k])
        usual_rates[key] = (mode, counts[mode] / len(group))
    for e in entries:
        mode, share = usual_rates[(e.dossier, supplier_key(e.supplier))]
        n = len(by_sup[(e.dossier, supplier_key(e.supplier))])
        if n >= 3 and share >= 0.6 and not set(e.rates) & set(mode):
            # this supplier charges another rate (a second rate on part of a bill is normal; no shared rate is not)
            out.append(Finding(kind="vat_rate", entries=[e.id], score=0.75, detail=f"VAT {e.rates}; this supplier usually charges {list(mode)}"))
        else:
            usual = acc.get(e.account, {}).get("vat")
            if usual is not None and e.rates and usual not in e.rates and (usual == 0 or 0 in e.rates):
                out.append(Finding(kind="vat_rate", entries=[e.id], score=0.6, detail=f"VAT {e.rates} on {e.account}, which is usually {usual} %"))
        if e.account in EXPENSE_EQUIPMENT and e.net > cap:
            out.append(Finding(kind="capitalise", entries=[e.id], score=0.85, detail=f"{e.net:.2f} EUR on {e.account}: above the {cap} EUR asset threshold"))
        if e.account == "471":
            out.append(Finding(kind="suspense", entries=[e.id], score=0.9, detail="still in the suspense account"))
    return sorted(out, key=lambda f: -f.score)
