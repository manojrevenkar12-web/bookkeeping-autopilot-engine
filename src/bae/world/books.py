"""The simulated accounting firms, their client companies (dossiers), suppliers, invoices and bank lines, with the
hidden truth: the account and VAT each firm would post, which bank line pays which invoice."""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from xml.sax.saxutils import escape

import numpy as np

from bae.core.extraction import EPOCH, NS
from bae.core.schemas import BankLine, Document, Format
from bae.world import phrases as P


@dataclass
class Supplier:
    id: str
    name: str
    kind: str
    method: str
    recurring: bool
    lo: float
    hi: float


@dataclass
class Dossier:
    id: str
    firm: str
    sector: str
    ocr_error: float
    convention: dict[str, str]                  # kind -> account this dossier's accountant posts to
    suppliers: list[str] = field(default_factory=list)
    volume: int = 20


@dataclass
class Invoice:
    id: str
    dossier: str
    firm: str
    supplier: str
    kind: str
    number: str
    day: int
    net: float
    vat: float
    gross: float
    rates: list[float]
    description: str
    account: str
    month: int
    format: Format = Format.PDF


@dataclass
class Payment:
    line: BankLine
    invoices: list[str]


def fr(x: float) -> str:
    whole, frac = f"{x:.2f}".split(".")
    return f"{int(whole):,}".replace(",", " ") + "," + frac


def ocr(text: str, rate: float, r: np.random.Generator) -> str:
    swaps = {"0": "O", "1": "l", "5": "S", "8": "B", "e": "c", "a": "o", "i": "l", ",": ".", "é": "e"}
    out = []
    for ch in text:
        u = r.random()
        if ch in swaps and u < rate:
            out.append(swaps[ch])
        elif ch != "\n" and u < rate * 0.15:
            continue
        else:
            out.append(ch)
    return "".join(out)


