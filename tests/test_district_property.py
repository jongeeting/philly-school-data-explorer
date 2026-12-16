import pandas as pd
import pytest

from phillyschools.district_property import (
    apply_corrections,
    build_district_parcel,
    build_district_sale,
    is_district_name,
    owner_match,
    parcel_use,
    transfer_kind,
)


def test_district_name_spellings():
    for name in [
        "SCHOOL DISTRICT OF PHILA",
        "SCHOOL DISTRICT OF PHILAD",
        "SCHOOL DIST OF PHILA",
        "THE SCHOOL DISTRICT OF PHILADELPHIA",
        "PHILA CITY SCHOOL DISTRICT",
        "BOARD OF ED",
        "BOARD OF PUBLIC EDUCATION",
        "SCHOOL DISTRICT OF PENNSYLVANIA",  # a typo on one recorded deed
    ]:
        assert is_district_name(name), name
    for name in [
        "CRISTO REY PHILADELPHIA HIGH SCHOOL",
        "SETTLEMENT MUSIC SCHOOL OF PHILA",
        "THE PHILADELPHIA SCHOOL",
        "SCHOOL DISTRICT OF CHELTENHAM TOWNSHIP",
        None,
        float("nan"),
    ]:
        assert not is_district_name(name), name


def test_owner_match_reads_split_names_and_second_owners():
    assert owner_match("SCHOOL DISTRICT OF PHILA", None) == "district"
    assert owner_match("SCHOOL DISTRICT", "OF PHILA") == "district"
    assert owner_match("PHILA CITY SCHOOL", "DISTRICT") == "district"
    assert owner_match("SCHOOL DISTRICT OF PHILA", "WILLIAM FOX JR DIR") == "district"
    assert owner_match("18 S SEVENTH ST ASSOC", "SCHOOL DISTRICT OF PHILA") == "co_owner"
    assert owner_match("CITY OF PHILA", "BOARD OF ED") == "city_for_school"
    assert owner_match("CITY OF PHILA", "LEVERING PUBLIC SCHOOL") == "city_for_school"
    assert owner_match("CITY OF PHILA", float("nan")) is None
    assert owner_match("HIGH TECH HIGH PHILA", "CHARTER SCHOOL") is None


def _row(**kw):
    base = {
        "building_ids": None,
        "n_schools_current": 0,
        "governance_current": None,
        "building_kinds": None,
    }
    return pd.Series({**base, **kw})


def test_parcel_use_labels():
    assert parcel_use(_row()) == "not_in_building_list"
    assert (
        parcel_use(
            _row(
                building_ids="bld_00001",
                n_schools_current=2,
                governance_current="Charter; District",
                building_kinds="school_building",
            )
        )
        == "school_in_use"
    )
    assert (
        parcel_use(
            _row(
                building_ids="bld_00001",
                n_schools_current=1,
                governance_current="Charter",
                building_kinds="school_building",
            )
        )
        == "school_charter_only"
    )
    assert (
        parcel_use(_row(building_ids="bld_00001", building_kinds="annex; field_house"))
        == "support_facility_only"
    )
    assert (
        parcel_use(_row(building_ids="bld_00001", building_kinds="annex; school_building"))
        == "school_building_no_school"
    )


def test_corrections_withhold_and_label():
    df = pd.DataFrame(
        {
            "opa_account": ["000000001", "000000002"],
            "land_area_sf": [207_694_080.0, 5000.0],
            "building_area_sf": [100.0, None],
            "market_value": [1.0, 2.0],
            "year_built": [1920, 1930],
        }
    )
    fixes = pd.DataFrame(
        [
            {
                "correction_id": "c1",
                "opa_account": "000000001",
                "field": "land_area_sf",
                "action": "withhold",
            }
        ]
    )
    out = apply_corrections(df, fixes)
    assert pd.isna(out.loc[0, "land_area_sf"])
    assert out.loc[0, "land_area_sf_status"] == "invalid_in_source"
    assert out.loc[0, "correction_id"] == "c1"
    assert out.loc[1, "land_area_sf_status"] == "reported"
    assert out.loc[1, "building_area_sf_status"] == "not_reported"
    bad = fixes.assign(opa_account="999999999")
    with pytest.raises(ValueError):
        apply_corrections(df, bad)


