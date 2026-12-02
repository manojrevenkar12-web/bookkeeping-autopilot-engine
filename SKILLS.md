# SKILLS.md

Repeatable tasks in this repository.

## Add an account or a kind of purchase
1. Add the account to `config/chart.yaml` (`accounts`, with its usual VAT rate) and the kind to `kinds` with the
   accounts firms use for it, most common first.
2. Add suppliers and descriptions for the kind in `src/bae/world/phrases.py` (`KINDS`).
3. Run `bae dev`; the account model and the memory pick it up with no code change.

## Add a year-end check
Add it to `bae.core.review.review` with a kind name and a score, a planted mistake to `bae.lab.revision.ledger`, a
case to `tests/test_matching_review.py`, and a label in `bae.lab.report.KINDS`.

## Change the precision Autopilot promises
Edit `gate.target_precision` or `gate.delta` in `config/engine.yaml`, run `bae dev`, read the coverage curve and the
gate table. Never set a threshold by hand.

## Onboard a firm
Shadow months come from `gate.shadow_months`; reviews arrive through `POST /v1/reviews`; recertification runs in the
monthly DAG (`recertify_gates`).

## Read a new document format
Add a parser to `bae.core.extraction` that returns an `Extraction`, route the format in `extract`, and make sure
`check` still runs on its output.

## Run the held-out seeds
Only once, after dev is final: `bae heldout`, `python scripts/lock.py write`, `bae report`, `bae snapshot`.

## Connect a real model
`Engine(..., model=LiteLLMModel("<vision model>", "<text model>"), ...)`. The checks and the gate do not change.
