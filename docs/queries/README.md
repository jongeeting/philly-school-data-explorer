# Example queries

DuckDB SQL, run from the repository root against `core/` and `marts/` (or the same files from a
release). Every file here is run by `tests/test_queries.py`, so these stay correct.

| File | Question |
| --- | --- |
| `one_school_over_time.sql` | How have one school's enrollment, test scores, and attendance changed? |
| `suspensions_by_group.sql` | What share of students were suspended, by race, in the federal data? |
| `facility_condition_tiers.sql` | How many assessed sites fall in each district condition tier? |
| `lead_and_asbestos_by_governance.sql` | Which kinds of schools have recorded damaged lead paint or asbestos? |
| `buildings_with_recorded_damage.sql` | Which school buildings have recorded damage in an asbestos, lead-paint, or water inspection, and who is there now? |
| `district_property_by_use.sql` | How many parcels does the School District own, and what is on them now? |
| `district_property_sales.sql` | What property has the School District sold, to whom, and for how much? |
| `facility_plan_recommendations.sql` | What does the 2026 Facilities Master Plan recommend, and with what scores? |
| `district_parcels_in_closure_plan.sql` | Which district-owned parcels hold schools the plan recommends closing? |
| `district_parcel_permits_and_violations.sql` | What permits and code violations has the City recorded on district property, by year? |

Rules for anything you build from these: read `status` before `value`; give the `sy` and the
source; do not rank schools; never rebuild groups under 20 students by subtraction.
