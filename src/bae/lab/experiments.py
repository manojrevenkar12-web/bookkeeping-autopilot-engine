"""Every experiment behind the README. `run(name, seeds)` writes reports/<name>.json and the tables for SQL."""

from __future__ import annotations

import copy
import json
import time
from typing import Any

import numpy as np
import pandas as pd

from bae.core import settings
from bae.lab.revision import evaluate
from bae.lab.run import DESIGNS, MAIN, World, make_world, run_design, summarise

REPORTS = settings.ROOT / "reports"
CURVE = ["assignment_rules", "llm_agent", "engine", "raw_threshold", "no_memory"]


def _f(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _f(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_f(v) for v in x]
    if isinstance(x, np.integer | np.bool_):
        return x.item()
    if isinstance(x, float | np.floating):
        return None if np.isnan(x) else round(float(x), 5)
    return x


def run_all(worlds: dict[int, World], designs: list[str]) -> dict[str, pd.DataFrame]:
    out: dict[str, list[pd.DataFrame]] = {"postings": [], "matches": []}
    for w in worlds.values():
        for d in designs:
            for k, v in run_design(d, w).items():
                out[k].append(v)
    return {k: pd.concat(v, ignore_index=True) for k, v in out.items()}


def curve(res: dict[str, pd.DataFrame]) -> dict[str, Any]:
    p = res["postings"]
    out: dict[str, Any] = {}
    for d in CURVE:
        g = p[p.design == d].groupby("month")
        out[d] = {"coverage": g.auto.mean().tolist(), "auto_precision": g.apply(lambda x: x[x.auto].suggestion_right.mean() if x.auto.any() else np.nan).tolist(),
                  "errors_per_1000": (1000 * (1 - g.final_right.mean())).tolist(), "minutes_per_100": (100 * g.minutes.mean()).tolist()}
    return out


def guarantee_cells(p: pd.DataFrame, target: float, min_n: int = 50) -> dict[str, Any]:
    q = p[p.auto & (p.month > 3)].assign(quarter=lambda x: (x.month - 1) // 3)
    cells = q.groupby(["seed", "firm", "quarter"]).suggestion_right.agg(["mean", "size"])
    cells = cells[cells["size"] >= min_n]
    return {"cells": len(cells), "below_target": int((cells["mean"] < target).sum()), "worst": float(cells["mean"].min()) if len(cells) else None,
            "share_below": float((cells["mean"] < target).mean()) if len(cells) else None}


def guarantee(res: dict[str, pd.DataFrame], stress: dict[str, pd.DataFrame]) -> dict[str, Any]:
    t = settings.engine()["gate"]["target_precision"]
    out: dict[str, Any] = {"target": t}
    for label, r in (("normal", res), ("unusual_conventions", stress)):
        p = r["postings"]
        out[label] = {}
        for d in ("engine", "raw_threshold"):
            g = p[p.design == d]
            out[label][d] = {"coverage_last_quarter": float(g[g.month > g.month.max() - 3].auto.mean()), "auto_precision": float(g[g.auto].suggestion_right.mean()),
                             **guarantee_cells(g, t)}
    return out


def extraction(res: dict[str, pd.DataFrame]) -> dict[str, Any]:
    p = res["postings"]
    out: dict[str, Any] = {}
    for d in ("engine", "no_checks", "no_facturx_parser", "llm_agent"):
        g = p[p.design == d]
        out[d] = {f: {"read_right": float(x.read_right.mean()), "model_share": float((x.method == "model").mean()), "checks_passed": float(x.checks.mean()),
                      "auto_read_errors_per_1000": float(1000 * (x.auto & ~x.read_right).mean()), "n": len(x)} for f, x in g.groupby("format")}
        out[d]["tokens_per_invoice"] = float(g.tokens.mean())
    return out


def matching(res: dict[str, pd.DataFrame]) -> dict[str, Any]:
    m = res["matches"]
    out: dict[str, Any] = {}
    for d in ("assignment_rules", "llm_agent", "engine"):
        g = m[m.design == d]
        kinds = {"single": g[~g.group & ~g.instalment], "grouped": g[g.group], "instalment": g[g.instalment]}
        out[d] = {k: {"coverage": float(x.auto.mean()) if len(x) else None, "precision": float(x[x.auto].right.mean()) if x.auto.any() else None, "n": len(x)}
                  for k, x in kinds.items()}
    return out


def rollout(res: dict[str, pd.DataFrame], seed: int = 7, boots: int = 400) -> dict[str, Any]:
    """Dossier-randomised rollout of the engine against assignment rules, months 4-12: the estimate a team would get,
    against the truth this simulation knows (every dossier's outcome under both)."""
    p = res["postings"]
    p = p[(p.month >= 4) & p.design.isin(["engine", "assignment_rules"])]
    fix = settings.engine()["costs"]["minutes"]["fix_error_at_year_end"]
    per = p.groupby(["design", "seed", "dossier"]).agg(minutes=("minutes", "sum"), n=("doc", "size"), wrong=("final_right", lambda x: (~x).sum()))
    per["min100"] = 100 * (per.minutes + fix * per.wrong) / per.n          # review time plus fixing what the year-end review finds
    per["err1000"] = 1000 * per.wrong / per.n
    e, r = per.loc["engine"], per.loc["assignment_rules"]
    truth = {"minutes_per_100": float(e.min100.mean() - r.min100.mean()), "errors_per_1000": float(e.err1000.mean() - r.err1000.mean())}
    rng = np.random.default_rng(seed)
    idx = e.index
    arm = rng.random(len(idx)) < 0.5
    est: dict[str, Any] = {}
    for col, name in (("min100", "minutes_per_100"), ("err1000", "errors_per_1000")):
        a, b = e[col].to_numpy()[arm], r[col].to_numpy()[~arm]
        diffs = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(boots)]
        est[name] = {"estimate": float(a.mean() - b.mean()), "lo": float(np.percentile(diffs, 2.5)), "hi": float(np.percentile(diffs, 97.5)), "truth": truth[name]}
    return {"dossiers": len(idx), "treated": int(arm.sum()), **est}


def einvoicing(seed: int, shares: tuple[float, ...] = (0.3, 0.55, 0.9)) -> dict[str, Any]:
    out = {}
    base = settings.load_yaml("world.yaml")
    for s in shares:
        wcfg = copy.deepcopy(base)
        wcfg["formats_by_month"]["facturx_end"] = s
        w = make_world(seed, wcfg=wcfg)
        t = summarise(run_design("engine", w))
        out[str(s)] = {"coverage_last_quarter": float(t.loc["engine", "coverage_last_quarter"]), "minutes_per_100": float(t.loc["engine", "minutes_per_100"]),
                       "model_share": float(t.loc["engine", "model_share"]), "eur_per_invoice": float(t.loc["engine", "eur_per_invoice"])}
    return out


def stress_world(seed: int) -> World:
    wcfg = copy.deepcopy(settings.load_yaml("world.yaml"))
    wcfg["conventions"]["firm_follows_majority"] = 0.15
    wcfg["conventions"]["dossier_override"] = 0.35
    return make_world(seed, wcfg=wcfg)


def run(name: str, seeds: list[int], quick: bool = False) -> dict[str, Any]:
    t0 = time.time()
    worlds = {s: make_world(s) for s in seeds}
    designs = MAIN if quick else list(DESIGNS)
    res = run_all(worlds, designs)
    table = summarise(res)
    per_seed = {int(s): summarise({k: v[v.seed == s] for k, v in res.items()}).loc[["assignment_rules", "llm_agent", "engine"]].reset_index().to_dict(orient="records")
                for s in seeds}
    report: dict[str, Any] = {"name": name, "seeds": seeds, "config_hash": settings.config_hash(), "generated": time.strftime("%Y-%m-%d"),
                              "dossiers": len(next(iter(worlds.values())).books.dossiers), "firms": next(iter(worlds.values())).wcfg["firms"],
                              "invoices_per_design": int(len(res["postings"]) / len(designs)),
                              "history_accuracy": float(np.mean([w.trained.history_accuracy for w in worlds.values()])),
                              "table": table.reset_index().to_dict(orient="records"), "per_seed": per_seed}
    print("main", round(time.time() - t0), flush=True)
    if not quick:
        report["curve"] = curve(res)
        e1 = res["postings"][(res["postings"].design == "engine") & (res["postings"].seed == seeds[0])]
        cov = e1.groupby(["dossier", "month"]).auto.mean().unstack(fill_value=0.0)
        order = cov.iloc[:, -3:].mean(axis=1).sort_values(ascending=False).index
        report["dossier_months"] = {"seed": seeds[0], "dossiers": list(order), "coverage": cov.loc[order].round(3).values.tolist()}
        sw = stress_world(seeds[0])
        stress = run_all({seeds[0]: sw}, ["engine", "raw_threshold"])
        report["guarantee"] = guarantee(res, stress)
        report["extraction"] = extraction(res)
        report["matching"] = matching(res)
        rev = [evaluate(w) for w in worlds.values()]
        report["revision"] = {"budget_share": 0.02, "entries": sum(r["entries"] for r in rev), "planted": sum(r["planted"] for r in rev),
                              "recall": float(np.mean([r["recall"] for r in rev])), "precision": float(np.mean([r["precision"] for r in rev])),
                              "random_recall": float(np.mean([r["random_recall"] for r in rev])), "llm_recall": float(np.mean([r["llm_recall"] for r in rev])),
                              "llm_false_flags": int(sum(r["llm_false_flags"] for r in rev)),
                              "by_kind": {k: {"planted": sum(r["by_kind"].get(k, {}).get("planted", 0) for r in rev), "found": sum(r["by_kind"].get(k, {}).get("found", 0) for r in rev)}
                                          for k in ("duplicate", "vat_rate", "capitalise", "amount_outlier")}}
        report["rollout"] = rollout(res)
        print("side", round(time.time() - t0), flush=True)
        report["einvoicing"] = einvoicing(seeds[0])
    report["runtime_s"] = round(time.time() - t0, 1)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{name}.json").write_text(json.dumps(_f(report), indent=1) + "\n")
    cols = ["design", "seed", "month", "doc", "firm", "dossier", "format", "kind", "method", "checks", "score", "source", "auto", "qa", "account",
            "true_account", "suggestion_right", "final_right", "read_right", "minutes", "tokens", "latency_ms"]
    res["postings"][res["postings"].design.isin(["assignment_rules", "llm_agent", "engine"])][cols].to_csv(REPORTS / f"{name}_postings.csv.gz", index=False)
    res["matches"][res["matches"].design.isin(["assignment_rules", "llm_agent", "engine"])].to_csv(REPORTS / f"{name}_matches.csv.gz", index=False)
    print(table.round(3).T.to_string())
    print(f"{name}: {report['runtime_s']} s")
    return report
