"""Wide tables for people, dashboards, and agents, plus the generated data dictionary.

marts/school_year     one row per school and school year (sy): who the school was that year,
                      and every school-level measure with an `all students` value that year
marts/school_profile  one row per school: identity, and for each measure the most recent
                      reported value and the school year (`<measure>_sy`) it is from

Only `reported` values are filled in; suppressed, waived, and other statuses are blank here, and
the long table core/school_metric keeps them with their status. Years differ by measure (a
facility score from 2022 sits beside attendance from 2025), so always read the `_sy` column
before comparing schools. These are facts, not rankings: there is no composite score.

Every column is described in schema/*.json and in the Parquet file metadata, generated from
registry/measures.csv (one source of truth), and docs/DATA_DICTIONARY.md lists them all.
"""

import json

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from . import CORE, ROOT
from .metrics import MEASURES

MARTS = ROOT / "marts"
SCHEMA = ROOT / "schema"
DOCS = ROOT / "docs"

COLUMN_DOCS = {
    "school_id": "Permanent minted school ID (sch_NNNNN); never reused. Outside codes are in school_id_xwalk.",
    "sy": "Spring year of the school year: 2025 means 2024-25 (fiscal year 2025, July to June).",
    "current_name": "Name in the most recent year the school appears in the district's lists.",
    "name": "School name in this school year.",
    "ulcs": "District Universal Location Code (4 digits); the most recent code, see school_id_xwalk for history.",
    "governance": "District, Charter, Contracted, or other, as the district's school list gives it.",
    "level": "Elementary, Middle, High, or a combination, as the district's school list gives it.",
    "admission_type": "Catchment, Citywide, Special Admission, or similar, as the district's school list gives it.",
    "category": "The district's school reporting category.",
    "council_district": "City Council district of the school's location.",
    "place_council_district": "City Council district the school's location falls in, from the City's 2024 boundaries (derived; compare council_district, which is as the district lists it).",
    "place_pa_house": "Pennsylvania House district the school's location falls in (Census TIGER/Line 2024).",
    "place_pa_senate": "Pennsylvania Senate district the school's location falls in (Census TIGER/Line 2024).",
    "place_ward": "Political ward the school's location falls in (City boundaries).",
    "place_zip": "ZIP code area the school's location falls in (City boundaries).",
    "place_police_district": "Police district the school's location falls in (City boundaries).",
    "place_planning_district": "City Planning Commission district the school's location falls in.",
    "first_sy_in_data": "First school year the school appears in any district list.",
    "last_sy_in_data": "Last school year the school appears in any district list (2027 means the 2026-27 list).",
    "year_opened": "Year the school opened, as the district reports it.",
    "year_closed_sy": "School year the school closed, as the district reports it; blank if still open.",
    "record_kind": "school for schools on the district's lists; otherwise a placeholder for a program that appears only in state data (for example 'program outside the district list').",
    "listed_in_latest_year": "True if the school is on the most recent district school list.",
    "value": "The measured value; read it with the measure's unit and denominator.",
    "status": "reported, suppressed, not_applicable, not_reported, carried_forward, waived, blended, not_separately_measurable, invalid_in_source, derived, or partial. A non-reported status is not a zero.",
    "source_id": "Points to the source table: publisher, URL, file, download date, hash, license.",
    "measure_id": "Measure code; defined in the measure table.",
    "student_group": "all, a race or ethnicity group, gender, grade, disability, English learner, or economic status.",
    "opa_account": "City Office of Property Assessment account number (9 digits), the City's parcel key.",
    "location": "Street address of the parcel as the City's property records give it.",
    "owner_1": "First owner name on the City's property record, as written.",
    "owner_2": "Second owner name line on the City's property record, as written.",
    "owner_match": "How the record names the district: district (owner is the district), co_owner (another owner first, the district second), or city_for_school (owned by the City with the Board of Education or a public school named second).",
    "opa_category": "The City's property category (COMMERCIAL, VACANT LAND, ...) on the property record.",
    "building_type": "The City's building type description for the parcel (for example SCHOOL, OFFICE BLDNG - Low Rise); blank for land with no building.",
    "zoning": "Zoning district on the City's property record.",
    "land_area_sf": "Parcel land area in square feet, from the City's property record. Withheld when land_area_sf_status is invalid_in_source.",
    "land_area_sf_status": "reported, not_reported, or invalid_in_source (withheld by a row in corrections/district_parcel.csv).",
    "building_area_sf": "Building floor area in square feet (the City's livable area field).",
    "building_area_sf_status": "reported, not_reported, or invalid_in_source.",
    "year_built_status": "reported, not_reported, or invalid_in_source.",
    "market_value": "The City's certified market value in dollars for the assessment year. For tax-exempt public property it is an estimate, not a sale price.",
    "market_value_status": "reported, not_reported, or invalid_in_source.",
    "exempt_land": "Assessed land value exempt from property tax, in dollars.",
    "exempt_building": "Assessed building value exempt from property tax, in dollars.",
    "taxable_land": "Assessed land value subject to property tax, in dollars.",
    "taxable_building": "Assessed building value subject to property tax, in dollars.",
    "assessment_date": "Date the City's assessment record was last updated.",
    "sale_date": "Date of the last recorded transfer on the City's property record (often a nominal or confirmatory deed for public land).",
    "sale_price": "Price of the last recorded transfer on the City's property record, in dollars.",
    "building_ids": "Buildings in this project's building list on the parcel (building_id, semicolon separated).",
    "n_buildings": "Number of buildings in this project's list on the parcel.",
    "building_kinds": "Kinds of those buildings (school_building, field_house, annex, garage_or_barn, ...).",
    "schools_current": "Schools listed in those buildings in the latest district list (school_id, semicolon separated).",
    "n_schools_current": "Number of schools listed in those buildings in the latest district list.",
    "governance_current": "Governance of those schools (District, Charter), semicolon separated.",
    "permit_number": "The City's permit number.",
    "address": "Street address on the City record.",
    "issue_date": "Date the City issued the permit (YYYY-MM-DD).",
    "issue_year": "Calendar year of issue_date.",
    "permit_group": "Derived: kind of permit, the same across the City's old and new systems (electrical, building, plumbing, mechanical, zoning, fire_suppression, demolition, site_utility, sign, operations, administrative, other).",
    "permit_type": "Permit type as the City records it (a Hansen code such as BP_ALTER, or an Eclipse name such as Building).",
    "permit_description": "The City's description of the permit type.",
    "type_of_work": "Type of work on the permit (for example New Construction, Alterations), where the City records it.",
    "scope_of_work": "Approved scope of work, as written on the permit.",
    "permit_status": "Permit status in the City's record (for example Issued, Completed, Expired).",
    "completed_date": "Date the permit was completed, where recorded.",
    "contractor": "Contractor named on the permit (a business, as the City records it).",
    "system_of_record": "City record system the row comes from (HANSEN before the switch, ECLIPSE after).",
    "violation_number": "The City's violation number.",
    "case_number": "The City's case number; one inspection case can cite several violations.",
    "violation_date": "Date of the violation (YYYY-MM-DD).",
    "violation_year": "Calendar year of violation_date.",
    "violation_group": "Derived from the code prefix: fire_code (F, FC), property_maintenance (PM), administrative (A), building_code (B), clip (CP, the City's cleanup program), other.",
    "violation_code": "Code section cited.",
    "violation_title": "Short title of the code section cited.",
    "violation_status": "Violation status in the City's record (OPEN, CLOSED, COMPLIED, and others).",
    "resolution_date": "Date the violation was resolved, where recorded.",
    "resolution_code": "How the violation was resolved, as the City records it.",
    "case_type": "Case type (for example NOTICE OF VIOLATION).",
    "case_status": "Status of the inspection case.",
    "case_responsibility": "City unit responsible for the case (for example FIRE SAFETY INVESTIGATOR).",
    "case_priority": "Case priority as the City records it.",
    "case_created_date": "Date the inspection case was opened.",
    "case_completed_date": "Date the inspection case was closed, where recorded.",
    "tied_to": "For a closing school, the school_ids of its receiving schools; for a receiving school, the school_ids of the closing schools whose students it would take (from registry/closure_plan_2026.csv).",
    "role": "closing (the plan recommends closing it) or receiving (named in the plan as taking a closing school's students or program).",
    "receiving_rule": "How a receiving school is tied to a closing one: reassigned, merged_into, feeder_adds_grades, catchment_reassigned (none_named when the plan names no receiving school).",
    "plan_utilization_pct": "The plan's Capacity/Utilization score, percent, October 1, 2024 count (same as utilization_pct in facility_plan_school).",
    "enrollment_5y_ago": "District October 1 enrollment five school years before enrollment_sy (2020-21).",
    "enrollment_10y_ago": "District October 1 enrollment ten school years before enrollment_sy (2015-16).",
    "enrollment_sy": "School year (spring year) of the enrollment column.",
    "n_schools_in_building": "Schools listed in this building in the latest district list.",
    "building_enrollment": "Enrollment of every school listed in the building now, added; blank if any of them has no count.",
    "schools_in_building": "school_ids listed in the building now, semicolon separated.",
    "seats_unfilled": "building_capacity minus building_enrollment: seats the building's schools do not fill this year. Blank when either is missing.",
    "building_utilization_pct": "building_enrollment / building_capacity, percent. Compare with plan_utilization_pct, which uses an earlier count and counts PreK seats.",
    "permits_since_2015": "City permits issued since 2015 on the building's parcel (see district_parcel_permit); blank when the parcel is not district-owned.",
    "last_permit_date": "Issue date of the latest City permit on the parcel.",
    "violations_open": "City code violations on the parcel still OPEN at the fetch (see district_parcel_violation); blank when the parcel is not district-owned.",
    "source_ids": "Sources joined for the row, semicolon separated.",
    "building_name": "Name on the asbestos report cover, else the school list or folder name.",
    "year_built": "Year built from the asbestos report cover or the facility assessment.",
    "lead_components_tested": "Painted components tested by XRF in the latest full lead-safe survey.",
    "lead_components_positive": "Components the inspector called positive for lead paint.",
    "lead_positive_damaged": "Positive components with damaged paint at assessment.",
    "lead_survey_sy": "School year the lead survey ended.",
    "asbestos_report_sy": "School year of the asbestos report.",
    "water_sample_sy": "School year of the water sampling.",
    "fca_report_sy": "School year of the assessment report.",
    "building_id": "Permanent minted building ID (bld_NNNNN); never reused. Outside keys are in building_xwalk.",
    "closed_name": "The school's name as the 2013 closure list gives it.",
    "closed_after_sy": "Last school year the school operated (spring year).",
    "ncessch": "NCES school ID in the federal Common Core of Data.",
    "address_2012": "The school's street address in the 2012-13 federal school directory.",
    "outcome": "sold, district_owns_school_in_use, district_owns_no_school_listed, or no_district_parcel_found.",
    "district_deed_ids": "City document ids of the district's deed(s) selling the building (see district_property_sale), semicolon separated.",
    "district_sale_recorded": "Date the district's deed was recorded (the earliest, if several).",
    "district_sale_grantee": "Buyer(s) named in the district's deed(s), as recorded.",
    "district_sale_consideration": "Price written in the district's deed(s), dollars, added across deeds. One price can cover several parcels (district_sale_n_parcels).",
    "district_sale_n_parcels": "Property lines in the district's deed(s): more than one means the price covers several parcels.",
    "later_deeds": "Deeds on the listed parcels after the district's sale between other parties, from the City's transfer records by account (accounts renumbered after a split can hide some; see resale_date).",
    "last_deed_date": "Date of the latest of those deeds.",
    "last_deed_grantee": "Grantee of the latest of those deeds.",
    "last_deed_consideration": "Price in the latest of those deeds; it can cover other parcels (last_deed_n_lines).",
    "last_deed_n_lines": "Property lines in that deed.",
    "owner_now": "Owner of the primary parcel in the City's assessment today.",
    "resale_date": "Latest sale date in the City's assessment after the district's deed, if it is not itself a district deed.",
    "resale_price": "Price of that sale; it can be a nominal transfer between related parties.",
    "opa_category_now": "The assessor's category for the primary parcel today.",
    "building_description_now": "The assessor's building description for the primary parcel today; it can lag a change of use.",
    "market_value_now": "City market value of the listed parcels today, added (an assessment, not a price).",
    "district_building_name": "Name of the district building(s) on the parcel in the building mart, if any.",
    "schools_listed_now": "school_ids the district's latest list places in the building (district and charter), semicolon separated.",
    "school_names_now": "Current names of those schools.",
    "permits_since_closing": "City permits issued on the listed parcels since July 1, 2013.",
    "note": "Why a parcel or deed was chosen, where it needed judgment.",
    "plan_actions": "Facilities Master Plan (February 2026) actions for the schools listed on the parcel now (maintain, modernize, co_locate, repurpose, close, relocate), from facility_plan_school; blank when no plan school is there.",
    "parcel_use": "Derived: school_in_use, school_charter_only, school_building_no_school, support_facility_only, or not_in_building_list (land, lots, offices, or buildings this project has not listed).",
    "snapshot_date": "Date the source records were retrieved.",
    "correction_id": "Correction applied to the row, if any; see the matching corrections file.",
    "document_id": "The City's recorded document number.",
    "document_type": "Recorded document type as the City gives it (DEED, DEED MISCELLANEOUS, ...).",
    "document_date": "Date on the document.",
    "recording_date": "Date the document was recorded with the City.",
    "grantors": "Sellers or transferors named on the document, semicolon separated.",
    "grantees": "Buyers or transferees named on the document, semicolon separated.",
    "addresses": "Street addresses the document covers, semicolon separated.",
    "n_address_lines": "Number of distinct street address lines on the document.",
    "opa_accounts": "OPA accounts the City matched to the document's lines, semicolon separated; often blank for older deeds.",
    "total_consideration": "Total price stated on the deed, in dollars; $1 or blank is a nominal transfer.",
    "fair_market_value": "Fair market value the City recorded for transfer tax purposes, in dollars.",
    "name_in_plan": "School name as printed in the Facilities Master Plan.",
    "address_in_plan": "School address as printed in the Facilities Master Plan.",
    "current_grades": "Grades served, as printed in the plan (for example K-08).",
    "network": "District learning network, as printed in the plan.",
    "has_prek": "True if the plan says the school currently has a PreK program.",
    "recommendation": "Facility recommendation as printed (Maintain, Modernize, Co-Locate, Repurpose, Close, Relocate, or a combination such as 'Close, Modernize, + Repurpose').",
    "actions": "The recommendation as a list of actions: maintain, modernize, co_locate, repurpose, close, relocate (semicolon separated).",
    "facility_text": "The plan's text under Facility Recommendation: what would be done, when, and whether it depends on new funding.",
    "catchment_heading_text": "Text printed under the 'Catchment Recommendation' heading (on most pages it describes the grade band).",
    "grade_band_heading_text": "Text printed under the 'Grade Band Change' heading (on most pages it describes the catchment).",
    "building_quality_pct": "School Building score, percent (see measure fpp_building_quality_pct).",
    "building_quality_rating": "The district's word for the School Building score (Unsatisfactory, Poor, Fair, Good, Excellent).",
    "program_alignment_pct": "Program Alignment score, percent (see measure fpp_program_alignment_pct).",
    "program_alignment_rating": "The district's word for the Program Alignment score.",
    "utilization_pct": "Capacity/Utilization score, percent of capacity, October 1, 2024 enrollment (see measure fpp_utilization_pct). Blank where the plan shows a dash.",
    "utilization_rating": "The district's word for utilization (Severely Underutilized to Severely Overcrowded).",
    "neighborhood_vulnerability": "Neighborhood Vulnerability, 1 (very low risk) to 5 (very high risk).",
    "neighborhood_vulnerability_rating": "The district's words for Neighborhood Vulnerability.",
    "pdf_page": "Page of the plan PDF the row comes from, to check against the source.",
    "transfer_kind": "Derived: sale (DEED with a price over $1), nominal (DEED for $1 or no stated price), condemnation, or other_deed (miscellaneous deeds such as utility easements and corrections).",
}
TABLES = {
    "school": (
        "one row per school_id",
        "Every school that appears in a district list, 2002 to 2027.",
    ),
    "school_year_attr": ("school_id x sy", "Name, governance, level, and admission type by year."),
    "school_id_xwalk": (
        "school_id x outside code x valid years",
        "ULCS, AUN, NCES, and other codes with the years each applies.",
    ),
    "school_event": ("one row per event", "Name and level changes, openings, and closures."),
    "school_parcel": (
        "school_id x valid years",
        "The City parcel (OPA account) the school occupies.",
    ),
    "school_metric": (
        "school_id x sy x measure_id x student_group",
        "Every school-level measure, long, with status and source.",
    ),
    "measure": (
        "one row per measure_id",
        "The measure dictionary: definition, unit, denominator, breaks, usage notes.",
    ),
    "enrollment": (
        "school_id x sy x grade x student_group",
        "Enrolled students from the October 1 count.",
    ),
    "assessment_result": (
        "school_id x sy x subject x grade x student_group",
        "State test results by performance level.",
    ),
    "catchment": ("school_id x sy", "Catchment boundary for the school year."),
    "catchment_flow": (
        "school_id x sy x origin geography",
        "Students by the neighborhood unit they live in.",
    ),
    "assignment_zone": ("zone x sy", "Assignment zones."),
    "geo_unit": (
        "one row per geographic unit",
        "Polygons of every type: catchments, assignment zones, neighborhoods, Census tracts, council districts, PA House and Senate districts, wards, ZIP codes, police districts, and planning districts. Place units are current boundaries (sy empty).",
    ),
    "school_place": (
        "school_id x unit_type",
        "The council district, PA House and Senate district, ward, ZIP code, police district, and planning district each school's location falls in (point in polygon, using the school's latest known location).",
    ),
    "geo_xwalk": ("geographic unit x neighborhood", "Population-weighted crosswalk between units."),
    "area_context": (
        "geographic unit x period",
        "American Community Survey context with margins of error.",
    ),
    "school_incident": (
        "school_id x sy x incident type",
        "Serious incidents as the district publishes them.",
    ),
    "school_state_attr": (
        "school_id x sy",
        "State designations (Title I, ESSA, career and technical programs).",
    ),
    "school_lead_paint": (
        "one row per lead-safe file",
        "Lead paint assessments (XRF), summarized per file.",
    ),
    "school_water_lead": (
        "one row per outlet sample",
        "Lead in drinking water by outlet, with follow-up retests.",
    ),
    "building_asbestos": (
        "one row per building and AHERA report",
        "Asbestos management totals from the room-by-room logs.",
    ),
    "building_asbestos_item": (
        "one row per confirmed or assumed asbestos material",
        "Materials, spaces, amounts, and damage from each building's latest report.",
    ),
    "school_placeholder": (
        "one row per program",
        "Programs that appear only in state data (cyber charters, non-public special education, programs outside the district list), with their own school_id.",
    ),
    "finance_lea": (
        "one row per agency (aun)",
        "Every school district, charter school, and career and technology center in the state's Annual Financial Report files, with its type and first and last year.",
    ),
    "finance_lea_line": (
        "aun x sy x account",
        "Each agency's reported revenue and expenditure by state account code, long, in nominal dollars. Accounts are hierarchical and the groups overlap: read finance_account before adding anything.",
    ),
    "finance_account": (
        "table_group x account_code",
        "Dictionary of the account codes in finance_lea_line: label and level (1 = broadest).",
    ),
    "finance_lea_tuition": (
        "aun x sy x tuition type",
        "Tuition a school district paid, by recipient: other districts, brick-and-mortar and cyber charter schools (regular and special education), career centers, and others.",
    ),
    "finance_lea_instruction": (
        "aun x sy",
        "Actual instruction expense by school district, 2008-09 to 2023-24 (the state's measure used in charter tuition rates).",
    ),
    "finance_lea_fund_balance": (
        "aun x sy x fund balance type",
        "General fund balance by committed, assigned, and unassigned.",
    ),
    "adequacy_befc_2024": (
        "one row per school district",
        "The Basic Education Funding Commission's 2024 adequacy gap and recommended funding for each school district (Appendix B of its report).",
    ),
    "adequacy_apa_2007": (
        "one row per school district",
        "The 2007 Costing-Out Study (Augenblick, Palaich and Associates): 2005-06 spending per pupil against the study's cost estimate per pupil (Appendix F). 2005-06 dollars.",
    ),
    "adequacy_kelly_2023": (
        "one row per school district",
        "Matthew Kelly's 2023 adequacy analysis: weighted student count, adequacy target, and shortfall for each school district (2021-22 spending).",
    ),
    "finance_bef_allocation": (
        "aun x payable year x component",
        "The state's Basic Education Funding allocation for each school district and payable year, with its components (base, student-weighted distribution, supplements) as the state's workbook labels them.",
    ),
    "finance_bef_input": (
        "aun x payable year x input",
        "The inputs the state publishes with each Basic Education Funding workbook: poverty, enrollment (adjusted ADM and weighted counts), local effort, and the district's current expenditures. Labels are as published and change by year.",
    ),
    "finance_district_enrollment": (
        "aun x sy",
        "Adjusted ADM, current expenditures net of tuition from patrons, and current expenditures per weighted student by data year, derived from the BEF workbooks (the latest workbook wins).",
    ),
    "finance_rtl_allocation": (
        "aun x payable year x component",
        "Ready to Learn Block Grant (and earlier PA Accountability Grant) allocations by school district; from 2024-25 split into a foundation amount and the enacted adequacy and tax equity supplements.",
    ),
    "school_closure_plan": (
        "closing school x receiving school (proposal)",
        "The district's December 2012 proposal as reported by the press: each school proposed for closure and the schools its students might go to (receiving_rule: named, or either when several were offered), with whether the closing school was later dropped from the district's list. A plan, not an outcome and not lineage.",
    ),
    "school_closure_flow": (
        "closed school x receiving school",
        "Observed enrollment change at schools whose 2013-14 catchment overlaps a school closed in 2013: the share of the closed catchment's population inside it, its 2012-13 and 2013-14 enrollment, the change, the change beyond the district-wide baseline, and that gain allocated across the closed catchments it overlaps. Describes enrollment totals, not where individual students went; not lineage.",
    ),
    "school_closure_flow_summary": (
        "closed school",
        "Per closed school: enrollment in its last year, the schools overlapping its catchment, their net change, and the allocated gain beyond baseline as a share of the closed enrollment. Shares near or above 1 mean gains are as large as the closed enrollment; they can include students from other sources.",
    ),
    "finance_school_ppe": (
        "building x sy",
        "The state's ESSA per-pupil expenditure report by school building (2018-19 to 2023-24), for every public school including charters: personnel and non-personnel expenditures from local, state and federal funds, average daily membership, and the derived expenditure per ADM. school_id is set when the building's state key (AUN-building number) is in school_id_xwalk. Excludes most central, debt and transfer costs, so it is not total spending per student.",
    ),
    "finance_lea_ppe": (
        "aun x sy",
        "The same ESSA report summed by agency (school district, charter school, career and technical center). Building rows add to these exactly for ADM.",
    ),
    "finance_lea_enrollment": (
        "aun x sy",
        "October 1 enrollment and low-income students by agency from PDE (2015-16 to 2025-26). A charter school is its own agency, so this is enrollment by charter school (multi-campus charters are one row). School districts exclude students they pay to attend charters.",
    ),
    "nonpublic_enrollment": (
        "aun x sy x grade x grade_label x funding x residency",
        "Private and nonpublic school enrollment from PDE (2016-17 to 2025-26) by institution, grade, funding (private_pay or public_funded) and residency. county is where the school is, not where students live, so Philadelphia rows include suburban students and miss Philadelphians at suburban schools. Residency is pa_resident or non_pa_resident from 2024-25 on and all before. Grades 7 and 8 combine elementary (7E, 8E) and secondary (7S, 8S) programs; grade_label keeps the source's label. Reporting is by the schools; completeness is not stated. Penn Foster High School (an online school in Lackawanna County) jumps from 12,453 to 82,204 students in 2023-24, so statewide totals are not comparable across that year.",
    ),
    "measure_coverage": (
        "measure x sy x sector",
        "For each measure, school year and sector, how many listed schools have a value. Shows where charter schools are missing from district-only files.",
    ),
    "staff_lea_profile": (
        "aun x sy",
        "Professional staff by agency and year (2012-13 to 2025-26 snapshots, October 1): counts of professional personnel, administrators, classroom teachers, coordinators and others by sex, and for full-time staff the average salary, years of service, years in the agency, and education level (1 to 6). Agency level only; individual staff records are not used. Charter schools are their own agencies.",
    ),
    "staff_lea_retention": (
        "aun x sy",
        "Where classroom teachers of one year were the next year (sy is the later year; 2015-16 to 2024-25 pairs are available for some years only): retained as a classroom teacher, in the same agency in another role, in a different agency as a teacher or in another role, or left Pennsylvania public education. Agency level.",
    ),
    "school_budget": (
        "school x sy x line",
        "School Budget Allotment Detail from the district's public School Budgets tool, one row per line item, group total, scope subtotal and school total (fiscal year ending in sy). These are budgets set in spring or summer, not actual spending; principals decide purchases within school-managed allotments. Use line_type to avoid double counting.",
    ),
    "school_budget_purchase": (
        "school x sy x line",
        "Summary of School Purchases from the School Budgets tool: the budget allotment totals, the school-based positions bought (count and amount by funding type), and discretionary spending by expenditure area. Budgets, not actual spending. Use section and line_type to avoid double counting.",
    ),
    "school_budget_position": (
        "school x sy x position line",
        "Position Summary of School Purchases: one row per position line (PIDN, position, subject or skill, funding source, activity) with full-time equivalents in the previous and current budget. fte_curr is the count in this fiscal year's budget; parse_note flags rows whose columns were repaired.",
    ),
    "school_budget_report": (
        "ulcs x sy",
        "One row per budget report requested, with the printed school total, the sum of line items, and whether the district published a budget for that school and year.",
    ),
    "building": (
        "one row per building_id",
        "One physical building: name, kind, address, year built, and the City parcel (OPA account) when known.",
    ),
    "building_xwalk": (
        "building_id x outside key",
        "Asbestos code, assessment part code, and lead and water folder keys, with how each link was made.",
    ),
    "school_building": (
        "school_id x building_id x years",
        "Which schools were in which buildings, from the street address in each year's district list, plus annex links.",
    ),
    "facility_condition": (
        "one row per assessed site",
        "Facility condition index, costs, and scores (2020 cycle).",
    ),
    "facility_condition_part": (
        "site x building or grounds",
        "Buildings and grounds within a site.",
    ),
    "facility_condition_system": (
        "site x building system",
        "Condition index and costs by major system.",
    ),
    "facility_plan_school": (
        "one row per school page in the plan (ulcs)",
        "The district's February 2026 Facilities Master Plan, school by school (218 district schools): the facility recommendation (Maintain, Modernize, Co-Locate, Repurpose, Close, or a combination) with its text, catchment and grade band text, and the four dashboard scores (School Building, Program Alignment, Capacity/Utilization, Neighborhood Vulnerability) with the district's rating words. A plan, not a decision: recommendations depend on funding and Board action. Text is as printed; on most pages the catchment and grade band texts appear under each other's headings. Staff names on the pages are not extracted. The scores are also in school_metric as fpp_* measures.",
    ),
    "district_parcel": (
        "one row per OPA account owned by the district",
        "Every parcel the City's property assessment records show as owned by the School District of Philadelphia (under any of its spellings), with land and building area, zoning, building type, certified market value, and the buildings and current schools on it. parcel_use is derived from this project's building list, not the City's or the district's label. One snapshot of the City's records (snapshot_date); ownership is as recorded by the City, which can lag deeds. Market value for tax-exempt public land is the City's estimate, not a sale price.",
    ),
    "district_property_sale": (
        "one row per recorded deed document with the district as grantor",
        "Deeds recorded with the City where the School District of Philadelphia is a grantor and not also a grantee, from the City's real estate transfer records (1974 on; coverage of older years is thin). transfer_kind separates sales (price over $1) from nominal transfers, condemnations, and miscellaneous deeds such as utility easements. A deed can cover several address lines and parcels. Price is the consideration recorded on the deed.",
    ),
    "closed_2013_building": (
        "one row per school closed in June 2013",
        "What became of the buildings of the 23 schools the district closed in June 2013: whether the district sold the building (the deed's date, buyer and price), any later sale, the owner and the assessor's use today, which school the district lists there now, and City permits and open violations. Addresses come from the 2012-13 federal school directory; parcels and deeds were chosen by hand (registry/closed_2013_buildings.csv). docs/closed_2013_buildings.md is the readable page.",
    ),
    "closure_plan_2026_school": (
        "one row per school in the 2026 plan's closures (closing or receiving)",
        "The 17 schools the February 2026 Facilities Master Plan recommends closing and the 32 schools the plan names as taking their students or programs (registry/closure_plan_2026.csv, read from the plan by hand with its page). Each row joins enrollment (2015-16, 2020-21, 2025-26), the building's seat capacity and the enrollment of every school in that building, the plan's scores, the building's condition and environmental results, and the City's records for its parcel. Capacity is a building figure; compare it with building_enrollment, not one school's enrollment. Facts for comparison, not a ranking; docs/closure_plan_2026 has a page per closing school.",
    ),
    "district_parcel_permit": (
        "one row per City permit (permit_number) on a district-owned parcel",
        "Permits from the City's Department of Licenses and Inspections (2007 on) for the OPA accounts in district_parcel at the time of the fetch: building, electrical, plumbing, mechanical, fire suppression, zoning, demolition and others, with the scope of work and contractor. A permit shows work was approved, not that it was finished or what it cost. permit_group reads the City's old (Hansen) and new (Eclipse) permit types alike. Records can predate the district's ownership of a parcel, and parcels the district has sold are not covered.",
    ),
    "district_parcel_violation": (
        "one row per City code violation (violation_number) on a district-owned parcel",
        "Code violations cited by the City's Department of Licenses and Inspections (2007 on) on the OPA accounts in district_parcel, grouped into cases. Most are fire code items from routine fire-safety inspections (testing records, extinguishers, signs, evacuation plans), so a count tracks how often and how closely a building is inspected as well as its condition. violation_group comes from the code prefix. Read violation_status for whether it is still open.",
    ),
    "source": ("one row per downloaded source file", "Publisher, URL, file, hash, and license."),
}


