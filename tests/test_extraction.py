import asyncio

import pytest

from bae.core.extraction import check, extract, parse_facturx, parse_text
from bae.core.schemas import Document, Extraction, Format
from bae.core.settings import chart, engine
from bae.core.text import bank_key, parse_amount, supplier_key
from bae.world.books import Invoice, facturx_xml, invoice_text

CFG, RATES = engine()["extraction"], chart()["legal_vat_rates"]


@pytest.mark.parametrize(("raw", "value"), [("1 234,56", 1234.56), ("Total TTC : 1.234,56 €", 1234.56), ("l2O,5O", 120.5), ("98,00 EUR", 98.0), ("1\u202f000,00", 1000.0)])
def test_french_amounts_and_ocr_digits(raw: str, value: float) -> None:
    assert parse_amount(raw) == value


def test_supplier_and_bank_keys() -> None:
    assert supplier_key("Bureau Express SAS") == supplier_key("BUREAU EXPRESS") == "bureau express"
    assert bank_key("PRLV SEPA OVH SAS 0123456") == "ovh"


def _inv(rates: list[float], net: float = 100.0, vat: float = 20.0) -> Invoice:
    return Invoice("i1", "d1", "f1", "s1", "office_supplies", "F031234", 72, net, vat, round(net + vat, 2), rates, "Fournitures & papier", "6064", 3)


def test_facturx_is_parsed_exactly_even_with_ampersands() -> None:
    ex = parse_facturx(facturx_xml(_inv([20.0]), "Bureau & Fils SAS"))
    assert (ex.supplier, ex.number, ex.day, ex.net, ex.vat, ex.gross, ex.rates) == ("Bureau & Fils SAS", "F031234", 72, 100.0, 20.0, 120.0, [20.0])


def test_text_invoices_read_and_check(rng_text: str = "") -> None:
    import numpy as np

    for seed in range(20):
        txt = invoice_text(_inv([20.0], 1234.5, 246.9), "Bureau Express SAS", np.random.default_rng(seed))
        ex = parse_text(txt)
        assert ex.net == 1234.5 and ex.gross == 1481.4 and ex.rates == [20.0] and check(ex, CFG, RATES), txt


def test_two_vat_rates() -> None:
    import numpy as np

    inv = _inv([10.0, 20.0], 100.0, 13.0)
    ex = parse_text(invoice_text(inv, "Brasserie Sud", np.random.default_rng(3)))
    assert ex.rates == [10.0, 20.0] and abs((ex.vat or 0) - 13.0) < 0.02 and check(ex, CFG, RATES)


def test_checks_reject_inconsistent_or_illegal_readings() -> None:
    good = Extraction(supplier="x", day=1, net=100.0, vat=20.0, gross=120.0, rates=[20.0])
    assert check(good, CFG, RATES)
    assert not check(good.model_copy(update={"gross": 121.0}), CFG, RATES)
    assert not check(good.model_copy(update={"rates": [19.6]}), CFG, RATES)
    assert not check(good.model_copy(update={"vat": 10.0, "gross": 110.0}), CFG, RATES)
    assert not check(good.model_copy(update={"net": None}), CFG, RATES)


class _Model:
    def __init__(self) -> None:
        self.calls = 0

    async def extract(self, doc: Document) -> Extraction:
        self.calls += 1
        return Extraction(supplier="Scan SA", day=3, net=50.0, vat=10.0, gross=60.0, rates=[20.0], method="model", confidence=0.9)


def test_only_failed_readings_reach_the_model() -> None:
    m, lat = _Model(), engine()["latency_ms"]
    clean = Document(id="a", dossier="d", firm="f", format=Format.FACTURX, content=facturx_xml(_inv([20.0]), "A"), received=0)
    ex = asyncio.run(extract(clean, m, CFG, RATES, lat))
    assert ex.method == "facturx" and ex.checks_passed and m.calls == 0
    garbage = Document(id="b", dossier="d", firm="f", format=Format.SCAN, content="Scan SA\n???", received=0)
    ex = asyncio.run(extract(garbage, m, CFG, RATES, lat))
    assert ex.method == "model" and ex.checks_passed and m.calls == 1
