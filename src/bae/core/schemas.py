"""Typed records the engine reads and writes. Nothing here knows about the simulation."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Format(StrEnum):
    FACTURX = "facturx"        # structured e-invoice (CII XML)
    PDF = "pdf"                # PDF with a text layer
    SCAN = "scan"              # photo or scan, text from OCR


class Document(BaseModel):
    id: str
    dossier: str
    firm: str
    format: Format
    content: str               # XML for Factur-X, text otherwise
    received: int              # day number


class Extraction(BaseModel):
    supplier: str | None = None
    number: str | None = None
    day: int | None = None
    net: float | None = None   # total excluding VAT (HT)
    vat: float | None = None
    gross: float | None = None  # total including VAT (TTC)
    rates: list[float] = Field(default_factory=list)
    description: str = ""
    method: str = ""           # facturx, rules, model
    checks_passed: bool = False
    confidence: float = 0.0
    latency_ms: float = 0.0
    tokens: int = 0


class Suggestion(BaseModel):
    account: str
    vat_rate: float
    p: float                   # calibrated probability the whole posting is right
    source: str                # dossier_memory, firm_memory, model, rule
    alternatives: list[tuple[str, float]] = Field(default_factory=list)


class BankLine(BaseModel):
    id: str
    dossier: str
    day: int
    amount: float              # positive = money out
    label: str


class Match(BaseModel):
    bank_line: str
    invoices: list[str]
    p: float


class Decision(BaseModel):
    automate: bool
    threshold: float | None
    scope: str                 # dossier, firm, none
    labels: int


class Finding(BaseModel):
    kind: str                  # duplicate, vat_rate, capitalise, amount_outlier, suspense
    entries: list[str]
    score: float
    detail: str
