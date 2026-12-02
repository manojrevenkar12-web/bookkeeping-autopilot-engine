"""Dashboard data: reports/heldout.json (falling back to dev.json) reshaped for ui/public/snapshot.json."""

from __future__ import annotations

import json
from typing import Any

from bae.core.settings import ROOT

LABELS = {"manual": "Accountants post everything", "assignment_rules": "Assignment rules", "llm_agent": "Document model + LLM", "engine": "This engine",
          "no_memory": "without memory", "raw_threshold": "raw 0.9 threshold", "no_facturx_parser": "Factur-X to the model", "no_checks": "without checks"}


def build_snapshot() -> dict[str, Any]:
    src = ROOT / "reports" / "heldout.json"
    if not src.exists():
        src = ROOT / "reports" / "dev.json"
    r = json.loads(src.read_text())
    keep = ("seeds", "generated", "firms", "dossiers", "invoices_per_design", "table", "curve", "dossier_months", "guarantee", "extraction",
            "matching", "revision", "rollout", "einvoicing")
    return {"source": src.stem, "labels": LABELS, **{k: r[k] for k in keep}}


def write_snapshot() -> None:
    out = ROOT / "ui" / "public" / "snapshot.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build_snapshot(), indent=1) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
