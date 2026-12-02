"""Runs every design over the same simulated firms for twelve months, with the same documents, the same bank lines and
the same luck, and scores each posting and each bank match against the hidden truth.

An accountant reviews everything the design does not post alone (and a random QA sample of what it does); reviews
fix wrong suggestions, cost minutes, and are the only labels a design ever sees."""

from __future__ import annotations

import asyncio
import copy
import zlib
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from bae.core import settings
from bae.core.autopilot import Engine, Flags, Posting
from bae.core.matching import OpenInvoice
from bae.core.schemas import Decision, Document, Extraction, Match, Suggestion
from bae.lab.simmodel import SimModel
from bae.lab.train import Trained, train
from bae.world.books import Books, Invoice, Payment

DESIGNS: dict[str, Flags | str] = {
    "manual": "manual",                      # accountants post and reconcile everything
    "assignment_rules": "rules",             # status quo: supplier -> last account rules, exact-amount bank matching
    "llm_agent": "llm",                      # a document model and an LLM do everything, posting when they say they are sure
    "engine": Flags(),
    "no_memory": Flags(memory=False),
    "raw_threshold": Flags(certified_gate=False),
    "no_facturx_parser": Flags(facturx=False),
    "no_checks": Flags(checks=False),
}
MAIN = ["manual", "assignment_rules", "llm_agent", "engine"]


@dataclass
class World:
    seed: int
    books: Books
    trained: Trained
    sim: SimModel
    wcfg: dict[str, Any]
    ecfg: dict[str, Any]
    chart: dict[str, Any]
    months: dict[int, tuple[list[Invoice], list[Payment], list[Document]]] = field(default_factory=dict)
    reads: dict[tuple[str, bool, bool], list[Extraction]] = field(default_factory=dict)


def make_world(seed: int, wcfg: dict[str, Any] | None = None, ecfg: dict[str, Any] | None = None, mcfg: dict[str, Any] | None = None) -> World:
    wcfg = wcfg or settings.load_yaml("world.yaml")
    ecfg = ecfg or copy.deepcopy(settings.engine())
    chart = settings.chart()
    books = Books(seed, wcfg, chart)
    w = World(seed, books, train(seed, wcfg, ecfg, chart), SimModel(seed, mcfg or settings.load_yaml("model.yaml"), chart), wcfg, ecfg, chart)
    dd = {d.id: d for d in books.dossiers}
    for m in range(1, wcfg["months"] + 1):
        invs, pays = books.month(m)
        docs = [books.document(i, dd[i.dossier]) for i in invs]
        for i in invs:
            w.sim.truth[i.id] = (i, books.suppliers[i.supplier].name)
        w.months[m] = (invs, pays, docs)
    return w


def u(seed: int, *key: object) -> float:
    return float(np.random.default_rng([seed, *(zlib.crc32(str(k).encode()) for k in key)]).random())


def posting_right(inv: Invoice, ex: Extraction, account: str) -> bool:
    return (account == inv.account and ex.net is not None and abs(ex.net - inv.net) <= 0.02 and ex.vat is not None and abs(ex.vat - inv.vat) <= 0.02
            and sorted(ex.rates) == sorted(inv.rates))


def match_right(m: Match, truth: dict[str, set[str]]) -> bool:
    return set(m.invoices) == truth.get(m.bank_line, {"__none__"})


async def _llm_postings(w: World, docs: list[Document]) -> list[Posting]:
    exs = await asyncio.gather(*(w.sim.extract(d) for d in docs))
    guesses = await asyncio.gather(*(w.sim.suggest(d.id, e.supplier or "", e.description, e.net or 0.0, sorted(w.chart["accounts"])) for d, e in zip(docs, exs, strict=True)))
    out = []
    for d, e, g in zip(docs, exs, guesses, strict=True):
        p = min(e.confidence, g.confidence)
        out.append(Posting(d.id, d.firm, d.dossier, e, Suggestion(account=g.account, vat_rate=max(e.rates or [0.0]), p=p, source="llm"),
                           Decision(automate=p >= 0.8, threshold=0.8, scope="global", labels=0), g.account))
    return out


