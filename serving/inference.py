"""SageMaker inference handler (PyTorch serving container): model_fn / input_fn / predict_fn / output_fn.

model_dir holds account_model.pt, memory.csv (from the memory snapshot) and gates.json (from recertify). A request
carries already-read invoices; the response says which account, how sure, and whether Autopilot may post it alone."""

from __future__ import annotations

import csv
import json
import os
from typing import Any

from bae.core.accounts import Item, load, memory_from_rows
from bae.core.gate import Gate
from bae.core.settings import engine


def model_fn(model_dir: str) -> dict[str, Any]:
    with open(os.path.join(model_dir, "memory.csv")) as f:
        memory = memory_from_rows(list(csv.DictReader(f)), engine()["memory"]["prior_strength"])
    g = json.loads(open(os.path.join(model_dir, "gates.json")).read())
    gate = Gate(engine()["gate"], g["dossier"], g["firm"], {k: int(v) for k, v in g["labels"].items()})
    return {"model": load(os.path.join(model_dir, "account_model.pt")), "memory": memory, "gate": gate}


def input_fn(body: str | bytes, content_type: str = "application/json") -> list[dict[str, Any]]:
    if content_type != "application/json":
        raise ValueError(f"unsupported content type {content_type}")
    data = json.loads(body)
    return list(data["invoices"])


def predict_fn(invoices: list[dict[str, Any]], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    model = ctx["model"]
    items = [Item(i["supplier"], i.get("description", ""), float(i["net"]), i.get("sector", "services"), [float(r) for r in i.get("rates", [20])]) for i in invoices]
    probs = model.proba(items)
    out = []
    for inv, p in zip(invoices, probs, strict=True):
        post, source = ctx["memory"].posterior(inv["firm"], inv["dossier"], inv["supplier"], p, model.accounts)
        best = int(post.argmax())
        score = float(post[best]) * float(inv.get("reading_reliability", 0.995))
        d = ctx["gate"].decide(inv["firm"], inv["dossier"], score)
        out.append({"id": inv.get("id"), "account": model.accounts[best], "p": round(score, 4), "source": source, "automate": d.automate, "scope": d.scope})
    return out


def output_fn(prediction: list[dict[str, Any]], accept: str = "application/json") -> str:
    return json.dumps({"suggestions": prediction})
