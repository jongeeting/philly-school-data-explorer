# Validation report

Generated 2026-12-17 by `uv run psd validate`. Hard checks fail the build; reconciliations compare independent sources and fail below a stated floor.

## Hard checks

| Check | Result | Detail |
| --- | --- | --- |
| school_metric grain is unique | pass | 0 duplicate keys |
| every metric school_id is in the registry | pass | 0 unknown |
| every measure is in the dictionary | pass | [] |
| statuses are from the allowed set | pass | [] |
| reported rows have a value | pass | 0 blank |
| every row has a source_id | pass | 0 blank |
| sy is within 2000 to 2027 | pass | range 2010 to 2027 |
| count measures are not negative | pass | 0 negative |
| percent measures are between 0 and 100 | pass | 0 outside; [] |
| school_year is unique by school and sy | pass | 8587 rows |
| school_profile has one row per school | pass | 495 rows |
| marts cover every metric school | pass |  |
| facility parts add up to site totals | pass | 0 sites differ by more than $1,000 |
| enrollment grades add to the all-grades row (within 1%) | pass | grades/all = 0.9986 over 5145 school-years |
| no school jumps onto another school's prior-year point | pass | 0 jumps |
| every corrected school location has a row in correction | pass | 57 corrected school-years |
| building_id is unique | pass | 414 buildings |
| every crosswalk key points at a building | pass | 896 keys |
| no outside key maps to two buildings | pass |  |
| school_building points at real schools and buildings | pass | 482 rows |
| most listed schools have a building from the district list (95%) | pass | 328 of 329 |
| every latest asbestos report has a building | pass | 0 without |
| every assessed building has a building_id | pass | 0 without |
| the five spending functions add to total expenditures (within 0.5%, 99% of agency-years) | pass | 1.0000 of 7,422 agency-years |
| commission Appendix B sums to the report's printed statewide totals (within $50) | pass | largest difference $8 |
| all 500 adequacy rows link to a state agency | pass | 500 of 500 |
| state-reported Basic Education Funding matches the commission's 2023-24 base (within 1%, 95% of districts) | pass | 0.994 of 500 districts |
| 2007 study: 471 districts below the cost estimate, $4.57B below-estimate gap, $4.38B net | pass | 471 below; $4.57B; net $4.38B |
| 2023 Kelly analysis: 412 districts with a shortfall totaling about $6.2B | pass | 412 districts; $6.26B |
| adequacy studies link to state agency IDs | pass | 501 and 500 districts |
| Ready to Learn grants equal foundation + adequacy + tax equity supplements (2024-25 on, within $5) | pass | 1000 district-years |
| 2024-25 adequacy supplements total about $494 million statewide (as reported) | pass | $493.8M |
| instruction + support + noninstructional spending approximates the state's current expenditures (within 5%, 99% of districts, 2021-22) | pass | 0.996 of 500 districts; median ratio 1.0008 |
| agency-years are unique in district_finance | pass | 11,215 rows |
| school_lineage links resolve to different schools and carry evidence | pass | 1 links; 0 unknown, 0 self, 0 without evidence |
| closure plan: every closing and receiving school resolves to a school_id | pass | 0 closing, 0 receiving unknown |
| closure plan pairs are unique | pass | 0 duplicates |
| staff: female plus male equals professional personnel (99%+) | pass | 100.0% |
| staff: classroom teachers never exceed professional personnel | pass | 0 rows |
| staff: Philadelphia City SD appears in every year 2013 to 2026 | pass | 14 years |
| teacher retention: outcomes add to the starting classroom teachers (95%+) | pass | 100.0% of 5457 |
| ESSA building ADM adds to the agency's ADM | pass | 0 of 4054 off |
| ESSA building expenditures add to the agency's within 1% for 97%+ of agency-years | pass | 98.4% |
| ESSA 2023-24 statewide ADM equals the state's printed total (1,629,339) | pass | 1,629,339.2 |
| ESSA Philadelphia City SD buildings link to a school_id (99%+) | pass | 100.0% of 1308 |
| ESSA ADM is within 10% of October 1 enrollment for 90%+ of charter agency-years | pass | 94.7% of 1047 |
| closure flows: every school resolves | pass | 0 unknown |
| closure flows: allocated gains equal each receiving school's gain once | pass | 3,369 allocated vs 3,369 |
| the 2013 closure registry lists 23 schools, all in the school table | pass | 23 rows |
| place units: 10 council districts, 66 wards, 22 police, 18 planning | pass | {} |
| tract population allocated to council districts matches the tract total | pass | 1,603,794 people |
| every located school falls in one unit of each place type | pass | 344 schools |
| derived council district agrees with the district's list for 97%+ of schools | pass | 99.4% of 344 |
| school budget group totals add to the scope subtotals | pass | 0 off |
| school budget scope subtotals add to the school total | pass | 0 off |
| school budget line items add to their group totals | pass | 0 of 5638 off |
| reports without a budget are empty ('No data available') pages | pass | 158 reports without a budget |
| school purchase lines add to their printed totals (within $2 of rounding) | pass | 0 off by more than $2; 134 of 8180 off by $1 or $2 |
| purchase report allotment totals equal the allotment report's school totals | pass | 0 of 2746 differ |
| position report FTE add to the purchase report's position counts | pass | 0 of 2743 differ |
| position lines with funding and activity not separated are under 0.2% | pass | 52 of 157906 |
| reports where the tool answered with a different school are excluded | pass | 13 excluded |
| every kept budget report's printed school code equals its requested code | pass | 2746 reports |
| school budget ULCS codes link to a school_id (a few non-school programs excepted) | pass | 2 codes without a school_id |

