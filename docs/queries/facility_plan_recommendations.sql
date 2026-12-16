-- What the district's February 2026 Facilities Master Plan recommends, with the scores it
-- printed for each school. A plan, not a decision: many projects depend on new funding.
-- Utilization is from the October 1, 2024 count (sy 2025); site capacity in seats is not
-- published. Do not rank schools by these scores.
SELECT recommendation,
       count(*) AS schools,
       round(median(utilization_pct), 1) AS median_utilization_pct,
       round(median(building_quality_pct), 1) AS median_building_score_pct,
       min(source_id) AS source_id
FROM read_parquet('core/facility_plan_school.parquet')
GROUP BY recommendation
ORDER BY schools DESC;
