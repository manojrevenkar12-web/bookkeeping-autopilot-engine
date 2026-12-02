"""Writes the generated results section of README.md from reports/heldout.json (dev.json for the dev spread).
Never type a result into the README by hand."""

from __future__ import annotations

import json
import re
from typing import Any

from bae.core.settings import ROOT, engine

NAMES = {"manual": "Accountants post everything", "assignment_rules": "Assignment rules (supplier → last account)", "llm_agent": "Document model + LLM, posting when confident",
         "engine": "**This engine**", "no_memory": "without firm and dossier memory", "raw_threshold": "one raw score threshold (0.9) instead of certified",
         "no_facturx_parser": "Factur-X sent to the document model", "no_checks": "without the arithmetic checks"}
FORMATS = {"facturx": "Factur-X e-invoice", "pdf": "PDF with text", "scan": "Scan or photo (OCR)"}
KINDS = {"duplicate": "Duplicate invoice", "vat_rate": "VAT rate the supplier never charges", "capitalise": "Equipment that should be an asset", "amount_outlier": "Amount typed ×10"}


def pct(x: float | None, d: int = 1) -> str:
    return "–" if x is None else f"{100 * x:.{d}f}%"


def pts(x: float, d: int = 1) -> str:
    return f"{100 * x:+.{d}f} pts"


def table(head: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] + ["--:"] * (len(head) - 1)
    return "\n".join(["| " + " | ".join(head) + " |", "| " + " | ".join(sep) + " |", *["| " + " | ".join(r) + " |" for r in rows]])


