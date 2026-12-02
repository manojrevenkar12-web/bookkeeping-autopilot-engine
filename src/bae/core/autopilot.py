"""The engine: read each invoice, suggest its posting, decide whether to post it alone, learn from every review,
and reconcile the bank."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from bae.core import extraction as X
from bae.core.accounts import AccountModel, Item, Memory
from bae.core.gate import Gate
from bae.core.matching import Matcher, OpenInvoice
from bae.core.model import Model
from bae.core.schemas import BankLine, Decision, Document, Extraction, Format, Match, Suggestion
from bae.core.text import similarity, supplier_key


@dataclass
class Flags:
    memory: bool = True          # learn each firm's and dossier's habits from reviews
    facturx: bool = True         # parse e-invoices instead of sending them to the document model
    checks: bool = True          # arithmetic checks on every reading
    certified_gate: bool = True  # thresholds certified per dossier; False = one raw threshold
    raw_threshold: float = 0.9


@dataclass
class Posting:
    doc: str
    firm: str
    dossier: str
    extraction: Extraction
    suggestion: Suggestion
    decision: Decision
    model_top: str


@dataclass
class Engine:
    accounts: AccountModel
    matcher: Matcher
    model: Model | None
    cfg: dict[str, Any]
    chart: dict[str, Any]
    flags: Flags = field(default_factory=Flags)
    memory: Memory | None = None
    gate: Gate | None = None
    match_gate: Gate | None = None
    directory: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))

    def __post_init__(self) -> None:
        if self.memory is None:
            self.memory = Memory(self.cfg["memory"]["prior_strength"])

    # ---- reading ------------------------------------------------------------------------------------------------------
    async def read(self, docs: Sequence[Document]) -> list[Extraction]:
        legal = self.chart["legal_vat_rates"]
        ecfg, lat = self.cfg["extraction"], self.cfg["latency_ms"]

        async def one(d: Document) -> Extraction:
            if d.format == Format.FACTURX and not self.flags.facturx and self.model is not None:
                ex = await self.model.extract(d)
                ex.checks_passed = X.check(ex, ecfg, legal) if self.flags.checks else True
                return ex
            return await X.extract(d, self.model, ecfg, legal, lat, use_checks=self.flags.checks)

        return list(await asyncio.gather(*(one(d) for d in docs)))

    def resolve_supplier(self, dossier: str, name: str | None) -> str:
        """Reuse a supplier name already seen in this dossier when a scan mangled it."""
        if not name:
            return ""
        key = supplier_key(name)
        known = self.directory[dossier]
        if key in known:
            return key
        best = max(known, key=lambda k: similarity(k, key), default=None)
        if best is not None and similarity(best, key) >= self.cfg["extraction"]["supplier_match"]:
            return best
        known.append(key)
        return key

    def reliability(self, ex: Extraction) -> float:
        r = self.cfg["extraction"]["reliability"]
        if not ex.checks_passed:
            return float(r["unchecked"])
        if ex.method == "facturx":
            return float(r["facturx"])
        return float(r["rules_checked"] if ex.method == "rules" else min(r["model_checked"], max(ex.confidence, 0.5)))

    # ---- suggesting ---------------------------------------------------------------------------------------------------
    def suggest(self, docs: Sequence[Document], exs: Sequence[Extraction], sector: dict[str, str]) -> list[Posting]:
        assert self.memory is not None
        names = [self.resolve_supplier(d.dossier, e.supplier) for d, e in zip(docs, exs, strict=True)]
        items = [Item(n, e.description, e.net or 0.0, sector[d.dossier], e.rates) for d, e, n in zip(docs, exs, names, strict=True)]
        probs = self.accounts.proba(items) if items else np.zeros((0, len(self.accounts.accounts)))
        out = []
        for d, e, name, p in zip(docs, exs, names, probs, strict=True):
            top = self.accounts.accounts[int(p.argmax())]
            post, source = self.memory.posterior(d.firm, d.dossier, name, p, self.accounts.accounts) if self.flags.memory else (p, "model")
            order = np.argsort(-post)
            acc = self.accounts.accounts[int(order[0])]
            score = float(post[order[0]]) * self.reliability(e)
            sug = Suggestion(account=acc, vat_rate=max(e.rates) if e.rates else 0.0, p=score, source=source,
                             alternatives=[(self.accounts.accounts[int(i)], float(post[i])) for i in order[1:3]])
            out.append(Posting(d.id, d.firm, d.dossier, e, sug, self.decide(self.gate, d.firm, d.dossier, score), top))
        return out

    def decide(self, gate: Gate | None, firm: str, dossier: str, score: float) -> Decision:
        if not self.flags.certified_gate:
            return Decision(automate=score >= self.flags.raw_threshold, threshold=self.flags.raw_threshold, scope="global", labels=0)
        if gate is None:
            return Decision(automate=False, threshold=None, scope="none", labels=0)
        return gate.decide(firm, dossier, score)

    # ---- learning -----------------------------------------------------------------------------------------------------
    def learn(self, posting: Posting, account: str) -> None:
        """An accountant confirmed or corrected a posting: remember it for the next invoice."""
        if self.flags.memory and self.memory is not None:
            self.memory.learn(posting.firm, posting.dossier, self.resolve_supplier(posting.dossier, posting.extraction.supplier), posting.model_top, account)

    def refit_gates(self, postings: Sequence[tuple[str, str, float, bool]], matches: Sequence[tuple[str, str, float, bool]]) -> None:
        g = self.cfg["gate"]
        self.gate = Gate.fit(postings, g)
        self.match_gate = Gate.fit(matches, g)

    # ---- bank ---------------------------------------------------------------------------------------------------------
    def reconcile(self, firm: str, dossier: str, lines: Sequence[BankLine], open_: Sequence[OpenInvoice]) -> list[tuple[Match, Decision]]:
        return [(m, self.decide(self.match_gate, firm, dossier, m.p)) for m in self.matcher.match(lines, open_)]
