import pandas as pd
import pytest

from phillyschools.facility_plan import (
    actions,
    build_plan_table,
    page_blocks,
    parse_header,
    parse_page,
    plan_metrics,
)


def _words(*lines):
    """(x, y, text) for each word of each (x, y, text) line."""
    out = []
    for x, y, text in lines:
        for i, w in enumerate(text.split()):
            out.append((x + 10 * i, y, w))
    return out


HEADER = _words(
    (48, 29, "Sadie T.M. Alexander"),
    (239, 29, "Current"),
    (278, 33, "Grades: K-08"),
    (239, 45, "Principal: Some Person"),
    (239, 56, "Assistant Superintendent: Another Person"),
    (48, 50, "UPenn Partnership"),
    (239, 68, "Network: Network 1"),
    (48, 70, "School"),
    (239, 79, "City Council District: 3"),
    (48, 91, "4209 Spruce St"),
    (48, 105, "Philadelphia, PA 19104"),
    (239, 91, "Currently has PreK Program: 0"),
    (239, 102, "School Code: 1280"),
)


def test_header_split_by_position_and_no_staff_names():
    h = parse_header(HEADER)
    assert h["name_in_plan"] == "Sadie T.M. Alexander UPenn Partnership School"
    assert h["address_in_plan"] == "4209 Spruce St Philadelphia, PA 19104"
    assert h["current_grades"] == "K-08"
    assert h["network"] == "Network 1"
    assert h["council_district"] == "3"
    assert h["has_prek"] is False
    assert h["ulcs"] == "1280"
    assert "Person" not in " ".join(str(v) for v in h.values())


def test_actions_normalize_combinations():
    assert actions("Close, Modernize, + Repurpose") == "close; modernize; repurpose"
    assert actions("Co-Locate + Modernize") == "co_locate; modernize"
    assert actions("Maintain (future relocation)") == "maintain"
    assert actions("Relocate + Modernize") == "relocate; modernize"
    assert actions(None) is None


def _page(utilization="130.52%"):
    blocks = [
        (48, 150, 193, 160, "Facility Recommendation"),
        (340, 154, 431, 165, "School Building"),
        (23, 173, 82, 185, "Modernize"),
        (23, 187, 292, 230, "Modernization projects include restroom renovations."),
        (48, 375, 214, 385, "Catchment Recommendation"),
        (23, 399, 285, 420, "Starting in SY2027-28, this school will become a K-4 school."),
        (48, 456, 163, 466, "Grade Band Change"),
        (23, 480, 293, 495, "Currently, there is no recommendation to review this catchment."),
        (459, 154, 533, 175, "Program Alignment"),
        (315, 192, 370, 210, "47.11%"),
        (459, 192, 514, 210, "56.67%"),
        (315, 220, 338, 230, "Poor"),
        (459, 220, 477, 230, "Fair"),
        (315, 241, 443, 290, "Measures the overall quality, safety, and functionality"),
        (315, 337, 409, 360, "Capacity/ Utilization Score"),
        (459, 337, 566, 360, "Neighborhood Vulnerability"),
        (315, 375, 379, 393, utilization),
        (459, 375, 468, 393, "3"),
        (315, 403, 423, 413, "Severely Overcrowded" if utilization != "-" else "-"),
        (459, 403, 527, 413, "Moderate Risk"),
        (55, 525, 557, 545, "For a more detailed overview of this school's recommendation"),
        (527, 756, 540, 765, "131"),
    ]
    return {"blocks": sorted(blocks, key=lambda b: (b[1], b[0])), "words": HEADER}


def test_page_scores_and_sections_by_position():
    r = parse_page(_page())
    assert r["recommendation"] == "Modernize"
    assert r["actions"] == "modernize"
    assert r["facility_text"].startswith("Modernization projects")
    assert r["catchment_heading_text"].startswith("Starting in SY2027-28")
    assert r["grade_band_heading_text"].startswith("Currently, there is no")
    assert r["building_quality_pct"] == 47.11
    assert r["building_quality_rating"] == "Poor"
    assert r["program_alignment_pct"] == 56.67
    assert r["program_alignment_rating"] == "Fair"
    assert r["utilization_pct"] == 130.52
    assert r["utilization_rating"] == "Severely Overcrowded"
    assert r["neighborhood_vulnerability"] == 3
    assert r["neighborhood_vulnerability_rating"] == "Moderate Risk"


def test_dash_is_not_reported():
    plan = build_plan_table(
        {283: _page("-")},
        pd.DataFrame({"school_id": ["sch_00011"], "ulcs": ["1280"]}),
    )
    assert pd.isna(plan.loc[0, "utilization_pct"])
    assert pd.isna(plan.loc[0, "utilization_rating"])
    m = plan_metrics(plan).set_index("measure_id")
    assert m.loc["fpp_utilization_pct", "status"] == "not_reported"
    assert m.loc["fpp_utilization_pct", "sy"] == 2025
    assert m.loc["fpp_building_quality_pct", "status"] == "reported"
    assert m.loc["fpp_building_quality_pct", "sy"] == 2026


def test_staff_names_never_reach_the_table():
    page = _page()
    page["blocks"] = [
        b if b[4] != "Modernize" else (*b[:4], "Principal: Some Person") for b in page["blocks"]
    ]
    with pytest.raises(ValueError, match="staff"):
        build_plan_table({131: page}, pd.DataFrame({"school_id": ["s"], "ulcs": ["1280"]}))


def test_page_blocks_reads_bbox_html():
    bbox = (
        '<doc><page width="612" height="792">'
        '<flow><block xMin="48" yMin="35" xMax="183" yMax="60">'
        '<line xMin="48" yMin="35" xMax="183" yMax="60">'
        '<word xMin="48" yMin="35" xMax="90" yMax="60">Abram</word>'
        '<word xMin="95" yMin="35" xMax="120" yMax="60">S.</word>'
        "</line></block></flow></page></doc>"
    )
    [page] = page_blocks(bbox)
    assert page["blocks"][0][4] == "Abram S."
    assert [w[2] for w in page["words"]] == ["Abram", "S."]
