"""Autopilot's switch, per task and per client company (dossier).

An entry is posted with no accountant only if its score clears a threshold certified on reviewed entries from an
unbiased pool: entries reviewed whatever their score (shadow months, months when automation was off for the dossier,
and a random QA sample afterwards). Thresholds are tested from the strictest down (fixed-sequence testing, as in Learn
then Test): each test asks whether the Clopper-Pearson lower bound on precision above the threshold clears the
target at level delta, and testing stops at the first failure. No Bonferroni split is needed, and with probability at
least 1 - delta the chosen threshold's precision is at or above the target. A dossier with too few labels for its own
threshold uses its firm's (its scores are already personalised by its memory); a firm with too few automates nothing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.stats import beta

from bae.core.schemas import Decision


def lower_bound(k: int, n: int, alpha: float) -> float:
    return 0.0 if k == 0 else float(beta.ppf(alpha, k, n - k + 1))


def certify(scores: np.ndarray, correct: np.ndarray, cfg: dict[str, Any]) -> float | None:
    """Lowest threshold reached by fixed-sequence testing from the strictest, or None if even the strictest fails."""
    chosen = None
    for t in sorted(cfg["grid"], reverse=True):
        m = scores >= t
        n = int(m.sum())
        # too few entries above t to pass even with no error: skip it. This looks at scores only, never at labels,
        # so the sequence stays fixed in advance of the outcomes and the guarantee holds.
        if n == 0 or cfg["delta"] ** (1 / n) < cfg["target_precision"]:
            continue
        if lower_bound(int(correct[m].sum()), n, cfg["delta"]) < cfg["target_precision"]:
            break
        chosen = float(t)
    return chosen


@dataclass
class Gate:
    cfg: dict[str, Any]
    dossier: dict[str, float | None]
    firm: dict[str, float | None]
    labels: dict[str, int]

    @classmethod
    def fit(cls, rows: Sequence[tuple[str, str, float, bool]], cfg: dict[str, Any]) -> Gate:
        """rows: (firm, dossier, score, correct) from the unbiased label pool."""
        by_d: dict[str, list[tuple[float, bool]]] = {}
        by_f: dict[str, list[tuple[float, bool]]] = {}
        for f, d, s, c in rows:
            by_d.setdefault(d, []).append((s, c))
            by_f.setdefault(f, []).append((s, c))
        dossier, firm, labels = {}, {}, {}
        for f, xs in by_f.items():
            a = np.array(xs)
            firm[f] = certify(a[:, 0], a[:, 1].astype(bool), cfg) if len(xs) >= cfg["min_labels_firm"] else None
            labels[f] = len(xs)
        for d, xs in by_d.items():
            a = np.array(xs)
            dossier[d] = certify(a[:, 0], a[:, 1].astype(bool), cfg) if len(xs) >= cfg["min_labels_dossier"] else None
            labels[d] = len(xs)
        return cls(cfg, dossier, firm, labels)

    def decide(self, firm: str, dossier: str, score: float) -> Decision:
        if self.labels.get(dossier, 0) >= self.cfg["min_labels_dossier"]:
            t, scope = self.dossier.get(dossier), "dossier"
        else:
            t, scope = self.firm.get(firm), "firm"
        if t is None:
            return Decision(automate=False, threshold=None, scope="none", labels=self.labels.get(dossier, 0))
        return Decision(automate=score >= t, threshold=t, scope=scope, labels=self.labels.get(dossier, 0))
