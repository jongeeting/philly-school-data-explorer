import pandas as pd
import pytest

from phillyschools.closure_plan_2026 import RULES, building_seats, load_registry, roles


def test_registry_is_complete_and_valid():
    reg = load_registry()
    closing = set(reg["closing_school_id"])
    assert len(closing) == 17
    assert set(reg["receiving_rule"]) <= set(RULES)
    # every closing school either names receivers or says it names none, never both
    for _, g in reg.groupby("closing_school_id"):
        none = g["receiving_rule"] == "none_named"
        assert none.all() or not none.any()
    assert reg["plan_page"].str.fullmatch(r"\d+").all()
    # grades are recorded only where the plan states them (Penn Treaty)
    assert set(reg.loc[reg["grades_moving"] != "", "closing_ulcs"]) == {"5160"}


def test_roles_one_row_per_school():
    reg = pd.DataFrame(
        {
            "closing_school_id": ["a", "a", "b", "c"],
            "receiving_school_id": ["x", "y", "x", ""],
            "receiving_rule": ["reassigned", "reassigned", "merged_into", "none_named"],
        }
    )
    r = roles(reg).set_index("school_id")
    assert r.loc["a", "role"] == "closing" and r.loc["a", "tied_to"] == "x; y"
    assert r.loc["x", "role"] == "receiving" and r.loc["x", "tied_to"] == "a; b"
    assert r.loc["x", "receiving_rule"] == "merged_into; reassigned"
    assert r.loc["c", "tied_to"] == ""
    bad = pd.DataFrame(
        {
            "closing_school_id": ["a", "b"],
            "receiving_school_id": ["b", "z"],
            "receiving_rule": ["reassigned", "reassigned"],
        }
    )
    with pytest.raises(ValueError, match="both closing and receiving"):
        roles(bad)


def _sb(rows):
    return pd.DataFrame(
        [
            {"school_id": s, "building_id": b, "role": "primary", "valid_to_sy": 2027}
            for s, b in rows
        ]
    )


def test_seats_add_every_school_in_a_shared_building():
    sb = _sb([("s1", "b1"), ("s2", "b1"), ("s3", "b2")])
    enr = pd.DataFrame({"school_id": ["s1", "s2", "s3"], "enrollment": [140, 122, 300]})
    cap = pd.DataFrame({"school_id": ["s1", "s2", "s3"], "building_capacity": [693, 693, 400]})
    out = building_seats(sb, enr, cap).set_index("school_id")
    assert out.loc["s1", "building_enrollment"] == 262
    assert out.loc["s1", "seats_unfilled"] == 693 - 262
    assert out.loc["s1", "building_utilization_pct"] == 37.8
    assert out.loc["s3", "n_schools_in_building"] == 1


def test_seats_blank_when_a_count_is_missing_or_capacity_disagrees():
    sb = _sb([("s1", "b1"), ("s2", "b1"), ("s3", "b2"), ("s4", "b2")])
    enr = pd.DataFrame({"school_id": ["s1", "s3", "s4"], "enrollment": [140, 100, 100]})
    cap = pd.DataFrame(
        {"school_id": ["s1", "s2", "s3", "s4"], "building_capacity": [693, 693, 577, 587]}
    )
    out = building_seats(sb, enr, cap).set_index("school_id")
    assert pd.isna(out.loc["s1", "seats_unfilled"])  # s2 has no count
    assert pd.isna(out.loc["s3", "building_capacity"])  # two figures for one building
