"""Interfaces to the generative models. Models read documents and propose; code checks and decides.

`LiteLLMModel` calls any provider LiteLLM supports (a vision model for documents, a text model for accounts). The lab
uses a simulated model with a stated error profile."""

from __future__ import annotations

import json
from typing import Protocol

from pydantic import BaseModel

from bae.core.schemas import Document, Extraction


class AccountGuess(BaseModel):
    account: str
    confidence: float
    tokens: int = 0
    latency_ms: float = 0.0


class Model(Protocol):
    name: str

    async def extract(self, doc: Document) -> Extraction: ...
    async def suggest(self, doc_id: str, supplier: str, description: str, net: float, accounts: list[str]) -> AccountGuess: ...


EXTRACT_PROMPT = """Read this French supplier invoice. Return JSON with supplier, number, date (YYYY-MM-DD), net (total excl. VAT),
vat (total VAT), gross (total incl. VAT), rates (list of VAT rates in percent), description, confidence (0-1)."""

SUGGEST_PROMPT = """Which account of the French Plan comptable général should this purchase be posted to? Choose one of {accounts}.
Supplier: {supplier}. Description: {description}. Amount excl. VAT: {net} EUR. Return JSON {{"account": str, "confidence": float}}."""


class LiteLLMModel:
    def __init__(self, vision: str, text: str) -> None:
        self.name, self.vision, self.text = f"{vision}|{text}", vision, text

    async def _call(self, model: str, prompt: str, content: str) -> tuple[dict[str, object], int]:
        import litellm  # optional dependency

        r = await litellm.acompletion(model=model, temperature=0, response_format={"type": "json_object"},
                                      messages=[{"role": "system", "content": prompt}, {"role": "user", "content": content}])
        try:
            data = json.loads(r.choices[0].message.content or "{}")
        except ValueError:
            data = {}
        return data, int(getattr(r, "usage", {}).get("total_tokens", 0) or 0)

    async def extract(self, doc: Document) -> Extraction:
        d, tokens = await self._call(self.vision, EXTRACT_PROMPT, doc.content)
        try:
            from datetime import date

            from bae.core.extraction import to_day

            y, m, dd = (int(x) for x in str(d.get("date", "")).split("-"))
            day: int | None = to_day(date(y, m, dd))
        except ValueError:
            day = None

        def num(k: str) -> float | None:
            v = d.get(k)
            return float(v) if isinstance(v, int | float) else None

        rates = d.get("rates")
        return Extraction(supplier=str(d.get("supplier") or "") or None, number=str(d.get("number") or "") or None, day=day,
                          net=num("net"), vat=num("vat"), gross=num("gross"),
                          rates=[float(x) for x in rates] if isinstance(rates, list) else [], description=str(d.get("description") or ""),
                          method="model", confidence=float(num("confidence") or 0.0), tokens=tokens)

    async def suggest(self, doc_id: str, supplier: str, description: str, net: float, accounts: list[str]) -> AccountGuess:
        d, tokens = await self._call(self.text, SUGGEST_PROMPT.format(accounts=accounts, supplier=supplier, description=description, net=net), "")
        acc = str(d.get("account", ""))
        conf = d.get("confidence", 0.0)
        return AccountGuess(account=acc if acc in accounts else accounts[0], confidence=float(conf) if isinstance(conf, int | float) else 0.0,
                            tokens=tokens)
