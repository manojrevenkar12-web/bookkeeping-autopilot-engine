"""HTTP API. Each part works on its own, so another team (or Pennylane's orchestrator agent) can call just the piece
it needs: read a document, suggest a posting, record a review, reconcile a bank line, run the year-end checks.
`/ping` and `/invocations` follow the SageMaker hosting contract; Prometheus counters at `/metrics`."""

from __future__ import annotations

import itertools
from collections import Counter
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from bae.core.autopilot import Engine, Posting
from bae.core.matching import OpenInvoice
from bae.core.review import Entry, review
from bae.core.schemas import BankLine, Document, Finding, Format


class DocIn(BaseModel):
    dossier: str = Field(min_length=1, max_length=64)
    firm: str = Field(min_length=1, max_length=64)
    sector: str = "services"
    format: Format
    content: str = Field(min_length=1, max_length=200_000)


class ReviewIn(BaseModel):
    posting_id: str
    account: str


class OpenIn(BaseModel):
    id: str
    supplier: str
    number: str | None = None
    day: int
    gross: float


class ReconcileIn(BaseModel):
    firm: str
    dossier: str
    lines: list[BankLine]
    open_invoices: list[OpenIn]


class EntryIn(BaseModel):
    id: str
    dossier: str
    supplier: str
    number: str | None = None
    day: int
    net: float
    vat: float
    rates: list[float]
    account: str


def create_app(engine: Engine, examples: list[dict[str, Any]] | None = None) -> FastAPI:
    app = FastAPI(title="bookkeeping-autopilot-engine")
    ids = itertools.count(1)
    postings: dict[str, Posting] = {}
    counters: Counter[str] = Counter()

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "accounts": len(engine.accounts.accounts), "examples": examples or []}

    @app.get("/ping")
    def ping() -> dict[str, str]:
        return {"status": "ok"}

    async def _suggest(body: DocIn) -> dict[str, Any]:
        doc = Document(id=f"api-{next(ids)}", dossier=body.dossier, firm=body.firm, format=body.format, content=body.content, received=0)
        ex = (await engine.read([doc]))[0]
        p = engine.suggest([doc], [ex], {body.dossier: body.sector})[0]
        postings[doc.id] = p
        counters[f'bae_suggestions_total{{automate="{str(p.decision.automate).lower()}"}}'] += 1
        return {"posting_id": doc.id, "extraction": ex.model_dump(), "suggestion": p.suggestion.model_dump(), "decision": p.decision.model_dump()}

    @app.post("/v1/documents/read")
    async def read(body: DocIn) -> dict[str, Any]:
        doc = Document(id=f"api-{next(ids)}", dossier=body.dossier, firm=body.firm, format=body.format, content=body.content, received=0)
        ex = (await engine.read([doc]))[0]
        counters[f'bae_reads_total{{method="{ex.method}"}}'] += 1
        return ex.model_dump()

    @app.post("/v1/postings/suggest")
    async def suggest(body: DocIn) -> dict[str, Any]:
        return await _suggest(body)

    @app.post("/invocations")
    async def invocations(body: DocIn) -> dict[str, Any]:
        return await _suggest(body)

    @app.post("/v1/reviews")
    def record(body: ReviewIn) -> dict[str, Any]:
        p = postings.get(body.posting_id)
        if p is None:
            raise HTTPException(404, "unknown posting")
        if body.account not in engine.accounts.accounts:
            raise HTTPException(422, "account not in the chart")
        engine.learn(p, body.account)
        corrected = body.account != p.suggestion.account
        counters[f'bae_reviews_total{{corrected="{str(corrected).lower()}"}}'] += 1
        return {"learned": True, "corrected": corrected}

    @app.post("/v1/bank/reconcile")
    def reconcile(body: ReconcileIn) -> list[dict[str, Any]]:
        res = engine.reconcile(body.firm, body.dossier, body.lines, [OpenInvoice(**o.model_dump()) for o in body.open_invoices])
        return [{"match": m.model_dump(), "decision": d.model_dump()} for m, d in res]

    @app.post("/v1/review/year-end")
    def year_end(entries: list[EntryIn]) -> list[Finding]:
        return review([Entry(**e.model_dump()) for e in entries], engine.chart)

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        return "".join(f"{k} {v}\n" for k, v in sorted(counters.items()))

    return app
