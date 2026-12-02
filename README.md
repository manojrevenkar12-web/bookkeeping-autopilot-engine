# bookkeeping-autopilot-engine

A Bookkeeping Autopilot for French small businesses and their accounting firms. It reads every purchase invoice
(Factur-X e-invoices, PDFs, scans), suggests the account and VAT the way *this* firm and *this* client company post
them, matches bank lines to invoices, and runs the year-end checks. It posts on its own only where a precision of
99% is certified on the firm's own reviewed entries; everything else goes to an accountant, and every review
teaches it.

Built by [Manoj Kumar Prakash](https://www.linkedin.com/in/manoj-kumar-prakash-52b7a01b6/) as a portfolio project for
the Senior Machine Learning Engineer, Embedded AI role at Pennylane (Copilot and Autopilot: invoice parsing,
classification, accounting suggestions, matching, Bookkeeping and Revision Autopilot). The firms, their client
companies, invoices, bank lines and the generative models are simulated with stated error rates (see
[Limits](#limits)); the engine code does not know that.

![Dashboard](docs/dashboard.png)

## The problem

- **Automation coverage is only worth it if it is right.** An entry posted to the wrong account, with the wrong VAT,
  is found at the year-end review (or by the tax office) and costs far more than reviewing it would have.
- **Firms disagree, and they are all right.** One firm posts software to 651, another to 6135; one client company's
  online orders are office supplies, a shop's are goods for resale. A model trained on everyone's postings is wrong
  for somebody, and "supplier → last account" rules break when a marketplace sells a bit of everything.
- **Most documents do not need a model.** From September 2026 more invoices arrive as Factur-X, structured XML; most
  PDFs have a text layer. Sending everything to a vision-language model costs money and seconds and adds errors.
- **A confidence score is not a guarantee.** A threshold of 0.9 that works for one firm lets a firm with unusual
  habits drift below the precision promised to it.

## What it does

```mermaid
flowchart LR
  D["Invoice<br/>Factur-X, PDF, scan"] --> X{"Factur-X?"}
  X -- yes --> P["Parse the XML<br/>(no model)"]
  X -- no --> R["Rules read totals<br/>and VAT lines"]
  R --> C{"HT + TVA = TTC<br/>and legal rates?"}
  P --> A
  C -- yes --> A["Account model (PyTorch)<br/>+ firm and dossier memory"]
  C -- no --> M["Document model<br/>(same checks)"] --> A
  A --> G{"Score above the firm's<br/>certified threshold?"}
  G -- yes --> AUTO["Post alone<br/>(QA sample still reviewed)"]
  G -- no --> H["Accountant reviews"]
  H -- "confirm or correct" --> MEM["Memory + label pool"]
  MEM --> A
  MEM --> CERT["Monthly: recertify thresholds"] --> G
  AUTO --> B["Bank matching<br/>single, grouped, instalments"]
  H --> B
  B --> Y["Year-end checks<br/>(Revision Autopilot)"]
```

| Part | What it is |
|---|---|
| Reading | Factur-X (CII XML) parsed exactly; PDFs and scans read by rules that understand French amounts, VAT lines and OCR slips (O/0, l/1, S/5); every reading checked by arithmetic (HT + TVA = TTC, TVA = HT × a legal rate, two-rate invoices); only failures go to a document model, whose answer must pass the same checks. |
| Account suggestion | A PyTorch classifier (hashed character n-grams of supplier and line description, amount band, client sector, VAT rate) over the Plan comptable général, temperature-scaled on held-out postings. |
| Memory | Every review is stored per (dossier, supplier, kind of purchase) and per firm, and applied as a chain of Dirichlet updates from the firm's habit to the dossier's history. Corrections take effect on the next invoice, without retraining. |
| Autopilot gate | Thresholds certified per firm (and per dossier once it has enough labels) on an unbiased label pool: shadow months, months when automation was off, and a random QA sample. Fixed-sequence testing down a grid with Clopper-Pearson bounds: with probability ≥ 95%, precision above the chosen threshold is ≥ 99%. |
| Bank matching | Candidates for one invoice, several invoices of one supplier, or an instalment; a logistic model on amount, date, name and invoice-number evidence; greedy one-to-one assignment; its own certified gate. |
| Revision Autopilot | Duplicates, a VAT rate the supplier never charges, equipment above the €500 asset threshold posted as an expense, amounts far from the supplier's usual, entries left in 471; ranked for a reviewer's budget. |
| Pipelines | `spark/memory_snapshot.py` (PySpark, Spark SQL functions only) rebuilds memory from every review; `dags/autopilot_monthly.py` (Airflow: EMR step, SageMaker training, recertification, Redshift publish); `serving/inference.py` (SageMaker model_fn / predict_fn). The pandas twin of the Spark job is tested against it. |
| API | FastAPI: `/v1/documents/read`, `/v1/postings/suggest`, `/v1/reviews`, `/v1/bank/reconcile`, `/v1/review/year-end`, SageMaker `/ping` and `/invocations`, Prometheus `/metrics`. Each part usable alone, e.g. by an orchestrator agent. |
| KPIs in SQL | `sql/autopilot_kpis.sql` (coverage, precision, correction rate, minutes) and `sql/coverage_by_dossier.sql` (the control centre), standard SQL for Redshift, run on DuckDB here. |

## Results

<!-- results:start -->
*Held-out seeds 41, 42, 43, run once; generated 2026-12-02 by `bae heldout` and `bae report`. 5 accounting firms and 150 client companies per seed, twelve months, 141,972 purchase invoices per design. Every design reads the same documents and bank lines with the same luck. Config `985339d6203fadf6`.*

- **Autopilot coverage:** by the last quarter the engine posted 83% of invoices with no accountant, and 99.8% of those were right (account, amounts and VAT). Assignment rules automate 99% but are right on 95.1%; a document model and an LLM posting when confident: 62% at 84.1%.
- **Errors left in the books:** 5.6 per 1,000 invoices, fewer than accountants posting everything by hand (10.3), assignment rules (39.1) or the LLM (81.4).
- **Accountant time:** 47 minutes per 100 invoices including bank reconciliation and fixing the year's errors, against 403 by hand and 83 with assignment rules: €0.35 per invoice against €3.02.
- **Learning from corrections:** an accountant changed 9% of the engine's suggestions, against 12% for rules and 32% for the same model without firm memory.
- **The guarantee:** on firms with unusual habits, a fixed 0.9 threshold left 2 of 15 firm-quarters below 99% precision; the certified gate 1 of 15.
- **Year-end review:** within a budget of 2% of entries, the checks found 81% of planted mistakes (random sampling 1.7%, an LLM reading the ledger 40%).
- **Rollout:** a dossier-randomised rollout estimates -31 accountant minutes per 100 invoices against assignment rules (95% CI -37 to -25); the truth in this simulation is -29.

### Main comparison

| Design | Posted alone (last quarter) | Right when posted alone | Errors left / 1,000 | Suggestions corrected | Bank lines matched alone | Right when matched alone | Accountant min / 100 invoices | Cost / invoice | p95 reading time |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| Accountants post everything | 0% | – | 10.3 | 24% | 0% | – | 403 | €3.02 | 48 ms |
| Assignment rules (supplier → last account) | 99% | 95.1% | 39.1 | 12% | 78% | 100.0% | 83 | €0.62 | 48 ms |
| Document model + LLM, posting when confident | 62% | 84.1% | 81.4 | 37% | 83% | 97.9% | 182 | €1.37 | 4,673 ms |
| **This engine** | 83% | 99.8% | 5.6 | 9% | 83% | 100.0% | 47 | €0.35 | 48 ms |

Accountant minutes include reviewing suggestions, fixing wrong ones, reconciling the bank by hand, and 12 minutes for every error found at year end. Cost adds model tokens at €0.002 per 1,000.

### Ablations: the engine with one part removed

| Engine | Posted alone (last quarter) | Right when posted alone | Errors left / 1,000 | Suggestions corrected | Accountant min / 100 | Sent to the document model |
| --- | --: | --: | --: | --: | --: | --: |
| **This engine** | 83% | 99.8% | 5.6 | 9% | 47 | 1.9% |
| without firm and dossier memory | 38% | 99.7% | 8.5 | 32% | 93 | 1.9% |
| one raw score threshold (0.9) instead of certified | 93% | 99.4% | 7.4 | 12% | 42 | 1.9% |
| Factur-X sent to the document model | 44% | 99.7% | 8.3 | 6% | 68 | 44.3% |
| without the arithmetic checks | 39% | 100.0% | 8.2 | 6% | 73 | 0.3% |

### Coverage month by month

| Month | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| Assignment rules (supplier → last account) | 0% | 0% | 94% | 97% | 98% | 99% | 99% | 99% | 99% | 99% | 99% | 99% |
| Document model + LLM, posting when confident | 0% | 0% | 62% | 62% | 61% | 61% | 62% | 62% | 62% | 62% | 62% | 63% |
| without firm and dossier memory | 0% | 0% | 21% | 29% | 32% | 36% | 36% | 38% | 37% | 37% | 37% | 38% |
| This engine | 0% | 0% | 49% | 67% | 69% | 74% | 76% | 79% | 81% | 81% | 82% | 85% |

The first two months are a shadow period: everything is reviewed, nothing is posted alone. Coverage then grows as each firm's corrections build its memory and its label pool certifies lower thresholds.

### The certified gate

| World | Gate | Posted alone (last quarter) | Right when posted alone | Firm-quarters below 99% | Worst firm-quarter |
| --- | --: | --: | --: | --: | --: |
| Firms as simulated | This engine | 83% | 99.8% | 0 of 45 | 99.3% |
| Firms as simulated | one raw score threshold (0.9) instead of certified | 93% | 99.4% | 2 of 45 | 98.9% |
| Firms with unusual habits (stress) | This engine | 72% | 99.8% | 1 of 15 | 98.7% |
| Firms with unusual habits (stress) | one raw score threshold (0.9) instead of certified | 89% | 99.3% | 2 of 15 | 98.7% |

### Reading documents: the simplest reliable reader first

| Design | Document | Read right | Sent to the document model | Misread and posted alone / 1,000 |
| --- | --: | --: | --: | --: |
| This engine | Factur-X e-invoice | 100.0% | 0% | 0.0 |
| This engine | PDF with text | 100.0% | 0% | 0.0 |
| This engine | Scan or photo (OCR) | 99.4% | 9% | 0.4 |
| without the arithmetic checks | Factur-X e-invoice | 100.0% | 0% | 0.0 |
| without the arithmetic checks | PDF with text | 100.0% | 0% | 0.0 |
| without the arithmetic checks | Scan or photo (OCR) | 95.8% | 1% | 0.1 |
| Factur-X sent to the document model | Factur-X e-invoice | 99.3% | 100% | 0.0 |
| Factur-X sent to the document model | PDF with text | 100.0% | 0% | 0.0 |
| Factur-X sent to the document model | Scan or photo (OCR) | 99.4% | 9% | 0.4 |
| Document model + LLM, posting when confident | Factur-X e-invoice | 99.3% | 100% | 1.0 |
| Document model + LLM, posting when confident | PDF with text | 97.9% | 100% | 2.2 |
| Document model + LLM, posting when confident | Scan or photo (OCR) | 94.3% | 100% | 5.8 |

### Bank reconciliation

| Design | Payment | Matched alone | Right when matched alone | Bank lines |
| --- | --: | --: | --: | --: |
| Assignment rules (supplier → last account) | single | 83% | 100.0% | 124,422 |
| Assignment rules (supplier → last account) | grouped | 0% | – | 3,637 |
| Assignment rules (supplier → last account) | instalment | 0% | 0.0% | 5,068 |
| Document model + LLM, posting when confident | single | 83% | 98.0% | 126,954 |
| Document model + LLM, posting when confident | grouped | 82% | 100.0% | 2,039 |
| Document model + LLM, posting when confident | instalment | 83% | 94.6% | 5,068 |
| This engine | single | 83% | 100.0% | 124,419 |
| This engine | grouped | 76% | 100.0% | 3,639 |
| This engine | instalment | 69% | 100.0% | 5,068 |

### Revision Autopilot: year-end checks

142,582 postings across the held-out firms with 3,040 planted mistakes; the reviewer looks at the top 2%.

| Mistake | Planted | Found in budget |
| --- | --: | --: |
| Duplicate invoice | 610 | 58% |
| VAT rate the supplier never charges | 869 | 88% |
| Equipment that should be an asset | 1,285 | 100% |
| Amount typed ×10 | 276 | 19% |

Precision within the budget 86%. An LLM reading every entry finds 40% and raises 4,276 false flags.

### E-invoicing: what the September 2026 mandate does to coverage

| Factur-X share by December | Posted alone (last quarter) | Sent to the document model | Accountant min / 100 | Cost / invoice |
| --- | --: | --: | --: | --: |
| 30% | 86% | 2.3% | 47 | €0.35 |
| 55% | 82% | 1.7% | 46 | €0.34 |
| 90% | 89% | 1.3% | 44 | €0.33 |

One seed per share: a few points of coverage either way is noise. The steady part is the reading: fewer documents reach the model and cost per invoice falls.

### Rollout: what a dossier-randomised test would report

| Metric (engine minus assignment rules, months 4-12) | Estimate | 95% CI (dossier bootstrap) | Truth (all dossiers, both arms) |
| --- | --: | --: | --: |
| minutes per 100 | -31.1 | -37.1 to -25.0 | -28.8 |
| errors per 1000 | -36.9 | -41.2 to -31.8 | -34.9 |

### Dev seeds, for comparison

| Design (dev seeds 1, 2, 3) | Posted alone (last quarter) | Right when posted alone | Errors left / 1,000 | Accountant min / 100 |
| --- | --: | --: | --: | --: |
| Assignment rules (supplier → last account) | 99% | 96.1% | 31.7 | 74 |
| Document model + LLM, posting when confident | 62% | 84.2% | 80.6 | 182 |
| **This engine** | 85% | 99.7% | 6.2 | 47 |

<!-- results:end -->

## How an Embedded AI team could use it

- **Onboard a firm in shadow mode** for two months: suggestions only, every entry reviewed. The reviews build its
  memory and its label pool; Autopilot switches itself on per firm when the certificate allows.
- **Watch the control centre**, not a global accuracy: coverage, corrections and the certified threshold per dossier
  (`sql/coverage_by_dossier.sql`). A dossier whose corrections rise loses its threshold at the next recertification.
- **Route by the simplest reliable reader.** Every Factur-X document that is parsed instead of sent to a model saves
  tokens and seconds; the checks decide when a model is needed.
- **Roll out by dossier, randomised,** and read the effect with a dossier-level bootstrap; the rollout table shows
  how close that estimate gets.

## Run it

```bash
pip install -e ".[dev]"            # add ".[spark]" for the PySpark job and its test
pytest -q
bae dev                            # every experiment on the dev seeds
bae heldout                        # once only; then python scripts/lock.py write
bae report && bae snapshot         # README results and dashboard data
bae sql                            # KPI SQL on the held-out tables with DuckDB
bae serve                          # API on :8840 (engine trained on dev seed 1, no document model)
cd ui && npm ci && npm test && npm run dev
```

```bash
curl -s localhost:8840/v1/postings/suggest -H 'content-type: application/json' \
  -d '{"dossier":"d1","firm":"f1","format":"pdf","content":"Bureau Express SAS\nFACTURE N° F0312345\nDate : 14/03/2026\nDésignation : Ramettes papier\nTotal HT 120,00 €\nTVA 20 % 24,00 €\nTotal TTC 144,00 €"}'
```

## Layout

| Path | What it is |
|---|---|
| `src/bae/core/` | The engine: reading, account model and memory, matching, gate, year-end checks, API, batch jobs. Never imports the simulation. |
| `src/bae/world/` | Simulated firms, client companies, suppliers, invoices (Factur-X, PDF, scans) and bank lines, with truth |
| `src/bae/lab/` | Simulated document model and LLM, training, the runner, experiments, report and dashboard data |
| `config/` | `engine.yaml` and `chart.yaml` (what the engine knows); `world.yaml` and `model.yaml` (the simulation's truth) |
| `spark/`, `dags/`, `serving/`, `sql/` | PySpark job, Airflow DAG, SageMaker handler and image, Redshift SQL |
| `ui/` | Dashboard over `ui/public/snapshot.json` |
| `reports/` | Generated; `heldout.lock` freezes the held-out report and the code that produced it |

## Limits

- **The accounting world is simulated.** Firms, conventions, suppliers, invoice layouts, OCR noise, payment habits,
  accountant minutes and the generative models' error rates are assumptions in `config/`. The comparison between
  designs is fairer than the absolute levels: every design reads the same documents with the same luck.
- **PDF layouts are a handful of templates**, so rules read every text PDF; real PDFs are messier and more of them
  would reach the document model. Scans carry character-level OCR noise, not layout damage.
- **Only purchase invoices and supplier payments** are posted; sales, payroll, fixed-asset schedules and VAT returns
  are out of scope. The year-end checks run on planted mistakes, not on real reviewers' findings.
- **No real model was called.** The LiteLLM adapter is written to its contract; the Airflow DAG and the SageMaker
  handler are tested by parsing and by a local round trip, not deployed.
- **The certificate holds for entries like the label pool.** A sudden change (a new supplier mix, a new chart) is
  caught at the next monthly recertification, not before.