def results(h: dict[str, Any], dev: dict[str, Any] | None) -> str:
    t = {r["design"]: r for r in h["table"]}
    en, ru, ll, ma = t["engine"], t["assignment_rules"], t["llm_agent"], t["manual"]
    g, ex, mt, rv, ro, ei = h["guarantee"], h["extraction"], h["matching"], h["revision"], h["rollout"], h["einvoicing"]
    tgt = engine()["gate"]["target_precision"]
    out = [f"*Held-out seeds {', '.join(map(str, h['seeds']))}, run once; generated {h['generated']} by `bae heldout` and `bae report`. "
           f"{h['firms']} accounting firms and {h['dossiers']} client companies per seed, twelve months, {h['invoices_per_design']:,} purchase invoices per design. "
           f"Every design reads the same documents and bank lines with the same luck. Config `{h['config_hash']}`.*", ""]
    out += [
        f"- **Autopilot coverage:** by the last quarter the engine posted {pct(en['coverage_last_quarter'], 0)} of invoices with no accountant, and "
        f"{pct(en['auto_precision'])} of those were right (account, amounts and VAT). Assignment rules automate {pct(ru['coverage_last_quarter'], 0)} "
        f"but are right on {pct(ru['auto_precision'])}; a document model and an LLM posting when confident: {pct(ll['coverage_last_quarter'], 0)} at {pct(ll['auto_precision'])}.",
        f"- **Errors left in the books:** {en['errors_per_1000']:.1f} per 1,000 invoices, fewer than accountants posting everything by hand ({ma['errors_per_1000']:.1f}), "
        f"assignment rules ({ru['errors_per_1000']:.1f}) or the LLM ({ll['errors_per_1000']:.1f}).",
        f"- **Accountant time:** {en['minutes_per_100']:.0f} minutes per 100 invoices including bank reconciliation and fixing the year's errors, against "
        f"{ma['minutes_per_100']:.0f} by hand and {ru['minutes_per_100']:.0f} with assignment rules: €{en['eur_per_invoice']:.2f} per invoice against €{ma['eur_per_invoice']:.2f}.",
        f"- **Learning from corrections:** an accountant changed {pct(en['correction_rate'], 0)} of the engine's suggestions, against {pct(ru['correction_rate'], 0)} "
        f"for rules and {pct(t['no_memory']['correction_rate'], 0)} for the same model without firm memory.",
        f"- **The guarantee:** on firms with unusual habits, a fixed 0.9 threshold left {g['unusual_conventions']['raw_threshold']['below_target']} of "
        f"{g['unusual_conventions']['raw_threshold']['cells']} firm-quarters below {pct(tgt, 0)} precision; the certified gate "
        f"{g['unusual_conventions']['engine']['below_target']} of {g['unusual_conventions']['engine']['cells']}.",
        f"- **Year-end review:** within a budget of {pct(rv['budget_share'], 0)} of entries, the checks found {pct(rv['recall'], 0)} of planted mistakes "
        f"(random sampling {pct(rv['random_recall'], 1)}, an LLM reading the ledger {pct(rv['llm_recall'], 0)}).",
        f"- **Rollout:** a dossier-randomised rollout estimates {ro['minutes_per_100']['estimate']:+.0f} accountant minutes per 100 invoices against assignment rules "
        f"(95% CI {ro['minutes_per_100']['lo']:+.0f} to {ro['minutes_per_100']['hi']:+.0f}); the truth in this simulation is {ro['minutes_per_100']['truth']:+.0f}.",
        "",
    ]
    out += ["### Main comparison", ""]
    rows = [[NAMES[d], pct(t[d]["coverage_last_quarter"], 0), pct(t[d]["auto_precision"]), f"{t[d]['errors_per_1000']:.1f}", pct(t[d]["correction_rate"], 0),
             pct(t[d]["match_coverage"], 0), pct(t[d]["match_precision"]), f"{t[d]['minutes_per_100']:.0f}", f"€{t[d]['eur_per_invoice']:.2f}", f"{t[d]['p95_latency_ms']:,.0f} ms"]
            for d in ("manual", "assignment_rules", "llm_agent", "engine")]
    out += [table(["Design", "Posted alone (last quarter)", "Right when posted alone", "Errors left / 1,000", "Suggestions corrected", "Bank lines matched alone",
                   "Right when matched alone", "Accountant min / 100 invoices", "Cost / invoice", "p95 reading time"], rows), ""]
    out += ["Accountant minutes include reviewing suggestions, fixing wrong ones, reconciling the bank by hand, and 12 minutes for every error found at year end. "
            "Cost adds model tokens at €0.002 per 1,000.", ""]
    out += ["### Ablations: the engine with one part removed", ""]
    rows = [[NAMES[d], pct(t[d]["coverage_last_quarter"], 0), pct(t[d]["auto_precision"]), f"{t[d]['errors_per_1000']:.1f}", pct(t[d]["correction_rate"], 0),
             f"{t[d]['minutes_per_100']:.0f}", pct(t[d]["model_share"], 1)] for d in ("engine", "no_memory", "raw_threshold", "no_facturx_parser", "no_checks")]
    out += [table(["Engine", "Posted alone (last quarter)", "Right when posted alone", "Errors left / 1,000", "Suggestions corrected", "Accountant min / 100", "Sent to the document model"], rows), ""]
    c = h["curve"]
    out += ["### Coverage month by month", "",
            table(["Month", *[str(m + 1) for m in range(len(c["engine"]["coverage"]))]],
                  [[NAMES[d].replace("**", ""), *[pct(v, 0) for v in c[d]["coverage"]]] for d in ("assignment_rules", "llm_agent", "no_memory", "engine")]), "",
            "The first two months are a shadow period: everything is reviewed, nothing is posted alone. Coverage then grows as each firm's corrections "
            "build its memory and its label pool certifies lower thresholds.", ""]
    out += ["### The certified gate", ""]
    rows = []
    for label, name in (("normal", "Firms as simulated"), ("unusual_conventions", "Firms with unusual habits (stress)")):
        for d in ("engine", "raw_threshold"):
            x = g[label][d]
            rows.append([name, NAMES[d].replace("**", ""), pct(x["coverage_last_quarter"], 0), pct(x["auto_precision"]), f"{x['below_target']} of {x['cells']}", pct(x["worst"])])
    out += [table(["World", "Gate", "Posted alone (last quarter)", "Right when posted alone", f"Firm-quarters below {pct(tgt, 0)}", "Worst firm-quarter"], rows), ""]
    out += ["### Reading documents: the simplest reliable reader first", ""]
    rows = []
    for d in ("engine", "no_checks", "no_facturx_parser", "llm_agent"):
        for f in ("facturx", "pdf", "scan"):
            x = ex[d].get(f)
            if x:
                rows.append([NAMES[d].replace("**", ""), FORMATS[f], pct(x["read_right"]), pct(x["model_share"], 0), f"{x['auto_read_errors_per_1000']:.1f}"])
    out += [table(["Design", "Document", "Read right", "Sent to the document model", "Misread and posted alone / 1,000"], rows), ""]
    out += ["### Bank reconciliation", ""]
    rows = [[NAMES[d].replace("**", ""), k, pct(v["coverage"], 0), pct(v["precision"]), f"{v['n']:,}"] for d in ("assignment_rules", "llm_agent", "engine") for k, v in mt[d].items()]
    out += [table(["Design", "Payment", "Matched alone", "Right when matched alone", "Bank lines"], rows), ""]
    out += ["### Revision Autopilot: year-end checks", ""]
    out += [f"{rv['entries']:,} postings across the held-out firms with {rv['planted']:,} planted mistakes; the reviewer looks at the top {pct(rv['budget_share'], 0)}.", "",
            table(["Mistake", "Planted", "Found in budget"], [[KINDS[k], f"{v['planted']:,}", pct(v["found"] / max(v["planted"], 1), 0)] for k, v in rv["by_kind"].items()]), "",
            f"Precision within the budget {pct(rv['precision'], 0)}. An LLM reading every entry finds {pct(rv['llm_recall'], 0)} and raises {rv['llm_false_flags']:,} false flags.", ""]
    out += ["### E-invoicing: what the September 2026 mandate does to coverage", ""]
    out += [table(["Factur-X share by December", "Posted alone (last quarter)", "Sent to the document model", "Accountant min / 100", "Cost / invoice"],
                  [[pct(float(k), 0), pct(v["coverage_last_quarter"], 0), pct(v["model_share"], 1), f"{v['minutes_per_100']:.0f}", f"€{v['eur_per_invoice']:.2f}"] for k, v in ei.items()]), "",
            "One seed per share: a few points of coverage either way is noise. The steady part is the reading: fewer documents reach the model and cost per invoice falls.", ""]
    out += ["### Rollout: what a dossier-randomised test would report", ""]
    out += [table(["Metric (engine minus assignment rules, months 4-12)", "Estimate", "95% CI (dossier bootstrap)", "Truth (all dossiers, both arms)"],
                  [[k.replace("_", " "), f"{v['estimate']:+.1f}", f"{v['lo']:+.1f} to {v['hi']:+.1f}", f"{v['truth']:+.1f}"] for k, v in ro.items() if isinstance(v, dict)]), ""]
    if dev:
        dt = {r["design"]: r for r in dev["table"]}
        out += ["### Dev seeds, for comparison", "",
                table(["Design (dev seeds " + ", ".join(map(str, dev["seeds"])) + ")", "Posted alone (last quarter)", "Right when posted alone", "Errors left / 1,000", "Accountant min / 100"],
                      [[NAMES[d], pct(dt[d]["coverage_last_quarter"], 0), pct(dt[d]["auto_precision"]), f"{dt[d]['errors_per_1000']:.1f}", f"{dt[d]['minutes_per_100']:.0f}"]
                       for d in ("assignment_rules", "llm_agent", "engine")]), ""]
    return "\n".join(out)


def write_readme() -> None:
    h = json.loads((ROOT / "reports" / "heldout.json").read_text())
    dev_path = ROOT / "reports" / "dev.json"
    dev = json.loads(dev_path.read_text()) if dev_path.exists() else None
    readme = ROOT / "README.md"
    body = results(h, dev)
    readme.write_text(re.sub(r"<!-- results:start -->.*<!-- results:end -->", lambda _: f"<!-- results:start -->\n{body}\n<!-- results:end -->", readme.read_text(), flags=re.S))
    print("README results written")
