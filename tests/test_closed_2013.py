import pandas as pd
import pytest

from phillyschools.closed_2013 import (
    OUTCOMES,
    build_closed_2013,
    check_ccd,
    city_queries,
    later_deeds,
    load_registry,
)


def test_registry_covers_the_2013_closures():
    reg = load_registry()
    assert len(reg) == 23
    for r in reg.itertuples():
        for a in [x.strip() for x in r.opa_accounts.split(";") if x.strip()]:
            assert len(a) == 9 and a.isdigit()
        if r.district_deed_ids:
            assert r.opa_accounts, "a sold building needs its parcel"
        if not r.opa_accounts:
            assert r.note, "a school with no parcel needs a note saying why"


def test_city_queries_quote_accounts():
    q = city_queries(["783576000", "881619850"])
    assert "parcel_number IN ('783576000', '881619850')" in q["city_opa_properties"]
    assert "count(*)" in q["city_rtt"]


def test_check_ccd_catches_wrong_address():
    reg = pd.DataFrame(
        [{"school_id": "s1", "ncessch": "421899000001", "address_2012": "1901 S 9th St"}]
    )
    ccd = pd.DataFrame([{"ncessch": 421899000001, "street_location": "1901 SOUTH 9TH ST"}])
    check_ccd(reg, ccd)
    ccd.loc[0, "street_location"] = "2000 SOUTH 9TH ST"
    with pytest.raises(ValueError, match="address"):
        check_ccd(reg, ccd)


def test_later_deeds_skip_district_and_self_transfers():
    rtt = pd.DataFrame(
        {
            "document_id": [1, 2, 3, 4],
            "opa_account_num": ["111111111"] * 4,
            "document_type": ["DEED", "DEED", "DEED", "MORTGAGE"],
            "document_date": ["2015-07-09", "2019-01-01", "2025-10-17", "2026-01-01"],
            "grantors": ["SCHOOL DISTRICT OF PHILADELPHIA", "A", "B", "C"],
            "grantees": ["B", "A", "C", "BANK"],
            "total_consideration": [2_000_000, 1, 5_000_000, None],
        }
    )
    d = later_deeds(rtt, ["111111111"], "2015-07-13")
    assert d["document_id"].tolist() == [3]


def _inputs():
    reg = pd.DataFrame(
        [
            {
                "school_id": "sold",
                "closed_name": "Sold School",
                "closed_after_sy": "2013",
                "ncessch": "1",
                "address_2012": "1 A St",
                "opa_accounts": "111111111",
                "district_deed_ids": "10",
                "note": "",
            },
            {
                "school_id": "kept",
                "closed_name": "Kept School",
                "closed_after_sy": "2013",
                "ncessch": "2",
                "address_2012": "2 B St",
                "opa_accounts": "222222222",
                "district_deed_ids": "",
                "note": "",
            },
            {
                "school_id": "none",
                "closed_name": "Leased School",
                "closed_after_sy": "2013",
                "ncessch": "3",
                "address_2012": "3 C St",
                "opa_accounts": "",
                "district_deed_ids": "",
                "note": "no parcel",
            },
        ]
    )
    sales = pd.DataFrame(
        {
            "document_id": [10, 11],
            "document_date": ["2017-05-17", "2017-08-12"],
            "recording_date": ["2017-05-22", "2017-09-15"],
            "grantees": ["BUYER LLC", "BUYER LLC"],
            "addresses": ["1 A ST", "1 A ST"],
            "n_address_lines": [1, 1],
            "total_consideration": [3_000_000.0, 3_000_000.0],
        }
    )
    opa = pd.DataFrame(
        {
            "parcel_number": ["111111111", "222222222"],
            "owner_1": ["BUYER LLC", "SCHOOL DISTRICT OF PHILA"],
            "sale_date": ["2017-08-12T04:00:00Z", "1943-01-01T04:00:00Z"],
            "sale_price": [3_000_000, 0],
            "category_code_description": ["COMMERCIAL", "COMMERCIAL"],
            "building_code_description": ["SCHOOL", "SCHOOL"],
            "market_value": [1_500_000, 4_000_000],
        }
    )
    empty_rtt = pd.DataFrame(
        columns=[
            "document_id",
            "opa_account_num",
            "document_type",
            "document_date",
            "grantors",
            "grantees",
            "total_consideration",
            "n_lines",
        ]
    )
    permits = pd.DataFrame(
        {
            "opa_account_num": ["222222222", "222222222"],
            "permitissuedate": ["2012-01-01", "2020-01-01"],
        }
    )
    violations = pd.DataFrame({"opa_account_num": ["222222222"], "violationstatus": ["OPEN"]})
    building = pd.DataFrame(
        {
            "opa_account": ["222222222"],
            "building_name": ["Kept Building"],
            "schools_current": ["sch_1"],
        }
    )
    return reg, sales, opa, empty_rtt, permits, violations, building


def test_build_outcomes_and_no_resale_for_rerecorded_district_deed():
    reg, sales, opa, rtt, permits, violations, building = _inputs()
    t = build_closed_2013(
        reg, sales, opa, rtt, permits, violations, building, pd.Series({"sch_1": "New"}), "x"
    ).set_index("school_id")
    assert set(t["outcome"]) <= set(OUTCOMES)
    assert t.loc["sold", "outcome"] == "sold"
    # the City's 2017-08-12 sale is the district's own re-recorded deed, not a resale
    assert pd.isna(t.loc["sold", "resale_date"])
    assert t.loc["kept", "outcome"] == "district_owns_school_in_use"
    assert t.loc["kept", "school_names_now"] == "New"
    assert t.loc["kept", "permits_since_closing"] == 1
    assert t.loc["kept", "violations_open"] == 1
    assert t.loc["none", "outcome"] == "no_district_parcel_found"


def test_build_rejects_unknown_deed():
    reg, sales, opa, rtt, permits, violations, building = _inputs()
    reg.loc[0, "district_deed_ids"] = "99"
    with pytest.raises(ValueError, match="deed ids"):
        build_closed_2013(
            reg, sales, opa, rtt, permits, violations, building, pd.Series(dtype=str), "x"
        )
