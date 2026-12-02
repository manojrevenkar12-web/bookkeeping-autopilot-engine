# 1. Read with the simplest reliable reader, check everything

## Context
A document model can read any invoice, but it costs tokens and seconds per page and makes its own errors. Factur-X
invoices are structured XML, and most PDFs have a text layer.

## Decision
Parse Factur-X; read text documents with rules; check every reading by arithmetic (HT + TVA = TTC, TVA = HT × a legal
rate). Only readings that fail go to the document model, and its answer must pass the same checks.

## Consequences
In the simulation only scans that fail the checks reach the model (about 2% of invoices). The checks cannot catch a
misreading that still adds up (all totals scaled); the reliability prior and the certified gate cover that residue.
