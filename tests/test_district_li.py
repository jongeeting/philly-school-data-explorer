import pandas as pd
import pytest

from phillyschools.district_li import (
    build_permits,
    build_violations,
    li_queries,
    permit_group,
    violation_group,
)

PARCELS = pd.DataFrame(
    {
        "opa_account": ["881000100"],
        "building_ids": ["bld_00001"],
        "schools_current": ["sch_00001"],
        "parcel_use": ["school_in_use"],
    }
)


def test_permit_groups_match_across_record_systems():
    assert permit_group("BP_ALTER") == permit_group("Building") == "building"
    assert permit_group("EP_ELECTRL") == permit_group("Electrical") == "electrical"
    assert permit_group("ZP_ZON/USE") == permit_group("Zoning") == "zoning"
    assert permit_group("Something New") == "other"
    assert permit_group(float("nan")) == "other"


def test_violation_groups_by_code_prefix():
    assert violation_group("F-901.6/1") == "fire_code"
    assert violation_group("FC-10-1003.3/5") == "fire_code"
    assert violation_group("PM15-302.4") == "property_maintenance"
    assert violation_group("A-301.1/1") == "administrative"
    assert violation_group(None) == "other"
    assert violation_group(float("nan")) == "other"


def test_queries_take_only_account_numbers():
    q = li_queries(["881000100", "882000200"])
    assert "opa_account_num IN ('881000100', '882000200')" in q["city_li_permits"]
    assert q["city_li_violations"].startswith("SELECT violationnumber")
    with pytest.raises(ValueError):
        li_queries(["881000100'; DROP TABLE x; --"])


def test_permits_link_to_parcels_and_normalize():
    raw = pd.DataFrame(
        {
            "permitnumber": ["P1", "P2"],
            "opa_account_num": ["881000100", "881000100"],
            "address": ["1 SCHOOL ST", "1 SCHOOL ST"],
            "permittype": ["BP_ALTER", "Electrical"],
            "permitdescription": ["ALTERATION PERMIT", "ELECTRICAL PERMIT"],
            "typeofwork": [None, "Alterations"],
            "approvedscopeofwork": ["REPLACE  ROOF\n", None],
            "permitissuedate": ["2010-03-01T05:00:00Z", "2025-05-16T04:00:00Z"],
            "permitcompleteddate": [None, None],
            "status": ["COMPLETED", "Issued"],
            "contractorname": ["ROOF CO", None],
            "systemofrecord": ["HANSEN", "ECLIPSE"],
        }
    )
    p = build_permits(raw, PARCELS, "city_li_permits:2026-12-16").set_index("permit_number")
    assert p.loc["P1", "issue_date"] == "2010-03-01"
    assert p.loc["P1", "issue_year"] == 2010
    assert p.loc["P1", "scope_of_work"] == "REPLACE ROOF"
    assert p.loc["P2", "permit_group"] == "electrical"
    assert (p["building_ids"] == "bld_00001").all()


def test_violations_reject_repeated_numbers():
    row = {
        "violationnumber": "V1",
        "casenumber": "C1",
        "opa_account_num": "881000100",
        "address": "1 SCHOOL ST",
        "casecreateddate": "2026-01-02T10:00:00Z",
        "casecompleteddate": None,
        "casetype": "NOTICE OF VIOLATION",
        "casestatus": "IN VIOLATION",
        "caseresponsibility": "FIRE SAFETY INVESTIGATOR",
        "caseprioritydesc": "STANDARD",
        "violationdate": "2026-01-02T05:00:00Z",
        "violationcode": "F-901.6/1",
        "violationcodetitle": "PERIODIC TESTING\n",
        "violationstatus": "OPEN",
        "violationresolutiondate": None,
        "violationresolutioncode": None,
        "systemofrecord": "ECLIPSE",
    }
    v = build_violations(pd.DataFrame([row]), PARCELS, "city_li_violations:2026-12-16")
    assert v.loc[0, "violation_title"] == "PERIODIC TESTING"
    assert v.loc[0, "violation_group"] == "fire_code"
    assert v.loc[0, "violation_year"] == 2026
    with pytest.raises(ValueError, match="repeat"):
        build_violations(pd.DataFrame([row, row]), PARCELS, "x")
