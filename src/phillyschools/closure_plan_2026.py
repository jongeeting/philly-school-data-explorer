"""Fact sheets for the schools in the February 2026 Facilities Master Plan's closures.

The plan recommends closing 17 district schools (Close alone or with Modernize or Repurpose).
registry/closure_plan_2026.csv records, by hand and with the plan page, where each closing
school's students would go: reassigned, merged into another program, absorbed by feeder
schools that add grades, or a catchment reassigned. Two closing schools have no receiving
school named.

This module joins what the repo already holds for those schools and their receiving schools:
enrollment over ten years, the building's seat capacity and how many seats its schools fill,
the plan's four scores, the building's condition and environmental results, and the parcel's
City records (value, zoning, permits, open violations).

Capacity is a building figure (every school in a building carries the same number), so seats
are compared with the enrollment of every school listed in that building now, not one school's.

Outputs:
  core/closure_plan_2026_school   one row per school (closing or receiving)
  docs/closure_plan_2026/         an index and one page per closing school
"""

import pandas as pd

from . import CORE, ROOT

REGISTRY = ROOT / "registry" / "closure_plan_2026.csv"
MARTS = CORE.parent / "marts"
DOCS = ROOT / "docs" / "closure_plan_2026"
LATEST_SY, FIVE_SY, TEN_SY = 2026, 2021, 2016
PERMITS_SINCE = 2015
RULES = {
    "reassigned": "students reassigned",
    "merged_into": "program merges into",
    "feeder_adds_grades": "feeder school adds grades",
    "catchment_reassigned": "catchment reassigned",
    "none_named": "no receiving school named",
}


def load_registry() -> pd.DataFrame:
    reg = pd.read_csv(REGISTRY, dtype=str, keep_default_na=False)
    bad = set(reg["receiving_rule"]) - set(RULES)
    if bad:
        raise ValueError(f"unknown receiving_rule: {sorted(bad)}")
    named = reg["receiving_rule"] != "none_named"
    if (reg.loc[named, "receiving_school_id"] == "").any():
        raise ValueError("a receiving row has no receiving_school_id")
    return reg


def roles(reg: pd.DataFrame) -> pd.DataFrame:
    """One row per school: closing, receiving, or both, with the schools it is tied to."""
    closing = (
        reg.groupby("closing_school_id")["receiving_school_id"]
        .agg(lambda s: "; ".join(sorted({x for x in s if x})))
        .rename("tied_to")
        .reset_index()
        .rename(columns={"closing_school_id": "school_id"})
        .assign(role="closing")
    )
    rec = reg[reg["receiving_school_id"] != ""]
    receiving = (
        rec.groupby("receiving_school_id")
        .agg(
            tied_to=("closing_school_id", lambda s: "; ".join(sorted(set(s)))),
            receiving_rule=("receiving_rule", lambda s: "; ".join(sorted(set(s)))),
        )
        .reset_index()
        .rename(columns={"receiving_school_id": "school_id"})
        .assign(role="receiving")
    )
    both = set(closing["school_id"]) & set(receiving["school_id"])
    if both:
        raise ValueError(f"a school is both closing and receiving: {sorted(both)}")
    return pd.concat([closing, receiving], ignore_index=True)


def building_seats(
    school_building: pd.DataFrame, enrollment: pd.DataFrame, capacity: pd.DataFrame
) -> pd.DataFrame:
    """Per school: its current building, the building's capacity, and the enrollment of every
    school listed there now. seats_unfilled is left blank unless every school there has a count."""
    latest = school_building["valid_to_sy"].max()
    cur = school_building[
        (school_building["role"] == "primary") & (school_building["valid_to_sy"] == latest)
    ][["school_id", "building_id"]]
    cur = cur.merge(enrollment, on="school_id", how="left")
    per_building = cur.groupby("building_id").agg(
        n_schools_in_building=("school_id", "size"),
        building_enrollment=("enrollment", "sum"),
        missing=("enrollment", lambda s: int(s.isna().sum())),
        schools_in_building=("school_id", lambda s: "; ".join(sorted(s))),
    )
    cap = cur[["school_id", "building_id"]].merge(capacity, on="school_id", how="left")
    cap_b = cap.groupby("building_id")["building_capacity"].agg(["min", "max"])
    if (cap_b["min"] != cap_b["max"]).any():
        # Different figures for one building: keep none rather than pick one.
        cap_b.loc[cap_b["min"] != cap_b["max"], "min"] = pd.NA
    per_building["building_capacity"] = cap_b["min"]
    per_building.loc[per_building["missing"] > 0, "building_enrollment"] = pd.NA
    per_building["seats_unfilled"] = (
        per_building["building_capacity"] - per_building["building_enrollment"]
    )
    per_building["building_utilization_pct"] = (
        100 * per_building["building_enrollment"] / per_building["building_capacity"]
    ).round(1)
    out = cur[["school_id", "building_id"]].merge(
        per_building.drop(columns="missing").reset_index(), on="building_id", how="left"
    )
    return out


