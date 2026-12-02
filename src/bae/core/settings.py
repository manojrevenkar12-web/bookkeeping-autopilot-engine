"""Loads the engine's settings and the chart of accounts."""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(os.environ.get("BAE_ROOT", Path(__file__).resolve().parents[3]))


def load_yaml(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((ROOT / "config" / name).read_text())
    return data


@lru_cache(maxsize=1)
def engine() -> dict[str, Any]:
    return load_yaml("engine.yaml")


@lru_cache(maxsize=1)
def chart() -> dict[str, Any]:
    return load_yaml("chart.yaml")


def config_hash() -> str:
    h = hashlib.sha256()
    for f in ("engine.yaml", "chart.yaml", "world.yaml", "model.yaml"):
        h.update((ROOT / "config" / f).read_bytes())
    return h.hexdigest()[:16]
