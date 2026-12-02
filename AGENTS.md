# AGENTS.md

bookkeeping-autopilot-engine reads French purchase invoices, suggests postings the way each firm posts them, matches
the bank, runs year-end checks, and posts alone only where a certified precision holds. A simulated population of
accounting firms with hidden truth scores every design on the same documents with the same luck.

## Layout

| Path | What it is | May import |
|---|---|---|
| `src/bae/core/` | The engine (the product) | `bae.core` |
| `src/bae/world/` | Simulated firms, documents and bank lines, with truth | `bae.core` |
| `src/bae/lab/` | Simulated models, training, runner, experiments, report, snapshot, demo server | everything |
| `config/engine.yaml`, `config/chart.yaml` | What the engine knows: gate target, costs, chart of accounts | |
| `config/world.yaml`, `config/model.yaml` | The simulation's truth and error rates. Read only by `world/` and `lab/` | |
| `spark/`, `dags/`, `serving/`, `sql/` | Production jobs; each has a test | |
| `reports/` | Generated. Never edit by hand | |

## Invariants

1. `bae.core` never imports `bae.world` or `bae.lab` (`tests/test_boundary.py`).
2. Every reading passes the arithmetic checks before it is trusted; a document model's answer is checked the same way.
3. Factur-X documents are parsed, never sent to a model, unless the parser fails.
4. Nothing is posted alone without a certified threshold for its firm or dossier. Thresholds come only from
   `bae.core.gate.certify` on the unbiased label pool (shadow months, automation off, QA sample). Never hand-tune one.
5. Every accountant review is fed back to memory (`Engine.learn`); corrections take effect on the next invoice.
6. The PySpark job and its pandas twin produce the same memory cells (`tests/test_api_pipeline.py`).
7. Every design runs on the same documents with the same luck; an ablation is the engine with one part off.
8. Held-out runs once (`bae heldout`); `reports/heldout.lock` freezes the report and the code that made it; CI checks it.
9. README numbers come from `bae report`. Never type a result into the README.

## Commands

```bash
pip install -e ".[dev,spark]"
pytest -q
ruff check src tests spark dags serving scripts && mypy
bae dev            # about 15 minutes on two cores
bae snapshot
cd ui && npm ci && npm test && npm run build
```
