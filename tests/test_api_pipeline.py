import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bae.core import pipeline
from bae.core.accounts import AccountModel, Item, save
from bae.core.api import create_app
from bae.core.autopilot import Engine, Flags
from bae.core.matching import Matcher
from bae.core.settings import ROOT, chart, engine
from bae.lab.serve import EXAMPLE


def _engine() -> Engine:
    accs = sorted(chart()["accounts"])
    items = [Item("Bureau Express", "Ramettes papier, stylos", 120, "services", [20.0]), Item("Cloud Pro", "Licence SaaS", 30, "services", [20.0])] * 50
    m = AccountModel(accs, 0).fit(items, ["6064", "651"] * 50, epochs=4)
    x = np.array([[1, 0, 0.1, 0, 0.9, 1, 0.2, 0, 0, 0], [0, 0.4, 2, 1, 0.1, 0, 1, 0, 0, 1]] * 10)
    return Engine(m, Matcher(engine()["matching"]).fit(x, np.array([1, 0] * 10)), None, engine(), chart(), Flags())


def test_api_reads_suggests_learns_and_reviews() -> None:
    c = TestClient(create_app(_engine()))
    assert c.get("/health").json()["status"] == "ok" and c.get("/ping").status_code == 200
    doc = {"dossier": "d1", "firm": "f1", "format": "pdf", "content": EXAMPLE}
    ex = c.post("/v1/documents/read", json=doc).json()
    assert ex["net"] == 120.0 and ex["checks_passed"] and ex["method"] == "rules"
    s = c.post("/v1/postings/suggest", json=doc).json()
    assert s["suggestion"]["account"] == "6064" and s["decision"]["automate"] is False      # no certified threshold yet
    r = c.post("/v1/reviews", json={"posting_id": s["posting_id"], "account": "6063"}).json()
    assert r == {"learned": True, "corrected": True}
    assert c.post("/v1/reviews", json={"posting_id": "nope", "account": "6063"}).status_code == 404
    assert c.post("/v1/reviews", json={"posting_id": s["posting_id"], "account": "9999"}).status_code == 422
    again = c.post("/invocations", json=doc).json()
    assert again["suggestion"]["source"] != "model"
    found = c.post("/v1/review/year-end", json=[{"id": "1", "dossier": "d", "supplier": "x", "day": 1, "net": 900, "vat": 180, "rates": [20], "account": "6063"}]).json()
    assert found[0]["kind"] == "capitalise"
    assert 'bae_reviews_total{corrected="true"} 1' in c.get("/metrics").text


def test_pipeline_jobs(tmp_path: Path) -> None:
    reviews = pd.DataFrame({"firm": ["f1"] * 3, "dossier": ["d1", "d1", "d2"], "supplier": ["Cloud Pro SAS", "CLOUD PRO", "Cloud Pro"],
                            "model_top": ["651"] * 3, "account": ["6135", "6135", "651"]})
    reviews.to_csv(tmp_path / "r.csv", index=False)
    assert pipeline.memory_snapshot(str(tmp_path / "r.csv"), str(tmp_path / "m.csv")) > 0
    cells = pd.read_csv(tmp_path / "m.csv", dtype=str)
    assert int(cells[(cells.cell == "ds|d1|cloud pro|651") & (cells.account == "6135")].n.iloc[0]) == 2
    labels = pd.DataFrame({"firm": ["f1"] * 900, "dossier": ["d1"] * 900, "score": [0.99] * 900, "correct": [True] * 900})
    labels.to_csv(tmp_path / "l.csv", index=False)
    out = pipeline.recertify(str(tmp_path / "l.csv"), str(tmp_path / "g.json"), engine()["gate"])
    assert out["firm"]["f1"] is not None and json.loads((tmp_path / "g.json").read_text())["labels"]["d1"] == 900


def test_spark_job_matches_pandas(tmp_path: Path) -> None:
    pyspark = pytest.importorskip("pyspark")
    import sys

    sys.path.insert(0, str(ROOT / "spark"))
    from memory_snapshot import memory_cells  # type: ignore[import-not-found]

    reviews = pd.DataFrame({"firm": ["f1", "f1", "f2"], "dossier": ["d1", "d1", "d3"], "supplier": ["Hôtel Sud SA", "HOTEL SUD", "Cloud & Fils"],
                            "model_top": ["6256", "6256", "651"], "account": ["6251", "6251", "651"]})
    spark = pyspark.sql.SparkSession.builder.master("local[1]").appName("t").getOrCreate()
    got = memory_cells(spark.createDataFrame(reviews)).toPandas()
    want = pipeline.memory_cells(reviews)
    assert got.astype({"n": int}).sort_values(["cell", "account"]).reset_index(drop=True).equals(want.astype({"n": int}))
    spark.stop()


def test_dag_wires_existing_callables() -> None:
    tree = ast.parse((ROOT / "dags" / "autopilot_monthly.py").read_text())
    ids = [kw.value.value for n in ast.walk(tree) if isinstance(n, ast.Call) for kw in n.keywords if kw.arg == "task_id" and isinstance(kw.value, ast.Constant)]
    assert ids == ["memory_snapshot", "retrain_account_model", "recertify_gates", "publish_coverage"]
    calls = [kw.value.attr for n in ast.walk(tree) if isinstance(n, ast.Call) for kw in n.keywords if kw.arg == "python_callable" and isinstance(kw.value, ast.Attribute)]
    assert all(hasattr(pipeline, c) for c in calls) and (ROOT / "sql" / "coverage_by_dossier.sql").exists()


def test_sagemaker_handler_round_trip(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(ROOT / "serving"))
    import inference  # type: ignore[import-not-found]

    e = _engine()
    save(e.accounts, str(tmp_path / "account_model.pt"))
    pd.DataFrame({"cell": ["ds|d1|bureau express|6064"], "account": ["6063"], "n": [5]}).to_csv(tmp_path / "memory.csv", index=False)
    (tmp_path / "gates.json").write_text(json.dumps({"firm": {"f1": 0.9}, "dossier": {}, "labels": {"f1": 900}}))
    ctx = inference.model_fn(str(tmp_path))
    body = json.dumps({"invoices": [{"id": "x", "firm": "f1", "dossier": "d1", "supplier": "Bureau Express", "description": "Ramettes papier, stylos", "net": 120}]})
    out = json.loads(inference.output_fn(inference.predict_fn(inference.input_fn(body), ctx)))
    assert out["suggestions"][0]["account"] == "6063" and out["suggestions"][0]["scope"] == "firm"
