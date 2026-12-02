# 2. Learn each firm's habits as memory, not by retraining

## Context
Accounting firms post the same purchase to different accounts, all correct for them. A global model is wrong for
someone; retraining per firm is slow and needs data a new firm does not have.

## Decision
Keep the global PyTorch model for what purchases are, and store every review as counts per (dossier, supplier, kind of
purchase) and per firm. Combine them as a chain of Dirichlet updates. Corrections apply to the next invoice.

## Consequences
Suggestion corrections fall from about 30% (model alone) to under 10% (see the ablation). Memory is rebuilt monthly
from all reviews by the Spark job, so it can be audited and replayed.