def run_design(design: str, w: World) -> dict[str, pd.DataFrame]:
    kind = DESIGNS[design]
    flags = kind if isinstance(kind, Flags) else Flags()
    e = w.ecfg
    g, mins = e["gate"], e["costs"]["minutes"]
    sector = {d.id: d.sector for d in w.books.dossiers}
    engine = Engine(w.trained.accounts, w.trained.matcher, w.sim, e, w.chart, flags)
    rules: dict[tuple[str, str], str] = {}
    pool_post: list[tuple[str, str, float, bool]] = []
    pool_match: list[tuple[str, str, float, bool]] = []
    rows, mrows = [], []
    open_by_d: dict[str, list[OpenInvoice]] = {}
    acc_err = w.sim.cfg["accountant"]["error"]
    for month in range(1, w.wcfg["months"] + 1):
        invs, pays, docs = w.months[month]
        truth_inv = {i.id: i for i in invs}
        shadow = month <= g["shadow_months"]
        # ---- postings ----
        if kind == "llm":
            posts = asyncio.run(_llm_postings(w, docs))
        else:
            key = (f"m{month}", flags.facturx, flags.checks)
            if key not in w.reads:
                w.reads[key] = asyncio.run(engine.read(docs))
            posts = engine.suggest(docs, w.reads[key], sector)
            if kind == "rules":
                for p in posts:
                    rule = rules.get((p.dossier, engine.resolve_supplier(p.dossier, p.extraction.supplier)))
                    p.suggestion.account = rule or p.suggestion.account
                    p.decision = Decision(automate=rule is not None and p.extraction.checks_passed, threshold=None, scope="rule", labels=0)
            if kind == "manual":
                for p in posts:
                    p.decision = Decision(automate=False, threshold=None, scope="none", labels=0)
        for p in posts:
            inv = truth_inv[p.doc]
            right = posting_right(inv, p.extraction, p.suggestion.account)
            auto = p.decision.automate and not shadow and kind != "manual"
            qa = auto and u(w.seed, p.doc, "qa") < g["qa_sample"]
            reviewed = not auto or qa
            slip = u(w.seed, p.doc, "slip") < acc_err
            minutes = 0.0
            if reviewed:
                minutes = mins["manual_posting"] if kind == "manual" else (mins["review_suggestion"] if right else mins["correct_posting"])
            final_right = (not slip) if reviewed else right
            if reviewed:
                label = inv.account
                if kind not in ("llm", "manual"):
                    engine.learn(p, label)
                rules[(p.dossier, engine.resolve_supplier(p.dossier, p.extraction.supplier))] = label
                # unbiased label pool: reviewed whatever its score (shadow month, automation off for the dossier, or QA sample)
                if (shadow or qa or p.decision.threshold is None) and month >= g["certify_from_month"]:
                    pool_post.append((p.firm, p.dossier, p.suggestion.p, right))
            tokens = p.extraction.tokens + (600 if kind == "llm" else 0)
            rows.append({"design": design, "seed": w.seed, "month": month, "doc": p.doc, "firm": p.firm, "dossier": p.dossier, "format": inv.format.value,
                         "kind": inv.kind, "method": p.extraction.method, "checks": p.extraction.checks_passed, "score": p.suggestion.p,
                         "source": p.suggestion.source, "auto": auto, "account": p.suggestion.account, "true_account": inv.account,
                         "read_right": posting_right(inv, p.extraction, inv.account), "qa": qa, "suggestion_right": right, "final_right": final_right,
                         "minutes": minutes, "tokens": tokens, "latency_ms": p.extraction.latency_ms + (900 if kind == "llm" else e["latency_ms"]["classifier"]),
                         "scope": p.decision.scope})
            ex = p.extraction if (auto and not qa) else Extraction(net=inv.net, vat=inv.vat, gross=inv.gross, rates=inv.rates)
            open_by_d.setdefault(p.dossier, []).append(OpenInvoice(p.doc, p.extraction.supplier or "", p.extraction.number, inv.day, ex.gross or 0.0))
        # ---- bank ----
        truth_pay = {pay.line.id: set(pay.invoices) for pay in pays}
        inst = {pay.line.id for pay in pays if "ACOMPTE" in pay.line.label}
        by_d: dict[str, list[Any]] = {}
        for pay in pays:
            by_d.setdefault(pay.line.dossier, []).append(pay.line)
        firm_of = {d.id: d.firm for d in w.books.dossiers}
        for d, lines in by_d.items():
            open_ = open_by_d.get(d, [])
            if kind in ("manual",):
                found = []
            elif kind == "rules":
                found = []
                for ln in lines:
                    hits = [i for i in open_ if abs(i.gross - ln.amount) <= 0.01]
                    if len(hits) == 1:
                        found.append((Match(bank_line=ln.id, invoices=[hits[0].id], p=1.0), Decision(automate=True, threshold=None, scope="rule", labels=0)))
            elif kind == "llm":
                found = []
                mc = w.sim.cfg["match"]
                for ln in lines:
                    t_ids = truth_pay.get(ln.id, set())
                    r = u(w.seed, ln.id, "llm-match")
                    if t_ids and r < mc["correct_group" if len(t_ids) > 1 else "correct_single"]:
                        found.append((Match(bank_line=ln.id, invoices=sorted(t_ids), p=0.9), Decision(automate=True, threshold=0.8, scope="global", labels=0)))
                    elif open_ and (t_ids or r < 0.05):
                        near = min(open_, key=lambda i: abs(i.gross - ln.amount) + 0.01 * u(w.seed, ln.id, i.id))
                        found.append((Match(bank_line=ln.id, invoices=[near.id], p=0.85), Decision(automate=True, threshold=0.8, scope="global", labels=0)))
            else:
                found = engine.reconcile(firm_of[d], d, lines, open_)
            matched_lines = set()
            for m, dec in found:
                auto = dec.automate and not shadow
                right = match_right(m, truth_pay)
                qa = auto and u(w.seed, m.bank_line, "qa") < g["qa_sample"]
                if (shadow or qa or dec.threshold is None) and month >= g["certify_from_month"] and kind not in ("manual", "rules", "llm"):
                    pool_match.append((firm_of[d], d, m.p, right))
                matched_lines.add(m.bank_line)
                mrows.append({"design": design, "seed": w.seed, "month": month, "line": m.bank_line, "dossier": d, "auto": auto, "right": right,
                              "group": len(m.invoices) > 1, "instalment": m.bank_line in inst, "minutes": 0.0 if auto and not qa else mins["review_match"] if right else mins["manual_match"]})
                if (auto and right) or not auto:
                    ids = set(truth_pay.get(m.bank_line, set())) if not auto else set(m.invoices)
                    open_by_d[d] = [i for i in open_by_d[d] if i.id not in ids]
            for ln in lines:
                if ln.id not in matched_lines and truth_pay.get(ln.id):
                    mrows.append({"design": design, "seed": w.seed, "month": month, "line": ln.id, "dossier": d, "auto": False, "right": True,
                                  "group": len(truth_pay[ln.id]) > 1, "instalment": ln.id in inst, "minutes": mins["manual_match"]})
                    open_by_d[d] = [i for i in open_by_d[d] if i.id not in truth_pay[ln.id]]
        if kind not in ("manual", "rules", "llm"):
            engine.refit_gates(pool_post, pool_match)
    return {"postings": pd.DataFrame(rows), "matches": pd.DataFrame(mrows)}