def build_closure_table(
    reg: pd.DataFrame,
    plan: pd.DataFrame,
    profile: pd.DataFrame,
    school_year: pd.DataFrame,
    school_building: pd.DataFrame,
    building: pd.DataFrame,
    parcel: pd.DataFrame,
    permits: pd.DataFrame,
    violations: pd.DataFrame,
) -> pd.DataFrame:
    df = roles(reg)
    df = df.merge(
        plan[
            [
                "school_id",
                "ulcs",
                "name_in_plan",
                "current_grades",
                "council_district",
                "recommendation",
                "actions",
                "building_quality_pct",
                "building_quality_rating",
                "program_alignment_pct",
                "utilization_pct",
                "utilization_rating",
                "neighborhood_vulnerability",
                "pdf_page",
            ]
        ].rename(columns={"utilization_pct": "plan_utilization_pct"}),
        on="school_id",
        how="left",
    )
    enr = school_year[["school_id", "sy", "enrollment_count"]].dropna(subset=["enrollment_count"])
    for label, sy in (
        ("enrollment", LATEST_SY),
        ("enrollment_5y_ago", FIVE_SY),
        ("enrollment_10y_ago", TEN_SY),
    ):
        e = enr[enr["sy"] == sy][["school_id", "enrollment_count"]].rename(
            columns={"enrollment_count": label}
        )
        df = df.merge(e, on="school_id", how="left")
    latest_enr = enr[enr["sy"] == LATEST_SY][["school_id", "enrollment_count"]].rename(
        columns={"enrollment_count": "enrollment"}
    )
    seats = building_seats(school_building, latest_enr, profile[["school_id", "building_capacity"]])
    df = df.merge(seats, on="school_id", how="left")
    b = building[
        [
            "building_id",
            "building_name",
            "year_built",
            "opa_account",
            "fca_fci_pct",
            "fca_report_sy",
            "asbestos_items",
            "asbestos_items_damaged",
            "asbestos_report_sy",
            "water_outlets_tested",
            "water_outlets_above_action",
            "water_sample_sy",
            "lead_components_tested",
            "lead_components_positive",
            "lead_positive_damaged",
            "lead_survey_sy",
        ]
    ]
    df = df.merge(b, on="building_id", how="left")
    p = parcel[["opa_account", "market_value", "land_area_sf", "zoning", "parcel_use"]]
    df = df.merge(p, on="opa_account", how="left")
    recent = permits[permits["issue_year"] >= PERMITS_SINCE]
    pc = recent.groupby("opa_account").agg(
        permits_since_2015=("permit_number", "size"), last_permit_date=("issue_date", "max")
    )
    vo = (
        violations[violations["violation_status"].str.upper().eq("OPEN")]
        .groupby("opa_account")
        .size()
        .rename("violations_open")
    )
    df = df.merge(pc, on="opa_account", how="left").merge(vo, on="opa_account", how="left")
    has_parcel = df["market_value"].notna()
    for c in ("permits_since_2015", "violations_open"):
        df[c] = df[c].where(~has_parcel, df[c].fillna(0)).astype("Int64")
    df["enrollment_sy"] = LATEST_SY
    df["source_ids"] = (
        "sdp_facilities_master_plan:sy2026; sdp_enrollment; sdp_catchment_retention; "
        "city_opa_properties; city_li_permits; city_li_violations; building mart"
    )
    df["role_order"] = df["role"].map({"closing": 0, "receiving": 1})
    return (
        df.sort_values(["role_order", "name_in_plan"])
        .drop(columns="role_order")
        .reset_index(drop=True)
    )


