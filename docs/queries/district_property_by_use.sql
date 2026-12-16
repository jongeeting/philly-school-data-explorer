-- Parcels the School District owns according to the City's property records, grouped by what
-- is on them now (parcel_use is derived from this project's building list). Market value is the
-- City's estimate for tax-exempt land, not a price; land area withheld as invalid in the source
-- is left out of the sum (see land_area_sf_status). Report the snapshot_date with any total.
SELECT parcel_use,
       count(*) AS parcels,
       round(sum(market_value) / 1e6, 1) AS market_value_millions,
       round(sum(land_area_sf) FILTER (WHERE land_area_sf_status = 'reported') / 43560, 1) AS acres,
       min(snapshot_date) AS snapshot_date,
       min(source_id) AS source_id
FROM read_parquet('core/district_parcel.parquet')
GROUP BY parcel_use
ORDER BY parcels DESC;