class Books:
    def __init__(self, seed: int, cfg: dict[str, Any], chart: dict[str, Any]) -> None:
        self.seed, self.cfg, self.chart = seed, cfg, chart
        self.r = np.random.default_rng(seed)
        self.suppliers: dict[str, Supplier] = {}
        self.dossiers: list[Dossier] = []
        self._make_suppliers()
        self._make_dossiers()

    # ---- population ---------------------------------------------------------------------------------------------------
    def _make_suppliers(self) -> None:
        r, kinds = self.r, list(P.KINDS)
        weights = np.array([3, 2, 3, 2, 2, 3, 4, 1, 1, 2, 1, 1, 2, 2, 2, 3, 2, 1, 1, 2], dtype=float)
        weights /= weights.sum()
        used: set[str] = set()
        queue = [k for k in kinds for _ in range(3)]          # every kind of purchase has a few suppliers
        while len(self.suppliers) < self.cfg["suppliers"]:
            kind = queue.pop() if queue else str(r.choice(kinds, p=weights))
            parts, _, (lo, hi), rec, methods, _ = P.KINDS[kind]
            name = f"{r.choice(parts)} {r.choice(P.SUFFIX)} {r.choice(P.FORMS)}".strip()
            if name in used:
                continue
            used.add(name)
            sid = f"s{len(self.suppliers)}"
            self.suppliers[sid] = Supplier(sid, name, kind, str(r.choice(methods)), rec, lo, hi)

    def _make_dossiers(self) -> None:
        r, c = self.r, self.cfg
        sectors, sp = zip(*c["sectors"].items(), strict=True)
        by_kind: dict[str, list[str]] = {}
        for s in self.suppliers.values():
            by_kind.setdefault(s.kind, []).append(s.id)
        for f in range(c["firms"]):
            firm = f"f{self.seed}-{f}"
            firm_conv = {k: (opts[0] if r.random() < c["conventions"]["firm_follows_majority"] or len(opts) == 1 else str(r.choice(opts[1:])))
                         for k, opts in self.chart["kinds"].items()}
            for d in range(c["dossiers_per_firm"]):
                sector = str(r.choice(sectors, p=sp))
                conv = dict(firm_conv)
                for k, opts in self.chart["kinds"].items():
                    if len(opts) > 1 and r.random() < c["conventions"]["dossier_override"]:
                        conv[k] = str(r.choice([o for o in opts if o != firm_conv[k]]))
                if sector == "retail":
                    conv["marketplace"] = "607"
                n_sup = int(r.integers(10, 26))
                pool = [sid for k in ("energy", "telecom", "bank_fees", "insurance", "saas", "office_supplies") for sid in r.choice(by_kind[k], 1)]
                pool += list(r.choice(list(self.suppliers), n_sup, replace=False))
                if sector in ("retail", "hospitality"):
                    pool += list(r.choice(by_kind["goods_for_resale"], 2, replace=False))
                if sector == "hospitality":
                    pool += list(r.choice(by_kind["restaurant"], 1))
                self.dossiers.append(Dossier(f"{firm}-d{d}", firm, sector, float(r.uniform(*c["ocr_char_error"].values())), conv,
                                             sorted(set(pool)), int(r.integers(c["invoices_per_dossier_month"]["low"], c["invoices_per_dossier_month"]["high"] + 1))))

    # ---- invoices -----------------------------------------------------------------------------------------------------
    def true_account(self, d: Dossier, kind: str, net: float) -> str:
        if kind == "computer":
            return "2183" if net > self.chart["capitalise_above_eur"] else d.convention["small_equipment"]
        return d.convention[kind]

    def _invoice(self, d: Dossier, s: Supplier, month: int, r: np.random.Generator, k: int) -> Invoice:
        item = s.kind
        if s.kind == "marketplace":   # an online marketplace sells a bit of everything
            item = str(r.choice(["marketplace", "office_supplies", "small_equipment", "computer"], p=[0.4, 0.25, 0.2, 0.15]))
        _, descs, (lo, hi), _, _, rates = P.KINDS[item]
        lo, hi = (lo, hi) if item != s.kind else (s.lo, s.hi)
        net = round(float(math.exp(r.uniform(math.log(lo), math.log(hi)))), 2)
        day = int((date(2026, month, 1) - EPOCH).days + r.integers(0, 28))
        rates = list(rates)
        if d.sector == "hospitality" and s.kind == "goods_for_resale":
            rates = [5.5]
        multi = s.kind in ("restaurant", "goods_for_resale") and r.random() < self.cfg["multi_rate_share"] * 3
        if multi:
            second = 20.0 if rates[0] != 20 else 5.5
            split = round(net * float(r.uniform(0.2, 0.5)), 2)
            vat = round((net - split) * rates[0] / 100, 2) + round(split * second / 100, 2)
            rates = sorted({rates[0], second})
        else:
            vat = round(net * rates[0] / 100, 2)
        num = f"F{month:02d}{int(r.integers(1000, 99999))}"
        return Invoice(f"{d.id}-m{month}-{k}", d.id, d.firm, s.id, item, num, day, net, round(vat, 2), round(net + vat, 2), rates,
                       str(r.choice(descs)), self.true_account(d, item, net), month)

    def month(self, month: int) -> tuple[list[Invoice], list[Payment]]:
        """Invoices received and bank lines booked in one month, for every dossier."""
        c = self.cfg
        invoices: list[Invoice] = []
        payments: list[Payment] = []
        frac = (month - 1) / max(c["months"] - 1, 1)
        fx_share = c["formats_by_month"]["facturx_start"] + frac * (c["formats_by_month"]["facturx_end"] - c["formats_by_month"]["facturx_start"])
        for d in self.dossiers:
            r = np.random.default_rng([self.seed, int(d.id.split("-d")[-1]), int(d.firm.split("-")[-1]), month])
            recurring = [self.suppliers[s] for s in d.suppliers if self.suppliers[s].recurring]
            others = [self.suppliers[s] for s in d.suppliers if not self.suppliers[s].recurring]
            chosen = recurring + list(r.choice(others, max(0, d.volume - len(recurring)), replace=True)) if others else recurring
            for k, s in enumerate(chosen):
                inv = self._invoice(d, s, month, r, k)
                u = r.random()
                inv.format = Format.FACTURX if u < fx_share else (Format.SCAN if r.random() < c["formats_by_month"]["scan_share_of_rest"] else Format.PDF)
                invoices.append(inv)
            payments += self._payments(d, [i for i in invoices if i.dossier == d.id], r)
        return invoices, payments

    def _payments(self, d: Dossier, invs: list[Invoice], r: np.random.Generator) -> list[Payment]:
        pc, out = self.cfg["payments"], []
        by_sup: dict[str, list[Invoice]] = {}
        for inv in invs:
            by_sup.setdefault(inv.supplier, []).append(inv)
        for sid, group in by_sup.items():
            s = self.suppliers[sid]
            todo = list(group)
            while todo:
                inv = todo.pop()
                if r.random() < pc["unpaid_share"]:
                    continue
                lo, hi = pc["delay_days"][s.method]
                day = inv.day + int(r.integers(lo, hi + 1))
                if s.method == "transfer" and todo and r.random() < pc["grouped_share"] * 3:
                    extra = [todo.pop() for _ in range(min(len(todo), int(r.integers(1, 3))))]
                    batch = [inv, *extra]
                    amount = round(sum(i.gross for i in batch), 2)
                    label = f"VIR SEPA {s.name.upper()} FACT {' '.join(i.number for i in batch)}"
                    out.append(Payment(BankLine(id=f"b-{inv.id}", dossier=d.id, day=day, amount=amount, label=label), [i.id for i in batch]))
                    continue
                if s.method == "transfer" and r.random() < pc["partial_share"] * 3:
                    half = round(inv.gross / 2, 2)
                    for j, amt in enumerate((half, round(inv.gross - half, 2))):
                        out.append(Payment(BankLine(id=f"b-{inv.id}-{j}", dossier=d.id, day=day + 30 * j, amount=amt,
                                                    label=f"VIR SEPA {s.name.upper()} ACOMPTE {inv.number}"), [inv.id]))
                    continue
                out.append(Payment(BankLine(id=f"b-{inv.id}", dossier=d.id, day=day, amount=inv.gross, label=self.bank_label(s, inv, day, r)), [inv.id]))
        for j in range(int(r.integers(2, 6))):
            out.append(Payment(BankLine(id=f"b-{d.id}-o{j}-{invs[0].month if invs else 0}", dossier=d.id, day=int(invs[0].day if invs else 0),
                                        amount=round(float(r.uniform(50, 4000)), 2), label=f"{r.choice(P.OTHER_LINES)} {int(r.integers(100, 999))}"), []))
        return out

    @staticmethod
    def bank_label(s: Supplier, inv: Invoice, day: int, r: np.random.Generator) -> str:
        d = EPOCH + timedelta(days=day)
        name = s.name.upper()
        if s.method == "sepa_debit":
            return f"PRLV SEPA {name} {int(r.integers(10**6, 10**7))}"
        if s.method == "card":
            short = name.split()[0][:8] + (" " + name.split()[1][:4] if len(name.split()) > 1 and r.random() < 0.5 else "")
            return f"CB {short} {d:%d/%m}"
        return f"VIR SEPA {name}" + (f" FACT {inv.number}" if r.random() < 0.6 else "")

    # ---- documents ----------------------------------------------------------------------------------------------------
    def document(self, inv: Invoice, d: Dossier) -> Document:
        s = self.suppliers[inv.supplier]
        r = np.random.default_rng([self.seed, zlib.crc32(inv.id.encode())])
        if inv.format == Format.FACTURX:
            content = facturx_xml(inv, s.name)
        else:
            content = invoice_text(inv, s.name, r)
            if inv.format == Format.SCAN:
                content = ocr(content, d.ocr_error, r)
        return Document(id=inv.id, dossier=inv.dossier, firm=inv.firm, format=inv.format, content=content, received=inv.day + int(r.integers(0, 6)))


