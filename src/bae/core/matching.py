"""Bank reconciliation: which posted invoices a bank line pays. Candidates come from amounts and dates (one invoice,
several invoices of one supplier, or an instalment); a logistic model scores each candidate from amount, date, name
and invoice-number evidence; a greedy assignment never uses a bank line or an invoice twice."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression

from bae.core.schemas import BankLine, Match
from bae.core.text import bank_key, fold, similarity, supplier_key


@dataclass
class OpenInvoice:
    id: str
    supplier: str
    number: str | None
    day: int
    gross: float


@dataclass
class Candidate:
    line: BankLine
    invoices: list[OpenInvoice]
    kind: str                       # single, group, instalment


FEATURES = ["exact", "rel_diff", "gap", "gap_neg", "name_sim", "number_in_label", "same_amount_open", "group", "instalment", "card"]


def candidates(lines: Sequence[BankLine], open_: Sequence[OpenInvoice], cfg: dict[str, Any]) -> list[Candidate]:
    lo, hi = cfg["date_window_days"]
    tol = cfg["amount_tolerance_eur"]
    out: list[Candidate] = []
    by_sup: dict[str, list[OpenInvoice]] = {}
    for inv in open_:
        by_sup.setdefault(supplier_key(inv.supplier), []).append(inv)
    for ln in lines:
        if ln.amount <= 0:
            continue
        near = [i for i in open_ if lo <= ln.day - i.day <= hi]
        out += [Candidate(ln, [i], "single") for i in near if abs(i.gross - ln.amount) <= tol]
        label = bank_key(ln.label)
        for sup, invs in by_sup.items():
            if similarity(label, sup) < 0.25:
                continue
            pool = [i for i in invs if lo <= ln.day - i.day <= hi]
            for k in range(2, cfg["max_group"] + 1):
                for combo in itertools.combinations(pool, k):
                    if abs(sum(i.gross for i in combo) - ln.amount) <= tol * k:
                        out.append(Candidate(ln, list(combo), "group"))
            if "acompte" in fold(ln.label):
                out += [Candidate(ln, [i], "instalment") for i in pool if ln.amount < i.gross - tol]
    return out


def features(c: Candidate, open_: Sequence[OpenInvoice]) -> list[float]:
    total = sum(i.gross for i in c.invoices)
    gap = c.line.day - min(i.day for i in c.invoices)
    label = bank_key(c.line.label)
    name = max(similarity(label, supplier_key(i.supplier)) for i in c.invoices)
    num = float(any(i.number and fold(i.number) in fold(c.line.label) for i in c.invoices))
    same = sum(1 for i in open_ if abs(i.gross - c.line.amount) <= 0.01)
    return [float(abs(total - c.line.amount) <= 0.01), abs(total - c.line.amount) / max(total, 1), gap / 30, float(gap < 0), name, num,
            min(same, 5) / 5, float(c.kind == "group"), float(c.kind == "instalment"), float(c.line.label.startswith("CB "))]


class Matcher:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.model = LogisticRegression(C=1.0, max_iter=2000)

    def fit(self, x: np.ndarray, y: np.ndarray) -> Matcher:
        self.model.fit(x, y)
        return self

    def match(self, lines: Sequence[BankLine], open_: Sequence[OpenInvoice]) -> list[Match]:
        cands = candidates(lines, open_, self.cfg)
        if not cands:
            return []
        p = self.model.predict_proba(np.array([features(c, open_) for c in cands]))[:, 1]
        used_lines: set[str] = set()
        used_inv: set[str] = set()
        out = []
        for i in np.argsort(-p):
            c = cands[int(i)]
            ids = [inv.id for inv in c.invoices]
            if c.line.id in used_lines or (c.kind != "instalment" and used_inv & set(ids)):
                continue
            used_lines.add(c.line.id)
            if c.kind != "instalment":
                used_inv |= set(ids)
            out.append(Match(bank_line=c.line.id, invoices=ids, p=float(p[int(i)])))
        return out
