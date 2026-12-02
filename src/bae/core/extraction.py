"""Reads an invoice. The simplest reliable reader goes first:

1. Factur-X e-invoices are structured XML: parse them, no model.
2. PDFs and scans: rules read the totals and VAT lines, then arithmetic checks them (excl. VAT + VAT = total, VAT =
   excl. VAT x a legal rate). Most documents stop here.
3. Only documents that fail the checks go to the document model, and its answer must pass the same checks to be
   trusted."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any, Protocol

from bae.core.schemas import Document, Extraction, Format
from bae.core.text import parse_amount

EPOCH = date(2026, 1, 1)
NS = {"rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
      "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
      "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"}


class DocumentModel(Protocol):
    async def extract(self, doc: Document) -> Extraction: ...


def to_day(d: date) -> int:
    return (d - EPOCH).days


def parse_facturx(xml: str) -> Extraction:
    root = ET.fromstring(xml)

    def text(path: str) -> str | None:
        el = root.find(path, NS)
        return el.text if el is not None and el.text is not None else None

    raw = text(".//ram:IssueDateTime/udt:DateTimeString")
    day = to_day(date(int(raw[:4]), int(raw[4:6]), int(raw[6:8]))) if raw else None
    rates = sorted({float(el.text or 0) for el in root.findall(".//ram:ApplicableTradeTax/ram:RateApplicablePercent", NS)})
    s = ".//ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:"
    net, vat, gross = (float(text(s + k) or "nan") for k in ("TaxBasisTotalAmount", "TaxTotalAmount", "GrandTotalAmount"))
    return Extraction(supplier=text(".//ram:SellerTradeParty/ram:Name"), number=text(".//rsm:ExchangedDocument/ram:ID"), day=day,
                      net=net, vat=vat, gross=gross, rates=rates, description=text(".//ram:SpecifiedTradeProduct/ram:Name") or "",
                      method="facturx")


_NUMBER = re.compile(r"(?:facture|invoice|fact\.?)\s*(?:n[°o]|no\.?|#)?\s*:?\s*([A-Z0-9][A-Z0-9\-/]{2,})", re.IGNORECASE)
_DATE = re.compile(r"([0-3OolI][0-9OolIS])/([01OolI][0-9OolIS])/(2[0O][0-9OolIS]{2})")
_VAT_LINE = re.compile(r"t\.?v\.?a\.?\s*\(?\s*([0-9OolIS]{1,2}(?:[.,][0-9OolIS])?)\s*%\)?(?:\s*\(base\s*([^)]*)\))?\s*:?\s*(.*)$", re.IGNORECASE)
_DIG = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5"})


def _amount_after(line: str, keys: tuple[str, ...]) -> float | None:
    low = line.lower()
    for k in keys:
        i = low.find(k)
        if i >= 0:
            return parse_amount(line[i + len(k):])
    return None


def parse_text(text: str) -> Extraction:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    ex = Extraction(supplier=lines[0] if lines else None, method="rules")
    if m := _NUMBER.search(text):
        ex.number = m.group(1)
    if m := _DATE.search(text):
        try:
            d, mo, y = (int(g.translate(_DIG)) for g in m.groups())
            ex.day = to_day(date(y, mo, d))
        except ValueError:
            ex.day = None
    vat_total, rates, bases = 0.0, [], []
    for ln in lines:
        low = ln.lower().replace(".", "")
        if (v := _VAT_LINE.search(ln)) and "ttc" not in low:
            rate = float(v.group(1).translate(_DIG).replace(",", "."))
            amt = parse_amount(v.group(3))
            if amt is not None:
                rates.append(rate)
                vat_total += amt
                bases.append(parse_amount(v.group(2)) if v.group(2) else None)
        elif ("ttc" in low or "net a payer" in low or "net à payer" in low) and ex.gross is None:
            ex.gross = _amount_after(ln, ("ttc", "payer"))
        elif (" ht" in f" {low}" or "hors taxe" in low) and ex.net is None:
            ex.net = _amount_after(ln, ("ht", "hors taxes", "hors taxe"))
        elif ln.lower().startswith(("objet", "désignation", "designation", "description")):
            ex.description = ln.split(":", 1)[-1].strip()
    ex.rates = sorted(set(rates))
    ex.vat = round(vat_total, 2) if rates else None
    # one missing total can be recovered from the other two; the checks below still apply
    if ex.net is None and ex.gross is not None and ex.vat is not None:
        ex.net = round(ex.gross - ex.vat, 2)
    if ex.gross is None and ex.net is not None and ex.vat is not None:
        ex.gross = round(ex.net + ex.vat, 2)
    return ex


def check(ex: Extraction, cfg: dict[str, Any], legal_rates: list[float]) -> bool:
    """The arithmetic a bookkeeper would do before trusting the numbers."""
    if None in (ex.net, ex.vat, ex.gross, ex.day) or not ex.supplier or not ex.rates:
        return False
    assert ex.net is not None and ex.vat is not None and ex.gross is not None
    if abs(ex.net + ex.vat - ex.gross) > cfg["sum_tolerance_eur"] or ex.net <= 0:
        return False
    if any(r not in legal_rates for r in ex.rates):
        return False
    if len(ex.rates) == 1:
        return bool(abs(ex.net * ex.rates[0] / 100 - ex.vat) <= cfg["rate_tolerance_eur"])
    lo, hi = ex.net * min(ex.rates) / 100, ex.net * max(ex.rates) / 100
    return bool(lo - cfg["rate_tolerance_eur"] <= ex.vat <= hi + cfg["rate_tolerance_eur"])


async def extract(doc: Document, model: DocumentModel | None, cfg: dict[str, Any], legal_rates: list[float],
                  latency: dict[str, float], use_checks: bool = True) -> Extraction:
    if doc.format == Format.FACTURX:
        ex = parse_facturx(doc.content)
        ex.latency_ms = latency["parse_facturx"]
    else:
        ex = parse_text(doc.content)
        ex.latency_ms = latency["rules_text"]
    ex.checks_passed = check(ex, cfg, legal_rates)
    if not use_checks:
        ex.checks_passed = ex.gross is not None
    if not ex.checks_passed and model is not None and cfg["model_fallback"]:
        m = await model.extract(doc)
        m.checks_passed = check(m, cfg, legal_rates) if use_checks else True
        m.latency_ms += ex.latency_ms
        ex = m
    ex.confidence = 1.0 if ex.checks_passed else min(ex.confidence, 0.5) if ex.method == "model" else 0.2
    return ex