def invoice_text(inv: Invoice, supplier: str, r: np.random.Generator) -> str:
    ht, tva, ttc = P.HEADERS[int(r.integers(len(P.HEADERS)))]
    d = EPOCH + timedelta(days=inv.day)
    lines = [supplier, f"{int(r.integers(1, 120))} {r.choice(P.STREETS)}", str(r.choice(P.CITIES)),
             f"FACTURE N° {inv.number}" if r.random() < 0.7 else f"Facture n° : {inv.number}", f"Date : {d:%d/%m/%Y}",
             f"Désignation : {inv.description}", "", f"{ht}    {fr(inv.net)} €"]
    if len(inv.rates) == 1:
        lines.append(f"{tva.format(r=_rate(inv.rates[0]))}    {fr(inv.vat)} €")
    else:
        # two rates: base of the lower one is recovered from the VAT amounts
        lo, hi = inv.rates
        vat_hi = round((inv.vat - inv.net * lo / 100) / ((hi - lo) / 100) * hi / 100, 2)
        vat_lo = round(inv.vat - vat_hi, 2)
        lines.append(f"TVA {_rate(lo)} %    {fr(vat_lo)} €")
        lines.append(f"TVA {_rate(hi)} %    {fr(vat_hi)} €")
    lines.append(f"{ttc}    {fr(inv.gross)} €")
    if r.random() < 0.15:  # some invoices print no excl.-VAT total
        lines = [ln for ln in lines if not ln.startswith(ht)]
    return "\n".join(lines)