## Reconciliations against independent sources

| Comparison | School-years | Correlation | Total ratio | Floor | Result | Note |
| --- | --- | --- | --- | --- | --- | --- |
| state enrollment vs district October 1 count | 2,408 | 0.999 | 1.004 | 0.98 | pass | two independent counts of the same students |
| federal vs district students with an out-of-school suspension | 833 | 0.976 | 0.962 | 0.93 | pass | same school-years, 2013-14 on; the sources count somewhat differently |
| federal vs district enrollment | 1,584 | 0.990 | 1.018 | 0.95 | pass | federal count date differs from October 1 |
| facility FCI recomputed from costs | 76 | 1.000 | 1.000 | 0.999 | pass | repair cost / replacement value equals the reported index |

## Status mix in school_metric

| Status | Rows |
| --- | --- |
| reported | 687,894 |
| suppressed | 185,727 |
| not_reported | 76,900 |
| not_applicable | 57,089 |
| carried_forward | 14,444 |
| waived | 7,200 |
| derived | 1,625 |
| not_separately_measurable | 1,084 |
| blended | 495 |
| partial | 265 |
| invalid_in_source | 1 |

## Coverage: schools with a reported `all students` value, by measure and school year

| Measure | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 2027 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `asbestos_items` |  |  |  |  | 1 |  |  | 2 |  |  | 1 | 4 | 1 | 7 | 232 |  |
| `asbestos_items_damaged` |  |  |  |  | 1 |  |  | 2 |  |  | 1 | 4 | 1 | 7 | 232 |  |
| `building_capacity` |  |  |  |  |  | 246 | 246 | 246 | 250 | 248 | 246 | 246 | 245 | 245 | 258 |  |
| `catchment_size` |  |  |  |  |  | 329 | 337 | 341 | 350 | 328 | 327 | 334 | 334 | 343 | 332 |  |
| `cep_econ_disadvantaged_rate` |  |  |  |  |  |  |  |  |  |  |  | 245 |  |  |  |  |
| `crdc_enrollment` | 266 |  | 275 |  | 289 |  | 300 |  |  | 301 | 299 |  |  |  |  |  |
| `crdc_n_arrested` | 265 |  | 275 |  | 289 |  | 300 |  |  | 83 | 299 |  |  |  |  |  |
| `crdc_n_expelled` | 265 |  | 111 |  | 289 |  | 300 |  |  | 84 | 299 |  |  |  |  |  |
| `crdc_n_iss` | 265 |  | 275 |  | 289 |  | 300 |  |  | 84 | 299 |  |  |  |  |  |
| `crdc_n_oss` | 265 |  | 275 |  | 289 |  | 300 |  |  | 84 | 299 |  |  |  |  |  |
| `crdc_n_referred_law` | 265 |  | 165 |  | 289 |  | 300 |  |  | 84 | 299 |  |  |  |  |  |
| `enrollment_catchment_ratio` |  |  |  |  |  | 196 | 194 | 192 | 197 | 196 | 197 | 196 | 196 | 195 | 195 |  |
| `fca_condition_score_pct` |  |  |  |  |  |  |  |  |  |  | 73 |  |  |  |  |  |
| `fca_fci_pct` |  |  |  |  |  |  |  |  |  |  | 73 |  |  |  |  |  |
| `fca_school_score_pct` |  |  |  |  |  |  |  |  |  |  | 67 |  |  |  |  |  |
| `fca_suitability_score_pct` |  |  |  |  |  |  |  |  |  |  | 67 |  |  |  |  |  |
| `fpp_building_quality_pct` |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 218 |  |
| `fpp_neighborhood_vulnerability` |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 218 |  |
| `fpp_program_alignment_pct` |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 218 |  |
| `fpp_utilization_pct` |  |  |  |  |  |  |  |  |  |  |  |  |  | 216 |  |  |
| `grad_rate_4yr` |  |  |  |  |  |  | 79 | 84 | 85 | 84 | 87 | 84 | 86 | 85 |  |  |
| `grad_rate_5yr` |  |  |  |  |  |  | 73 | 82 | 83 | 83 | 83 | 86 | 84 | 85 |  |  |
| `growth_score_ela` |  |  |  |  |  |  | 292 | 297 |  |  | 231 | 294 | 295 | 291 |  |  |
| `growth_score_math` |  |  |  |  |  |  | 292 | 297 |  |  | 229 | 295 | 294 | 292 |  |  |
| `growth_score_science` |  |  |  |  |  |  | 288 | 294 |  |  | 247 | 296 | 293 |  |  |  |
| `lead_paint_components_positive` |  |  |  |  |  | 1 |  | 1 |  |  | 3 | 15 | 8 | 37 | 84 | 14 |
| `lead_paint_components_tested` |  |  |  |  |  | 1 |  | 1 |  |  | 3 | 15 | 8 | 37 | 84 | 14 |
| `lead_paint_positive_damaged` |  |  |  |  |  | 1 |  | 1 |  |  | 3 | 15 | 8 | 37 | 84 | 14 |
| `participation_ela` |  |  |  |  |  |  | 293 | 297 |  | 262 | 297 | 297 | 294 | 294 |  |  |
| `participation_math` |  |  |  |  |  |  | 293 | 297 |  | 294 | 271 | 297 | 294 | 294 |  |  |
| `participation_science` |  |  |  |  |  |  | 292 | 296 |  | 273 | 286 | 297 | 294 | 286 |  |  |
| `pct_catchment_students_attending` |  |  |  |  |  | 196 | 194 | 192 | 197 | 196 | 197 | 196 | 196 | 195 | 195 |  |
| `pct_enrollment_from_catchment` |  |  |  |  |  | 196 | 194 | 192 | 350 | 328 | 327 | 333 | 333 | 343 | 332 |  |
| `pct_grade3_reading_proficient` |  |  |  |  |  |  | 204 | 204 |  | 206 | 209 | 205 | 204 | 204 |  |  |
| `pct_grade7_math_proficient` |  |  |  |  |  |  | 177 | 178 |  | 180 | 182 | 182 | 177 | 178 |  |  |
| `pct_persistent_attendance` |  |  |  |  |  |  |  |  |  |  | 301 | 298 | 298 | 298 |  |  |
| `pct_proficient_ela` |  |  |  |  |  |  | 293 | 297 |  | 240 | 297 | 297 | 294 | 294 |  |  |
| `pct_proficient_math` |  |  |  |  |  |  | 293 | 297 |  | 287 | 271 | 297 | 294 | 294 |  |  |
| `pct_proficient_science` |  |  |  |  |  |  | 292 | 296 |  | 193 | 286 | 297 | 294 |  |  |  |
| `pct_regular_attendance` |  |  |  |  |  |  | 296 | 300 | 302 | 301 |  |  |  |  |  |  |
| `retention_total_enrollment` |  |  |  |  |  | 329 | 337 | 341 | 350 | 328 | 327 | 334 | 334 | 343 | 332 |  |
| `sdp_attendance_students` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_average_daily_attendance` |  |  | 212 | 216 | 215 | 215 | 215 | 215 | 215 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_attending_90` |  |  |  |  |  |  |  |  |  | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_attending_95` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_oss_0` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_oss_1` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_oss_2` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_oss_3` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_n_oss_4plus` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_oss_students` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_pct_attending_90` |  |  |  |  |  |  |  |  |  | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_pct_attending_95` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_pct_oss_0` |  |  | 212 | 216 | 216 | 213 | 213 | 213 | 213 | 213 | 214 | 215 | 216 | 216 |  |  |
| `sdp_serious_incidents_total` |  | 240 | 219 | 216 | 242 | 222 | 229 | 220 | 222 | 191 | 215 | 216 | 218 | 217 |  |  |
| `state_enrollment` |  |  |  |  |  |  | 299 | 304 | 304 | 301 | 302 | 301 | 299 | 298 |  |  |
| `students_attending_neighborhood_school` |  |  |  |  |  | 196 | 194 | 192 | 350 | 328 | 327 | 334 | 334 | 343 | 332 |  |
| `water_outlets_above_action` |  |  |  |  |  |  |  |  | 1 |  | 1 | 14 | 4 | 95 | 96 | 8 |
| `water_outlets_tested` |  |  |  |  |  |  |  |  | 1 |  | 1 | 14 | 4 | 95 | 96 | 8 |
