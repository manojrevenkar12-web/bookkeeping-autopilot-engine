-- Autopilot KPIs per design. Standard SQL that runs on Redshift and on DuckDB, over `postings` (one row per invoice)
-- and `matches` (one row per bank line).
--   coverage            posted with no accountant (straight-through processing)
--   auto_precision      of those, posted right (account, amounts and VAT)
--   correction_rate     of the suggestions an accountant reviewed, the share they had to change
WITH p AS (
  SELECT design,
         COUNT(*)                                                                      AS invoices,
         AVG(CASE WHEN auto THEN 1.0 ELSE 0.0 END)                                     AS coverage,
         SUM(CASE WHEN auto AND suggestion_right THEN 1 ELSE 0 END) * 1.0
           / NULLIF(SUM(CASE WHEN auto THEN 1 ELSE 0 END), 0)                          AS auto_precision,
         SUM(CASE WHEN (NOT auto OR qa) AND NOT suggestion_right THEN 1 ELSE 0 END) * 1.0
           / NULLIF(SUM(CASE WHEN NOT auto OR qa THEN 1 ELSE 0 END), 0)                AS correction_rate,
         1000.0 * AVG(CASE WHEN final_right THEN 0.0 ELSE 1.0 END)                     AS errors_per_1000,
         100.0 * SUM(minutes) / COUNT(*)                                               AS posting_minutes_per_100
  FROM postings GROUP BY design
), m AS (
  SELECT design,
         AVG(CASE WHEN auto THEN 1.0 ELSE 0.0 END)                                     AS match_coverage,
         SUM(CASE WHEN auto AND "right" THEN 1 ELSE 0 END) * 1.0
           / NULLIF(SUM(CASE WHEN auto THEN 1 ELSE 0 END), 0)                          AS match_precision
  FROM matches GROUP BY design
)
SELECT p.design, p.invoices, p.coverage, p.auto_precision, p.correction_rate, p.errors_per_1000, p.posting_minutes_per_100,
       m.match_coverage, m.match_precision
FROM p JOIN m ON m.design = p.design
ORDER BY p.coverage DESC;