def refresh_measure_table() -> pd.DataFrame:
    m = pd.read_csv(MEASURES)
    m.to_csv(CORE / "measure.csv", index=False)
    m.to_parquet(CORE / "measure.parquet", index=False)
    return m


def _wide(metric: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    ok = metric[(metric["student_group"] == "all") & (metric["status"] == "reported")]
    ok = ok.dropna(subset=["value"])
    return ok.pivot_table(index=keys, columns="measure_id", values="value", aggfunc="first")


def _enrollment_measure() -> pd.DataFrame:
    e = pd.read_parquet(CORE / "enrollment.parquet")
    e = e[(e["grade"] == "ALL") & (e["student_group"] == "all") & (e["status"] == "reported")]
    e = e.dropna(subset=["count"]).drop_duplicates(["school_id", "sy"])
    return e[["school_id", "sy", "count"]].rename(columns={"count": "enrollment_count"})


def _all_schools() -> pd.DataFrame:
    """Listed schools plus placeholder records (programs that appear only in state data)."""
    school = pd.read_parquet(CORE / "school.parquet").assign(record_kind="school")
    ph = pd.read_parquet(CORE / "school_placeholder.parquet")
    ph = ph.rename(
        columns={
            "name": "current_name",
            "first_sy": "first_sy_in_data",
            "last_sy": "last_sy_in_data",
        }
    ).assign(record_kind=ph["kind"], listed_in_latest_year=False)
    return pd.concat(
        [school, ph[[c for c in ph.columns if c in school.columns]]], ignore_index=True
    )


def build_school_year() -> pd.DataFrame:
    metric = pd.read_parquet(CORE / "school_metric.parquet")
    wide = _wide(metric, ["school_id", "sy"]).reset_index()
    wide = wide.merge(_enrollment_measure(), on=["school_id", "sy"], how="outer")
    attrs = pd.read_parquet(CORE / "school_year_attr.parquet")[
        ["school_id", "sy", "name", "governance", "level", "admission_type", "council_district"]
    ]
    out = attrs.merge(wide, on=["school_id", "sy"], how="outer")
    school = _all_schools()[["school_id", "current_name"]]
    out = out.merge(school, on="school_id", how="left")
    out["name"] = out["name"].fillna(out["current_name"])
    out = out.drop(columns="current_name")
    first = ["school_id", "sy", "name", "governance", "level", "admission_type", "council_district"]
    measures = sorted(c for c in out.columns if c not in first)
    return out[first + measures].sort_values(["school_id", "sy"]).reset_index(drop=True)


def build_school_profile(school_year: pd.DataFrame) -> pd.DataFrame:
    school = _all_schools()
    attrs = (
        pd.read_parquet(CORE / "school_year_attr.parquet")
        .sort_values("sy")
        .groupby("school_id")
        .last()[["governance", "level", "admission_type", "council_district"]]
        .reset_index()
    )
    out = school.merge(attrs, on="school_id", how="left")
    place = pd.read_parquet(CORE / "school_place.parquet")
    wide_place = place.pivot(index="school_id", columns="unit_type", values="name")
    wide_place.columns = [f"place_{c}" for c in wide_place.columns]
    out = out.merge(wide_place.reset_index(), on="school_id", how="left")
    measures = [
        c
        for c in school_year.columns
        if c
        not in {
            "school_id",
            "sy",
            "name",
            "governance",
            "level",
            "admission_type",
            "council_district",
        }
    ]
    latest = {}
    for m in measures:
        d = school_year.dropna(subset=[m]).sort_values("sy").groupby("school_id").last()
        latest[m] = d[m]
        latest[f"{m}_sy"] = d["sy"]
    wide = pd.DataFrame(latest).reset_index()
    out = out.merge(wide, on="school_id", how="left")
    for m in measures:
        out[f"{m}_sy"] = out[f"{m}_sy"].astype("Int64")
    ordered = [
        c
        for c in out.columns
        if not c.endswith("_sy") or c in {"first_sy_in_data", "last_sy_in_data"}
    ]
    ids = [c for c in ordered if c not in measures]
    cols = ids + [x for m in sorted(measures) for x in (m, f"{m}_sy")]
    return out[cols].sort_values("school_id").reset_index(drop=True)


def column_docs(measures: pd.DataFrame) -> dict[str, dict]:
    docs = {c: {"description": d} for c, d in COLUMN_DOCS.items()}
    for r in measures.itertuples():
        docs[r.measure_id] = {
            "description": f"{r.name}. {r.definition}.",
            "unit": r.unit,
            "denominator": r.denominator,
            "usage_notes": r.usage_notes if isinstance(r.usage_notes, str) else "",
            "breaks": r.breaks if isinstance(r.breaks, str) else "",
            "source_key": r.source_key,
        }
        docs[f"{r.measure_id}_sy"] = {
            "description": f"School year (sy) the {r.measure_id} value is from."
        }
    return docs


def write_documented(df: pd.DataFrame, path, docs: dict[str, dict]) -> None:
    """Parquet with each column's description in the file's own metadata, plus a CSV copy."""
    table = pa.Table.from_pandas(df, preserve_index=False)
    fields = []
    for f in table.schema:
        meta = {k.encode(): str(v).encode() for k, v in docs.get(f.name, {}).items() if v}
        fields.append(f.with_metadata(meta))
    schema = pa.schema(fields, metadata={b"generated_by": b"philly-school-data-explorer"})
    pq.write_table(table.cast(schema), path)
    df.to_csv(path.with_suffix(".csv"), index=False)


def write_schema_json(name: str, df: pd.DataFrame, grain: str, docs: dict[str, dict]) -> None:
    SCHEMA.mkdir(exist_ok=True)
    cols = [{"name": c, "type": str(df[c].dtype), **docs.get(c, {})} for c in df.columns]
    body = {"table": name, "grain": grain, "rows": len(df), "columns": cols}
    (SCHEMA / f"{name}.json").write_text(json.dumps(body, indent=1, default=str) + "\n")


def build_measure_coverage() -> pd.DataFrame:
    """Per measure, school year and sector: how many listed schools have a value.

    Sectors are not covered evenly (district-only files leave charters blank), so every measure
    carries its coverage by sector. A school with no value is not a school with a zero."""
    metric = pd.read_parquet(CORE / "school_metric.parquet")
    attr = pd.read_parquet(CORE / "school_year_attr.parquet")[["school_id", "sy", "governance"]]
    listed = attr.groupby(["sy", "governance"])["school_id"].nunique().rename("schools_listed")
    have = (
        metric.dropna(subset=["value"])
        .merge(attr, on=["school_id", "sy"], how="inner")
        .groupby(["measure_id", "sy", "governance"])["school_id"]
        .nunique()
        .rename("schools_with_value")
        .reset_index()
    )
    out = have.merge(listed.reset_index(), on=["sy", "governance"], how="left")
    out["share_with_value"] = (out["schools_with_value"] / out["schools_listed"]).round(3)
    return out.sort_values(["measure_id", "sy", "governance"]).reset_index(drop=True)


def render_coverage(cov: pd.DataFrame, measures: pd.DataFrame) -> str:
    latest = cov.sort_values("sy").groupby(["measure_id", "governance"]).tail(1)
    wide = latest.pivot(index="measure_id", columns="governance", values="share_with_value")
    years = latest.groupby("measure_id")["sy"].max()
    names = measures.set_index("measure_id")["name"]
    lines = [
        "# Coverage by sector",
        "",
        (
            "Not every measure covers every sector. District files leave charter schools blank, "
            "federal and state files cover both, and some measures exist only for buildings. For "
            "each measure, this is the share of schools listed in its latest year that have a "
            "value, by sector. A blank is never a zero. Generated by `psd build-marts` from "
            "`marts/measure_coverage`."
        ),
        "",
        "| Measure | Latest sy | District | Charter | Contracted |",
        "| --- | --- | --- | --- | --- |",
    ]
    for mid in wide.index:
        row = wide.loc[mid]

        def pct(g, row=row):
            v = row.get(g)
            return "" if pd.isna(v) else f"{v:.0%}"

        lines.append(
            f"| {names.get(mid, mid)} (`{mid}`) | {int(years[mid])} | {pct('District')} | "
            f"{pct('Charter')} | {pct('Contracted')} |"
        )
    lines += [
        "",
        (
            "Shares are of schools listed that school year in each sector. A measure at 0% for "
            "charters (the district's attendance and suspension files) is missing for them, not "
            "zero; use the state's Future Ready measures for cross-sector comparison."
        ),
        "",
    ]
    return "\n".join(lines)


def build_marts() -> dict:
    MARTS.mkdir(exist_ok=True)
    measures = refresh_measure_table()
    docs = column_docs(measures)
    sy = build_school_year()
    cov = build_measure_coverage()
    write_documented(
        cov,
        MARTS / "measure_coverage.parquet",
        {
            "schools_listed": {
                "description": "Schools in the district's lists that year in this sector."
            },
            "schools_with_value": {
                "description": "Of those, how many have a value for the measure."
            },
            "share_with_value": {"description": "schools_with_value divided by schools_listed."},
        },
    )
    (ROOT / "docs" / "COVERAGE.md").write_text(render_coverage(cov, measures))
    profile = build_school_profile(sy)
    write_documented(sy, MARTS / "school_year.parquet", docs)
    write_documented(profile, MARTS / "school_profile.parquet", docs)
    write_schema_json("school_year", sy, "school_id x sy", docs)
    write_schema_json("school_profile", profile, "one row per school_id", docs)
    (SCHEMA / "measures.json").write_text(
        json.dumps(measures.fillna("").to_dict("records"), indent=1) + "\n"
    )
    write_dictionary(measures)
    return {"school_year": sy, "school_profile": profile, "measures": measures}


def _md(s) -> str:
    return "" if pd.isna(s) else str(s).replace("|", "/").replace("\n", " ")


def write_dictionary(measures: pd.DataFrame) -> None:
    """docs/DATA_DICTIONARY.md, generated from registry/measures.csv and the core tables."""
    out = [
        "# Data dictionary",
        "",
        (
            "Generated by `uv run psd build-marts` from `registry/measures.csv` and the tables "
            "in `core/`. Do not edit by hand: change the registry and rebuild."
        ),
        "",
        "## Tables",
        "",
        "| Table | Grain | What it holds | Rows | Columns |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, (grain, what) in TABLES.items():
        p = CORE / f"{name}.parquet"
        if not p.exists():
            continue
        cols = pq.read_schema(p).names
        rows = pq.ParquetFile(p).metadata.num_rows
        out.append(
            f"| `{name}` | {grain} | {what} | {rows:,} | {', '.join(f'`{c}`' for c in cols)} |"
        )
    out += [
        "| `marts/school_year` | school_id x sy | One row per school and school year, wide: name, governance, level, and every measure with an `all students` value | see schema | see `schema/school_year.json` |",
        "| `marts/building` | one row per building_id | One row per building with its latest asbestos, lead-paint, water, and facility-condition results and the schools there now | see schema | see `schema/building.json` |",
        "| `marts/district_finance` | aun x sy | Headline finance lines for every school district, charter school, and career center: spending by function, revenue by source, Basic Education Funding, charter tuition paid, instruction expense, fund balance; nominal dollars | see schema | see `schema/district_finance.json` |",
        "| `marts/adequacy_compare` | one row per school district | The three adequacy studies side by side (2007 Costing-Out, 2023 Kelly, 2024 commission), each in its own columns with its own units; they are different estimates by different methods, not versions of one number | see schema | see `schema/adequacy_compare.json` |",
        "| `marts/school_profile` | one row per school_id | Most recent reported value of each measure and its year (`<measure>_sy`) | see schema | see `schema/school_profile.json` |",
        "",
        "## Reading a value",
        "",
        "- `sy` is the spring year: 2025 is the 2024-25 school year.",
        "- Look at `status` before `value`: only `reported` is a measurement. Suppressed, waived, and not-applicable values are not zeros.",
        "- Read the measure's `denominator` and `usage_notes`; some measures (facility, lead, asbestos, water) are point-in-time records from one inspection, not yearly series.",
        "- Groups under 20 students are suppressed at the source; never rebuild them by subtraction.",
        "- These are facts for fair comparison, not rankings. No composite score exists.",
        (
            "- The wide marts carry each measure's `all students` value only. Measures by student "
            "group, and measures kept in their own tables (enrollment by grade, test results by "
            "level, catchment flows, area context), are read from the table named in `Lives in`."
        ),
        "",
        "## Measures",
        "",
        f"{len(measures)} measures. Student groups: `all` unless a measure's notes list others.",
        "",
    ]
    for source, group in measures.groupby("source_key", sort=True):
        out += [
            f"### {source}",
            "",
            "| Measure | Name | Definition | Unit | Denominator | Lives in | First sy | Breaks and notes |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for r in group.itertuples():
            notes = " ".join(x for x in [_md(r.breaks), _md(r.usage_notes)] if x)
            out.append(
                f"| `{r.measure_id}` | {_md(r.name)} | {_md(r.definition)} | {_md(r.unit)} | {_md(r.denominator)} | `{_md(r.table)}` | {_md(r.first_sy)} | {notes} |"
            )
        out.append("")
    (DOCS / "DATA_DICTIONARY.md").write_text("\n".join(out))