# --- pages -------------------------------------------------------------------------------


def _n(v, digits=0) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"{v:,.{digits}f}"


def _t(v) -> str:
    return v if isinstance(v, str) and v else "–"


def _parcel(r) -> str:
    if not isinstance(r["opa_account"], str):
        return "– (no parcel matched)"
    if pd.isna(r["market_value"]):
        return f"{r['opa_account']} (not a district-owned parcel in City records)"
    return f"{r['opa_account']}, zoned {_t(r['zoning'])}"


def _yr(v) -> str:
    return "–" if v is None or pd.isna(v) else str(int(v))


def _pct(v) -> str:
    return "–" if v is None or pd.isna(v) else f"{v:,.1f}%"


def _money(v) -> str:
    return "–" if v is None or pd.isna(v) else f"${v / 1e6:,.1f}M"


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-").replace("--", "-")


def _row(r) -> str:
    return (
        f"| {r['name_in_plan']} | {_t(r['current_grades'])} | {_n(r['enrollment_10y_ago'])} | "
        f"{_n(r['enrollment_5y_ago'])} | {_n(r['enrollment'])} | {_n(r['building_capacity'])} | "
        f"{_n(r['building_enrollment'])} | {_n(r['seats_unfilled'])} | "
        f"{_n(r['plan_utilization_pct'], 1)} | {_n(r['building_quality_pct'], 1)} "
        f"({_t(r['building_quality_rating'])}) |"
    )


TABLE_HEAD = (
    f"| School | Grades | Enrolled {TEN_SY - 1}-{str(TEN_SY)[2:]} | Enrolled {FIVE_SY - 1}-{str(FIVE_SY)[2:]} "
    f"| Enrolled {LATEST_SY - 1}-{str(LATEST_SY)[2:]} | Building seats | Enrolled in building "
    "| Seats unfilled | Plan utilization % | Plan building score % |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"
)


def school_page(
    closing: pd.Series, receivers: pd.DataFrame, reg_rows: pd.DataFrame, plan_text: str
) -> str:
    rules = "; ".join(sorted({RULES[r] for r in reg_rows["receiving_rule"]}))
    lines = [
        f"# {closing['name_in_plan']}",
        "",
        (
            f"The February 2026 Facilities Master Plan recommends **{closing['recommendation']}** "
            f"(plan page {int(closing['pdf_page'])}). Receiving schools: {rules}."
        ),
        "",
        "## What the plan says",
        "",
        f"> {plan_text}",
        "",
        "## Enrollment, seats and the plan's scores",
        "",
        TABLE_HEAD,
        _row(closing),
        *[_row(r) for _, r in receivers.iterrows()],
        "",
        (
            "Seats are the district's building capacity for 2025-26; enrolled in building adds every "
            "school listed in that building now. A dash means the figure is not in the data."
        ),
        "",
        "## The building",
        "",
        "| Measure | Value | Year |",
        "| --- | --- | --- |",
        f"| Building | {_t(closing['building_name'])} ({_t(closing['building_id'])}) | built {_yr(closing['year_built'])} |",
        f"| Facility condition index (repair cost / replacement value) | {_pct(closing['fca_fci_pct'])} | {_yr(closing['fca_report_sy'])} |",
        f"| Asbestos items (damaged) | {_n(closing['asbestos_items'])} ({_n(closing['asbestos_items_damaged'])}) | {_yr(closing['asbestos_report_sy'])} |",
        f"| Water outlets above 10 ppb lead (of tested) | {_n(closing['water_outlets_above_action'])} of {_n(closing['water_outlets_tested'])} | {_yr(closing['water_sample_sy'])} |",
        f"| Lead paint components positive (of tested) | {_n(closing['lead_components_positive'])} of {_n(closing['lead_components_tested'])} | {_yr(closing['lead_survey_sy'])} |",
        f"| Parcel (OPA account) | {_parcel(closing)} | 2026 |",
        f"| City market value (an assessment, not a price) | {_money(closing['market_value'])} | 2026 |",
        f"| City permits since {PERMITS_SINCE} (latest) | {_n(closing['permits_since_2015'])} ({_t(closing['last_permit_date'])}) | 2026 |",
        f"| Open City code violations | {_n(closing['violations_open'])} | 2026 |",
        "",
        "## Sources",
        "",
        (
            "Plan: School District of Philadelphia, Facilities Master Plan (February 2026), "
            "core/facility_plan_school. Enrollment: district October 1 counts (marts/school_year). "
            "Seats: building_capacity (district catchment retention file). Building results: "
            "marts/building. Parcel, permits, violations: City of Philadelphia (OPA and L&I), "
            "core/district_parcel*. Receiving schools: registry/closure_plan_2026.csv, read from the plan."
        ),
        "",
    ]
    return "\n".join(lines)


