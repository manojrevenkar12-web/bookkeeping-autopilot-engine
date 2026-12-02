"""Normalisation for supplier names, bank labels and French-formatted amounts, including the usual OCR slips."""

from __future__ import annotations

import re
import unicodedata

_LEGAL = re.compile(r"\b(sas|sasu|sarl|sa|eurl|sci|sasu|ltd|gmbh|inc|france|fr|eu)\b")
_BANK_NOISE = re.compile(r"\b(prlv|sepa|cb|vir|carte|fact|facture|ref|du|\d{2}/\d{2}(/\d{2,4})?|x{2,}\d+|\d{4,})\b")
_OCR_DIGIT = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "B": "8", "Z": "2"})
_AMOUNT = re.compile(r"[-+]?\d{1,3}(?:[ .\u202f]\d{3})*(?:[.,]\d{2})|[-+]?\d+(?:[.,]\d{2})")


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def supplier_key(name: str) -> str:
    """A stable key for a supplier however it is written: legal forms, accents and punctuation removed."""
    return re.sub(r"\s+", " ", _LEGAL.sub(" ", fold(name))).strip()


def bank_key(label: str) -> str:
    return re.sub(r"\s+", " ", _LEGAL.sub(" ", re.sub(r"\d+", " ", _BANK_NOISE.sub(" ", fold(label))))).strip()


def parse_amount(token: str) -> float | None:
    """'1 234,56' -> 1234.56; repairs O/0, l/1, S/5 inside a number."""
    t = token.strip().translate(_OCR_DIGIT).replace("\u202f", " ").replace("€", "").replace("EUR", "").strip()
    m = _AMOUNT.search(t)
    if not m:
        return None
    s = m.group(0).replace(" ", "")
    if re.search(r"[.,]\d{2}$", s):
        whole, frac = s[:-3], s[-2:]
        whole = whole.replace(".", "").replace(",", "")
        return float(f"{whole}.{frac}")
    return float(s.replace(".", "").replace(",", ""))


def trigrams(s: str) -> set[str]:
    s = f"  {s} "
    return {s[i:i + 3] for i in range(len(s) - 2)}


def similarity(a: str, b: str) -> float:
    ta, tb = trigrams(a), trigrams(b)
    return len(ta & tb) / max(len(ta | tb), 1)
