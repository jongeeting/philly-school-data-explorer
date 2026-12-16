-- Deeds where the School District sold property (transfer_kind = 'sale': a deed with a price
-- over $1), newest first. One deed can cover several addresses. total_consideration is the
-- price on the deed; fair_market_value is the City's figure for transfer tax, not an appraisal.
SELECT recording_date, grantees, addresses, total_consideration, fair_market_value,
       building_ids, source_id
FROM read_parquet('core/district_property_sale.parquet')
WHERE transfer_kind = 'sale'
ORDER BY recording_date DESC
LIMIT 50;
