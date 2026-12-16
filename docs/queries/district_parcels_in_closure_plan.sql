-- District-owned parcels whose current schools the Facilities Master Plan recommends closing,
-- with the City's land area, building area, and market value (an estimate for tax-exempt
-- land, not a price). A parcel can hold several schools and a school several parcels.
SELECT opa_account, location, schools_current, plan_actions, zoning,
       land_area_sf, land_area_sf_status, building_area_sf, market_value, snapshot_date
FROM read_parquet('core/district_parcel.parquet')
WHERE plan_actions LIKE '%close%'
ORDER BY market_value DESC;
