import numpy as np

from bae.core.matching import Matcher, OpenInvoice, candidates, features
from bae.core.review import Entry, review
from bae.core.schemas import BankLine
from bae.core.settings import chart, engine

MCFG = engine()["matching"]


def test_candidates_single_group_and_instalment() -> None:
    open_ = [OpenInvoice("a", "Grossiste Sud SAS", "F1", 10, 100.0), OpenInvoice("b", "Grossiste Sud SAS", "F2", 12, 250.0),
             OpenInvoice("c", "Telecom Plus", None, 5, 39.99)]
    lines = [BankLine(id="l1", dossier="d", day=20, amount=350.0, label="VIR SEPA GROSSISTE SUD SAS FACT F1 F2"),
             BankLine(id="l2", dossier="d", day=8, amount=39.99, label="PRLV SEPA TELECOM PLUS 1234567"),
             BankLine(id="l3", dossier="d", day=30, amount=50.0, label="VIR SEPA GROSSISTE SUD SAS ACOMPTE F1")]
    kinds = {(c.line.id, c.kind, tuple(i.id for i in c.invoices)) for c in candidates(lines, open_, MCFG)}
    assert ("l1", "group", ("a", "b")) in kinds and ("l2", "single", ("c",)) in kinds and ("l3", "instalment", ("a",)) in kinds


def test_matcher_assigns_each_line_once() -> None:
    open_ = [OpenInvoice("a", "Cloud Sud", None, 1, 20.0), OpenInvoice("b", "Cloud Nord", None, 2, 20.0)]
    lines = [BankLine(id="l1", dossier="d", day=3, amount=20.0, label="CB CLOUD NORD 03/01")]
    x = np.array([features(c, open_) for c in candidates(lines, open_, MCFG)])
    m = Matcher(MCFG).fit(np.vstack([x, x]), np.array([0, 1, 0, 1]))
    out = m.match(lines, open_)
    assert len(out) == 1 and out[0].invoices == ["b"]


def _e(i: str, **kw: object) -> Entry:
    base: dict[str, object] = {"id": i, "dossier": "d", "supplier": "Bureau Sud", "number": f"N{i}", "day": int(i) * 30, "net": 100.0, "vat": 20.0, "rates": [20.0], "account": "6064"}
    base.update(kw)
    return Entry(**base)  # type: ignore[arg-type]


def test_year_end_checks_find_each_kind_of_mistake() -> None:
    entries = [_e(str(i), net=100.0 + i) for i in range(1, 8)]
    entries += [_e("20", number="N1", net=101.0, day=40),                  # duplicate number
                _e("21", rates=[10.0], net=103.5),                         # VAT rate this supplier never charges
                _e("22", net=1800.0, account="6063", supplier="Info Sud"),  # equipment above the asset threshold
                _e("23", net=1060.0),                                      # amount far from the usual
                _e("24", account="471", supplier="Inconnu")]
    kinds = {f.kind for f in review(entries, chart())}
    assert {"duplicate", "vat_rate", "capitalise", "amount_outlier", "suspense"} <= kinds
    assert not review([_e(str(i), net=100.0 + i) for i in range(1, 8)], chart())