def summarise(res: dict[str, pd.DataFrame], ecfg: dict[str, Any] | None = None) -> pd.DataFrame:
    e = ecfg or settings.engine()
    c = e["costs"]
    p, m = res["postings"], res["matches"]
    out = []
    for d, g in p.groupby("design", sort=False):
        mm = m[m.design == d]
        last = g[g.month > g.month.max() - 3]
        auto = g[g.auto]
        reviewed = g[~g.auto | g.qa]
        wrong_left = (~g.final_right).sum() + (mm.auto & ~mm.right).sum()
        minutes = g.minutes.sum() + mm.minutes.sum() + wrong_left * c["minutes"]["fix_error_at_year_end"]
        out.append({
            "design": d,
            "coverage": g.auto.mean(), "coverage_last_quarter": last.auto.mean(),
            "auto_precision": auto.suggestion_right.mean() if len(auto) else np.nan,
            "errors_per_1000": 1000 * (~g.final_right).mean(),
            "correction_rate": (~reviewed.suggestion_right).mean() if len(reviewed) else np.nan,
            "match_coverage": mm.auto.mean() if len(mm) else 0.0,
            "match_precision": mm[mm.auto].right.mean() if mm.auto.any() else np.nan,
            "minutes_per_100": 100 * minutes / len(g),
            "eur_per_invoice": (minutes * c["accountant_eur_per_minute"] + (g.tokens.sum() + 900 * (d == "llm_agent") * len(mm)) / 1000 * c["model_eur_per_1k_tokens"]) / len(g),
            "model_share": (g.method == "model").mean(),
            "p95_latency_ms": g.latency_ms.quantile(0.95),
            "invoices": len(g),
        })
    return pd.DataFrame(out).set_index("design")
