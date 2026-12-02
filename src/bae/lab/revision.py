"""Revision Autopilot on a year of postings with planted mistakes: what the year-end checks find within a reviewer's
budget, against sampling entries at random and against an LLM reading the ledger."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from bae.core.review import Entry, review
from bae.lab.run import World


def ledger(w: World, months: range | None = None) -> tuple[list[Entry], dict[str, str]]:
    """A year of correct postings, then planted mistakes; returns entries and {entry id: mistake}."""
    r = np.random.default_rng([w.seed, 404])
    pc = w.wcfg["planted_errors"]
    entries, truth = [], {}
    for m in months or range(1, w.wcfg["months"] + 1):
        invs, _, _ = w.months[m]
        for i in invs:
            e = Entry(i.id, i.dossier, w.books.suppliers[i.supplier].name, i.number, i.day, i.net, i.vat, list(i.rates), i.account)
            if i.kind == "computer" and i.net > w.chart["capitalise_above_eur"] and r.random() < pc["missed_capitalisation"]:
                e.account = "6063"
                truth[e.id] = "capitalise"
            elif r.random() < pc["wrong_vat"]:
                e.rates = [20.0] if e.rates != [20.0] else [10.0]
                truth[e.id] = "vat_rate"
            entries.append(e)
            if r.random() < pc["duplicate"]:
                dup = Entry(f"{i.id}-dup", e.dossier, e.supplier, e.number if r.random() < 0.6 else None, e.day + int(r.integers(1, 15)), e.net, e.vat, e.rates, e.account)
                entries.append(dup)
                truth[dup.id] = "duplicate"
            elif r.random() < 0.002:
                e.net, truth[e.id] = round(e.net * 10, 2), "amount_outlier"
    return entries, truth


def evaluate(w: World, budget_share: float = 0.02) -> dict[str, Any]:
    entries, truth = ledger(w)
    found = review(entries, w.chart)
    budget = int(len(entries) * budget_share)
    flagged: list[str] = []
    for f in found:
        for e in f.entries:
            if e not in flagged:
                flagged.append(e)
    top = set(flagged[:budget])
    kinds = sorted(set(truth.values()))
    out: dict[str, Any] = {"entries": len(entries), "planted": len(truth), "budget": budget, "flags": len(flagged)}
    out["by_kind"] = {k: {"planted": sum(v == k for v in truth.values()), "found": sum(1 for e, v in truth.items() if v == k and e in top)} for k in kinds}
    out["recall"] = sum(1 for e in truth if e in top) / max(len(truth), 1)
    out["precision"] = sum(1 for e in top if e in truth) / max(len(top), 1)
    r = np.random.default_rng([w.seed, 405])
    sample = set(r.choice([e.id for e in entries], budget, replace=False))
    out["random_recall"] = sum(1 for e in truth if e in sample) / max(len(truth), 1)
    rc = w.sim.cfg["review"]["recall"]
    hits = [e for e, v in truth.items() if r.random() < rc.get(v, 0.3)]
    out["llm_recall"] = len(hits) / max(len(truth), 1)
    out["llm_false_flags"] = int(len(entries) * w.sim.cfg["review"]["false_flags_per_100"] / 100)
    out["llm_tokens"] = len(entries) * 150
    return out


def frame(out: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(out["by_kind"]).T