def test_parcel_build_links_buildings_and_keeps_only_district():
    opa = pd.DataFrame(
        {
            "parcel_number": ["783766600", "123"],
            "location": ["2400 N 57TH ST", "1 MAIN ST"],
            "unit": [None, None],
            "zip_code": ["19131", "19100"],
            "owner_1": ["SCHOOL DISTRICT OF PHILA", "THE PHILADELPHIA SCHOOL"],
            "owner_2": [None, None],
            "category_code_description": ["COMMERCIAL", "COMMERCIAL"],
            "building_code_description_new": ["SCHOOL", "SCHOOL"],
            "zoning": ["SPINS", "RM1"],
            "total_area": [1000.0, 1.0],
            "total_livable_area": [500.0, 1.0],
            "number_stories": [None, None],
            "year_built": [1920, 1900],
            "exterior_condition": [4, 4],
            "interior_condition": [4, 4],
            "market_value": [8_000_000, 1],
            "exempt_land": [1, 1],
            "exempt_building": [1, 1],
            "taxable_land": [0, 0],
            "taxable_building": [0, 0],
            "assessment_date": ["2026-04-29T15:48:15Z"] * 2,
            "sale_date": ["2020-03-15T04:00:00Z"] * 2,
            "sale_price": [1, 1],
            "census_tract": [1, 1],
            "geographic_ward": [4, 4],
            "lat": [40.0, 40.0],
            "lon": [-75.2, -75.2],
        }
    )
    buildings = pd.DataFrame(
        {
            "building_id": ["bld_00001", "bld_00002"],
            "building_kind": ["school_building", "annex"],
            "opa_account": ["783766600", "783766600"],
            "schools_current": ["sch_00001, sch_00002", None],
        }
    )
    profile = pd.DataFrame(
        {"school_id": ["sch_00001", "sch_00002"], "governance": ["District", "Charter"]}
    )
    out = build_district_parcel(
        opa, buildings, profile, "2026-12-16", "city_opa_properties:2026-12-16", pd.DataFrame()
    )
    assert list(out["opa_account"]) == ["783766600"]
    r = out.iloc[0]
    assert r["building_ids"] == "bld_00001; bld_00002"
    assert r["n_buildings"] == 2
    assert r["schools_current"] == "sch_00001; sch_00002"
    assert r["governance_current"] == "Charter; District"
    assert r["parcel_use"] == "school_in_use"
    assert r["assessment_date"] == "2026-04-29"


def test_sales_group_by_document_and_drop_self_transfers():
    rtt = pd.DataFrame(
        {
            "document_id": [1, 1, 2, 3],
            "document_type": ["DEED", "DEED", "DEED MISCELLANEOUS", "DEED"],
            "document_date": ["2014-06-06T00:00:00Z", None, "2013-10-11T00:00:00Z", None],
            "recording_date": ["2014-06-11T00:00:00Z"] * 2 + ["2013-10-11T00:00:00Z", None],
            "display_date": [None] * 4,
            "grantors": ["SCHOOL DISTRICT OF PHILADELPHIA"] * 4,
            "grantees": [
                "MARITIME ACADEMY CHARTER HIGH SCHOOL INC",
                "MARITIME ACADEMY CHARTER HIGH SCHOOL INC",
                "SCHOOL DISTRICT OF PHILADELPHIA",
                "CITY OF PHILADELPHIA",
            ],
            "street_address": [
                "2700 E HUNTINGDON ST",
                "2535 EDGEMONT ST",
                "3116 FRANKFORD AVE",
                "X",
            ],
            "opa_account_num": ["786215600", None, "786145800", None],
            "ward": [None] * 4,
            "total_consideration": [2_100_000, 2_100_000, None, 1],
            "cash_consideration": [None] * 4,
            "fair_market_value": [8_202_000, 8_202_000, None, 0],
            "property_count": [2, 2, 1, 1],
            "discrepancy": [False] * 4,
        }
    )
    buildings = pd.DataFrame({"building_id": ["bld_00009"], "opa_account": ["786215600"]})
    out = build_district_sale(rtt, buildings, "2026-12-16", "city_rtt:2026-12-16")
    assert list(out["document_id"]) == ["1", "3"]  # undated sorts last; doc 2 is dropped
    sale = out.set_index("document_id").loc["1"]
    assert sale["n_address_lines"] == 2
    assert sale["total_consideration"] == 2_100_000
    assert sale["document_date"] == "2014-06-06"
    assert sale["building_ids"] == "bld_00009"
    assert sale["transfer_kind"] == "sale"
    assert out.set_index("document_id").loc["3", "transfer_kind"] == "nominal"


def test_transfer_kinds():
    def k(t, p):
        return transfer_kind(pd.Series({"document_type": t, "total_consideration": p}))

    assert k("DEED", 250_000) == "sale"
    assert k("DEED", 1) == "nominal"
    assert k("DEED", None) == "nominal"
    assert k("DEED OF CONDEMNATION", 10) == "condemnation"
    assert k("DEED MISCELLANEOUS", None) == "other_deed"
