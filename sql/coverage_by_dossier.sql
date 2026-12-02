-- The Autopilot control centre: coverage and corrections per client company over the last three months, worst first.
-- Redshift and DuckDB.
SELECT firm, dossier,
       COUNT(*)                                                              AS invoices,
       AVG(CASE WHEN auto THEN 1.0 ELSE 0.0 END)                             AS coverage,
       AVG(CASE WHEN suggestion_right THEN 0.0 ELSE 1.0 END)                 AS suggestion_error_rate,
       SUM(CASE WHEN format = 'facturx' THEN 1 ELSE 0 END) * 1.0 / COUNT(*)  AS facturx_share
FROM postings
WHERE design = 'engine' AND month >= (SELECT MAX(month) - 2 FROM postings)
GROUP BY firm, dossier
ORDER BY coverage ASC
LIMIT 20;
