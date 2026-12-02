"""A simulated document model and LLM with the error profile in config/model.yaml, scored against known truth.
Randomness is keyed by document, so every design gets the same luck."""

from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from bae.core.model import AccountGuess
from bae.core.schemas import Document, Extraction
from bae.world.books import Invoice


@dataclass
class SimModel:
    seed: int
    cfg: dict[str, Any]
    chart: dict[str, Any]
    truth: dict[str, tuple[Invoice, str]] = field(default_factory=dict)   # doc id -> (invoice, supplier name)
    name: str = "sim"

    def rng(self, key: str, tag: str) -> np.random.Generator:
        return np.random.default_rng([self.seed, zlib.crc32(key.encode()), zlib.crc32(tag.encode())])

    async def extract(self, doc: Document) -> Extraction:
        inv, sup = self.truth[doc.id]
        c = self.cfg["extract"]
        r = self.rng(doc.id, "extract")
        net, vat, gross, rates = inv.net, inv.vat, inv.gross, list(inv.rates)
        wrong = r.random() < c["field_error"][doc.format.value]
        if wrong:
            if r.random() < 0.2:   # consistent misreading: all totals scaled, so the arithmetic still adds up
                f = float(r.choice([0.1, 10.0, 0.9]))
                net, vat, gross = round(net * f, 2), round(vat * f, 2), round(gross * f, 2)
            else:
                which = int(r.integers(3))
                bump = float(r.choice([-9.0, 9.0, -90.0, 0.9, 1.8]))
                net, vat, gross = [round(v + bump, 2) if i == which else v for i, v in enumerate((net, vat, gross))]
        if len(rates) > 1 and r.random() < c["multi_rate_error"]:
            rates, wrong = [max(rates)], True
        conf = float(r.beta(*c["confidence_when_wrong"])) if wrong else float(r.beta(*c["confidence_when_right"]))
        return Extraction(supplier=sup, number=inv.number, day=inv.day, net=net, vat=vat, gross=gross, rates=rates, description=inv.description,
                          method="model", confidence=conf, latency_ms=float(c["latency_ms"] * np.exp(0.3 * r.standard_normal())), tokens=2200)

    async def suggest(self, doc_id: str, supplier: str, description: str, net: float, accounts: list[str]) -> AccountGuess:
        inv, _ = self.truth[doc_id]
        c = self.cfg["suggest"]
        r = self.rng(doc_id, "suggest")
        opts = self.chart["kinds"][inv.kind]
        if r.random() < c["wrong_kind"]:
            acc = str(r.choice(accounts))
        elif inv.kind == "computer":
            acc = "2183" if (net > self.chart["capitalise_above_eur"]) == (r.random() < 0.85) else "6063"
        else:
            acc = opts[0] if r.random() < c["majority_account"] or len(opts) == 1 else str(r.choice(opts[1:]))
        right = acc == inv.account
        conf = float(r.beta(*c["confidence_when_right"])) if right else float(r.beta(*c["confidence_when_wrong"]))
        return AccountGuess(account=acc, confidence=conf, tokens=600, latency_ms=900.0)
