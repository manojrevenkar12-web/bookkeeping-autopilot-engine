from __future__ import annotations

import copy

import pytest

from bae.core.settings import load_yaml
from bae.lab.run import World, make_world


@pytest.fixture(scope="session")
def small_world() -> World:
    cfg = copy.deepcopy(load_yaml("world.yaml"))
    cfg.update({"firms": 2, "dossiers_per_firm": 6, "months": 5, "history_invoices": 6000})
    return make_world(5, wcfg=cfg)
