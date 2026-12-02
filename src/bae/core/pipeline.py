"""Batch jobs the monthly Airflow DAG runs. Each reads and writes files (Parquet or CSV in S3 in production, local
paths here), so each step can be re-run on its own.

- `memory_snapshot`: rebuild the firm and dossier memory from every reviewed posting (pandas twin of spark/memory_snapshot.py)
- `recertify`: certify each firm's and dossier's Autopilot threshold on the unbiased label pool
- `coverage_report`: what the Autopilot control centre shows, per dossier"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from bae.core.gate import Gate
from bae.core.text import supplier_key


def _read(path: str) -> pd.DataFrame:
    return pd.read_parquet(path) if path.endswith(".parquet") else pd.read_csv(path)


def memory_cells(reviews: pd.DataFrame) -> pd.DataFrame:
    """reviews: firm, dossier, supplier, model_top, account (one row per reviewed posting)."""
    r = reviews.astype({c: str for c in ("firm", "dossier", "supplier", "model_top", "account")})
    r = r.assign(supplier_key=r.supplier.map(supplier_key))
    parts = [r.assign(cell="fh|" + r.firm + "|" + r.model_top), r.assign(cell="dh|" + r.dossier + "|" + r.model_top),
             r.assign(cell="fs|" + r.firm + "|" + r.supplier_key + "|" + r.model_top), r.assign(cell="ds|" + r.dossier + "|" + r.supplier_key + "|" + r.model_top)]
    out = pd.concat(parts).groupby(["cell", "account"]).size().rename("n").reset_index()
    return out.sort_values(["cell", "account"]).reset_index(drop=True)


def memory_snapshot(reviews_path: str, out_path: str) -> int:
    cells = memory_cells(_read(reviews_path))
    cells.to_csv(out_path, index=False)
    return len(cells)


def recertify(labels_path: str, out_path: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """labels: firm, dossier, score, correct (the unbiased pool only)."""
    df = _read(labels_path)
    gate = Gate.fit(list(df[["firm", "dossier", "score", "correct"]].itertuples(index=False, name=None)), cfg)
    out = {"firm": gate.firm, "dossier": gate.dossier, "labels": gate.labels}
    Path(out_path).write_text(json.dumps(out, indent=1))
    return out


def coverage_report(postings_path: str, out_path: str) -> pd.DataFrame:
    p = _read(postings_path)
    rep = p.groupby(["firm", "dossier"]).agg(invoices=("doc", "size"), coverage=("auto", "mean"), corrected=("suggestion_right", lambda x: 1 - x.mean())).reset_index()
    rep.to_csv(out_path, index=False)
    return rep
