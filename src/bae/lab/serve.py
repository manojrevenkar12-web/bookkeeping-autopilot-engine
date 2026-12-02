"""Wires the API to the engine trained for dev seed 1. Documents typed into the demo have no simulated truth, so
the document-model fallback is off: rules and Factur-X parsing only."""

from __future__ import annotations

import copy

from fastapi import FastAPI

from bae.core import settings
from bae.core.api import create_app
from bae.core.autopilot import Engine, Flags
from bae.lab.train import train

EXAMPLE = """Bureau Express SAS
12 rue de la République
69003 Lyon
FACTURE N° F0312345
Date : 14/03/2026
Désignation : Ramettes papier, stylos

Total HT    120,00 €
TVA 20 %    24,00 €
Total TTC    144,00 €"""


def app_for_demo(seed: int = 1) -> FastAPI:
    cfg = copy.deepcopy(settings.engine())
    cfg["extraction"]["model_fallback"] = False
    world = settings.load_yaml("world.yaml")
    world["history_invoices"] = 12000
    tr = train(seed, world, cfg, settings.chart())
    engine = Engine(tr.accounts, tr.matcher, None, cfg, settings.chart(), Flags())
    return create_app(engine, [{"format": "pdf", "content": EXAMPLE, "dossier": "demo-d1", "firm": "demo"}])