def _rate(x: float) -> str:
    return (f"{x:.1f}".replace(".", ",")) if x != int(x) else str(int(x))


def facturx_xml(inv: Invoice, supplier: str) -> str:
    d = EPOCH + timedelta(days=inv.day)
    taxes = "".join(f"<ram:ApplicableTradeTax><ram:RateApplicablePercent>{rt}</ram:RateApplicablePercent></ram:ApplicableTradeTax>" for rt in inv.rates)
    return (f'<rsm:CrossIndustryInvoice xmlns:rsm="{NS["rsm"]}" xmlns:ram="{NS["ram"]}" xmlns:udt="{NS["udt"]}">'
            f"<rsm:ExchangedDocument><ram:ID>{inv.number}</ram:ID><ram:IssueDateTime><udt:DateTimeString format=\"102\">{d:%Y%m%d}</udt:DateTimeString>"
            f"</ram:IssueDateTime></rsm:ExchangedDocument><rsm:SupplyChainTradeTransaction><ram:IncludedSupplyChainTradeLineItem><ram:SpecifiedTradeProduct>"
            f"<ram:Name>{escape(inv.description)}</ram:Name></ram:SpecifiedTradeProduct></ram:IncludedSupplyChainTradeLineItem><ram:ApplicableHeaderTradeAgreement>"
            f"<ram:SellerTradeParty><ram:Name>{escape(supplier)}</ram:Name></ram:SellerTradeParty></ram:ApplicableHeaderTradeAgreement>"
            f"<ram:ApplicableHeaderTradeSettlement>{taxes}<ram:SpecifiedTradeSettlementHeaderMonetarySummation>"
            f"<ram:TaxBasisTotalAmount>{inv.net:.2f}</ram:TaxBasisTotalAmount><ram:TaxTotalAmount>{inv.vat:.2f}</ram:TaxTotalAmount>"
            f"<ram:GrandTotalAmount>{inv.gross:.2f}</ram:GrandTotalAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation>"
            f"</ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>")
