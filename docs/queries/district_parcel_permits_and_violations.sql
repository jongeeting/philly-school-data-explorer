-- City permits and code violations on property the School District owns, by year and kind.
-- A permit shows approved work, not completed work or its cost. Most violations are fire code
-- items from routine fire-safety inspections, so counts reflect how often a building is
-- inspected as well as its condition. Do not rank schools by these counts.
SELECT 'permit' AS record, issue_year AS year, permit_group AS kind,
       count(*) AS records, count(DISTINCT opa_account) AS parcels, min(source_id) AS source_id
FROM read_parquet('core/district_parcel_permit.parquet')
WHERE issue_year >= 2020
GROUP BY ALL
UNION ALL
SELECT 'violation', violation_year, violation_group,
       count(*), count(DISTINCT opa_account), min(source_id)
FROM read_parquet('core/district_parcel_violation.parquet')
WHERE violation_year >= 2020
GROUP BY ALL
ORDER BY record, year, records DESC;
