"""Trains the global models on last year's postings from other accounting firms (a separate simulated population),
so the firms in the experiment start cold, like a firm onboarding onto the platform."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from bae.core.accounts import AccountModel, Item
from bae.core.matching import Matcher, OpenInvoice, candidates, features
from bae.world.books import Books


@dataclass
class Trained:
    accounts: AccountModel
    matcher: Matcher
    history_accuracy: float


def train(seed: int, wcfg: dict[str, Any], ecfg: dict[str, Any], chart: dict[str, Any]) -> Trained:
    other = Books(seed + 1000, wcfg, chart)
    sector = {d.id: d.sector for d in other.dossiers}
    items, labels = [], []
    x, y = [], []
    for m in range(1, wcfg["months"] + 1):
        invs, pays = other.month(m)
        for inv in invs:
            items.append(Item(other.suppliers[inv.supplier].name, inv.description, inv.net, sector[inv.dossier], inv.rates))
            labels.append(inv.account)
        if m <= 4:   # bank matching examples
            by_d: dict[str, list[OpenInvoice]] = {}
            for inv in invs:
                by_d.setdefault(inv.dossier, []).append(OpenInvoice(inv.id, other.suppliers[inv.supplier].name, inv.number, inv.day, inv.gross))
            truth = {p.line.id: set(p.invoices) for p in pays}
            for d, open_ in by_d.items():
                lines = [p.line for p in pays if p.line.dossier == d]
                for c in candidates(lines, open_, ecfg["matching"]):
                    x.append(features(c, open_))
                    y.append(int({i.id for i in c.invoices} == truth.get(c.line.id, set()) or (c.kind == "instalment" and truth.get(c.line.id) == {c.invoices[0].id})))
        if len(items) >= wcfg["history_invoices"]:
            break
    n = len(items)
    cut = int(n * 0.85)
    accs = sorted(chart["accounts"])
    model = AccountModel(accs, seed).fit(items[:cut], labels[:cut]).calibrate(items[cut:], labels[cut:])
    p = model.proba(items[cut:])
    acc = float(np.mean([accs[int(i)] == lab for i, lab in zip(p.argmax(1), labels[cut:], strict=True)]))
    return Trained(model, Matcher(ecfg["matching"]).fit(np.array(x), np.array(y)), acc)