def index_page(table: pd.DataFrame) -> str:
    closing = table[table["role"] == "closing"]
    lines = [
        "# The 2026 closure recommendations, school by school",
        "",
        (
            f"The February 2026 Facilities Master Plan recommends closing {len(closing)} district schools. "
            "Each page below sets the closing school beside the schools its students would go to, "
            "with enrollment, building seats, the plan's scores, the building's condition and "
            "environmental results, and the City's records for its parcel. These are facts for "
            "comparison, not a ranking. The plan is a recommendation that depends on funding and "
            "Board votes."
        ),
        "",
        (
            "Generated by `uv run psd build-closure-plan-2026`; the table behind it is "
            "`core/closure_plan_2026_school`."
        ),
        "",
        "| School | Recommendation | Enrolled 2025-26 | Building seats | Enrolled in building | Receiving schools |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in closing.iterrows():
        n_rec = len([x for x in (r["tied_to"] or "").split("; ") if x])
        lines.append(
            f"| [{r['name_in_plan']}]({_slug(r['name_in_plan'])}.md) | {r['recommendation']} | "
            f"{_n(r['enrollment'])} | {_n(r['building_capacity'])} | {_n(r['building_enrollment'])} | "
            f"{n_rec or 'none named'} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        (
            "- Seats are the district's 2025-26 building capacity. The plan's utilization uses the "
            "October 1, 2024 count and counts PreK seats, so the two can differ."
        ),
        (
            "- Condition assessments were posted for 76 sites only, so most buildings show no "
            "facility condition index."
        ),
        "- Receiving schools are read from the plan's text by hand; check the plan page cited.",
        "",
    ]
    return "\n".join(lines)


def write_closure_plan() -> pd.DataFrame:
    reg = load_registry()
    plan = pd.read_parquet(CORE / "facility_plan_school.parquet")
    table = build_closure_table(
        reg,
        plan,
        pd.read_parquet(MARTS / "school_profile.parquet"),
        pd.read_parquet(
            MARTS / "school_year.parquet", columns=["school_id", "sy", "enrollment_count"]
        ),
        pd.read_parquet(CORE / "school_building.parquet"),
        pd.read_parquet(MARTS / "building.parquet"),
        pd.read_parquet(CORE / "district_parcel.parquet"),
        pd.read_parquet(CORE / "district_parcel_permit.parquet"),
        pd.read_parquet(CORE / "district_parcel_violation.parquet"),
    )
    table.to_parquet(CORE / "closure_plan_2026_school.parquet", index=False)
    table.to_csv(CORE / "closure_plan_2026_school.csv", index=False)
    DOCS.mkdir(parents=True, exist_ok=True)
    for old in DOCS.glob("*.md"):
        old.unlink()
    (DOCS / "README.md").write_text(index_page(table))
    text = plan.set_index("school_id")["facility_text"]
    by_id = table.set_index("school_id")
    for _, c in table[table["role"] == "closing"].iterrows():
        rows = reg[reg["closing_school_id"] == c["school_id"]]
        rec_ids = [x for x in rows["receiving_school_id"] if x]
        receivers = by_id.loc[rec_ids].reset_index() if rec_ids else table.iloc[0:0]
        page = school_page(c, receivers, rows, text.get(c["school_id"], ""))
        (DOCS / f"{_slug(c['name_in_plan'])}.md").write_text(page)
    return table
