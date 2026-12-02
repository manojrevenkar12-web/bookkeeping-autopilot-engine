# 3. Certify Autopilot thresholds on an unbiased label pool

## Context
A fixed confidence threshold promises nothing: firms with unusual habits drift below the precision they were sold.
Labels are biased once Autopilot is on, because only uncertain entries are reviewed.

## Decision
Certify per firm (per dossier once it has 600 labels) on entries reviewed whatever their score: shadow months,
months when automation was off, and an 8% random QA sample. Test thresholds from strictest to loosest with
Clopper-Pearson bounds (fixed-sequence testing), skipping thresholds with too few entries to pass, which looks only at
scores.

## Consequences
With probability ≥ 95% the chosen threshold's precision is ≥ 99% for entries like the pool. Coverage is lower than
an aggressive raw threshold where the firm is easy, and the guarantee holds where it is not. The QA sample costs
accountant minutes; it is the price of knowing.
