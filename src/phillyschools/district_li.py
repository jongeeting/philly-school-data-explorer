"""City permits and code violations on property the School District owns.

Two City of Philadelphia open datasets from the Department of Licenses and Inspections (L&I),
queried through the City's Carto SQL API for the OPA accounts in core/district_parcel:

  city_li_permits     building, electrical, plumbing, mechanical, fire suppression, zoning,
                      demolition and other permits (`permits`), 2007 on: one row per permit
  city_li_violations  code violations from inspections (`violations`), 2007 on: one row per
                      violation, grouped by case

Each answer is archived untouched in raw/ with its SQL (and so the account list) beside it.
The account list is the district's parcels at the time of the fetch, so a record can predate
the district's ownership of a parcel it bought, and parcels the district has sold are not
covered. The City changed record systems (Hansen to Eclipse), so the same kind of permit is
spelled two ways; `permit_group` and `violation_group` are derived here so both read alike.

Outputs (core/):
  district_parcel_permit     one row per permit (permit_number)
  district_parcel_violation  one row per violation (violation_number)
"""

import json
import re

import pandas as pd

from . import CORE, RAW
from .district_property import _archive, _latest, _query, _rows, _snapshot

PERMIT_KEY = "city_li_permits"
VIOLATION_KEY = "city_li_violations"
PERMIT_DIR = RAW / PERMIT_KEY
VIOLATION_DIR = RAW / VIOLATION_KEY
STEM = "district_parcels"

PERMIT_FIELDS = [
    "permitnumber",
    "opa_account_num",
    "address",
    "permittype",
    "permitdescription",
    "typeofwork",
    "approvedscopeofwork",
    "permitissuedate",
    "permitcompleteddate",
    "status",
    "contractorname",
    "systemofrecord",
]
VIOLATION_FIELDS = [
    "violationnumber",
    "casenumber",
    "opa_account_num",
    "address",
    "casecreateddate",
    "casecompleteddate",
    "casetype",
    "casestatus",
    "caseresponsibility",
    "caseprioritydesc",
    "violationdate",
    "violationcode",
    "violationcodetitle",
    "violationstatus",
    "violationresolutiondate",
    "violationresolutioncode",
    "systemofrecord",
]

# Hansen code or Eclipse name -> one group for both systems.
PERMIT_GROUPS = {
    "electrical": {"EP_ELECTRL", "Electrical"},
    "plumbing": {"PP_PLUMBNG", "Plumbing"},
    "mechanical": {"BP_MECH", "Mechanical"},
    "fire_suppression": {"BP_FIRESUP", "Fire Suppression"},
    "building": {
        "BP_ALTER",
        "BP_NEWCNST",
        "BP_ADDITON",
        "Building",
        "General",
        "General Permit Minor",
    },
    "demolition": {"BP_DEMO", "Demolition"},
    "zoning": {"ZP_ZON/USE", "ZP_ZONING", "ZP_USE", "ZP_ADMIN", "Zoning"},
    "site_utility": {"Site / Utility Permit"},
    "sign": {"BP_SIGN"},
    "operations": {"OPS PERMIT", "Operations"},
    "administrative": {"BP_ADMINST", "Administrative", "L_FFORM"},
}
_PERMIT_GROUP = {name: group for group, names in PERMIT_GROUPS.items() for name in names}

# Violation code prefix -> which code was cited.
_VIOLATION_GROUPS = [
    (re.compile(r"^FC?-"), "fire_code"),
    (re.compile(r"^PM(15)?-"), "property_maintenance"),
    (re.compile(r"^A-"), "administrative"),
    (re.compile(r"^B-"), "building_code"),
    (re.compile(r"^CP-"), "clip"),
]


def permit_group(permit_type: str | None) -> str:
    """The same kind of permit across the City's old (Hansen) and new (Eclipse) systems."""
    t = permit_type.strip() if isinstance(permit_type, str) else ""
    return _PERMIT_GROUP.get(t, "other")


def violation_group(code: str | None) -> str:
    """Which code a violation cites, from its code prefix (F/FC fire, PM property maintenance)."""
    c = code.strip().upper() if isinstance(code, str) else ""
    for pattern, group in _VIOLATION_GROUPS:
        if pattern.match(c):
            return group
    return "other"


# --- fetch -------------------------------------------------------------------------------


def _accounts() -> list[str]:
    parcels = pd.read_parquet(CORE / "district_parcel.parquet", columns=["opa_account"])
    return sorted(parcels["opa_account"].astype(str).unique())


def li_queries(accounts: list[str]) -> dict[str, str]:
    if not accounts or not all(re.fullmatch(r"\d{9}", a) for a in accounts):
        raise ValueError("OPA accounts must be 9-digit strings")
    where = "opa_account_num IN (" + ", ".join(f"'{a}'" for a in accounts) + ")"
    return {
        PERMIT_KEY: f"SELECT {', '.join(PERMIT_FIELDS)} FROM permits WHERE {where} "
        "ORDER BY permitnumber",
        VIOLATION_KEY: f"SELECT {', '.join(VIOLATION_FIELDS)} FROM violations WHERE {where} "
        "ORDER BY violationnumber",
    }


def fetch_district_li() -> None:
    """Archive today's permits and violations for the district's parcels."""
    q = li_queries(_accounts())
    _archive(PERMIT_KEY, PERMIT_DIR, STEM, q[PERMIT_KEY], _query(q[PERMIT_KEY]))
    _archive(VIOLATION_KEY, VIOLATION_DIR, STEM, q[VIOLATION_KEY], _query(q[VIOLATION_KEY]))


# --- build -------------------------------------------------------------------------------

PARCEL_CONTEXT = ["opa_account", "building_ids", "schools_current", "parcel_use"]


def _day(s: pd.Series) -> pd.Series:
    return s.where(s.notna(), None).map(lambda v: v[:10] if isinstance(v, str) else None)


def _text(s: pd.Series) -> pd.Series:
    return s.map(lambda v: re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else v)


def _with_parcel(df: pd.DataFrame, parcels: pd.DataFrame) -> pd.DataFrame:
    df["opa_account"] = df["opa_account"].astype(str).str.zfill(9)
    return df.merge(parcels[PARCEL_CONTEXT], on="opa_account", how="left")


def build_permits(raw: pd.DataFrame, parcels: pd.DataFrame, source_id: str) -> pd.DataFrame:
    df = raw.rename(
        columns={
            "permitnumber": "permit_number",
            "opa_account_num": "opa_account",
            "permittype": "permit_type",
            "permitdescription": "permit_description",
            "typeofwork": "type_of_work",
            "approvedscopeofwork": "scope_of_work",
            "permitissuedate": "issue_date",
            "permitcompleteddate": "completed_date",
            "status": "permit_status",
            "contractorname": "contractor",
            "systemofrecord": "system_of_record",
        }
    ).copy()
    if df["permit_number"].duplicated().any():
        raise ValueError("permit numbers repeat in the City's answer")
    for c in ("issue_date", "completed_date"):
        df[c] = _day(df[c])
    for c in ("scope_of_work", "permit_description", "contractor"):
        df[c] = _text(df[c])
    df["permit_group"] = df["permit_type"].map(permit_group)
    df["issue_year"] = pd.to_numeric(df["issue_date"].str[:4], errors="coerce").astype("Int64")
    df = _with_parcel(df, parcels)
    df["source_id"] = source_id
    cols = [
        "permit_number",
        "opa_account",
        "address",
        "issue_date",
        "issue_year",
        "permit_group",
        "permit_type",
        "permit_description",
        "type_of_work",
        "scope_of_work",
        "permit_status",
        "completed_date",
        "contractor",
        "system_of_record",
        *PARCEL_CONTEXT[1:],
        "source_id",
    ]
    return (
        df[cols].sort_values(["opa_account", "issue_date", "permit_number"]).reset_index(drop=True)
    )


def build_violations(raw: pd.DataFrame, parcels: pd.DataFrame, source_id: str) -> pd.DataFrame:
    df = raw.rename(
        columns={
            "violationnumber": "violation_number",
            "casenumber": "case_number",
            "opa_account_num": "opa_account",
            "casecreateddate": "case_created_date",
            "casecompleteddate": "case_completed_date",
            "casetype": "case_type",
            "casestatus": "case_status",
            "caseresponsibility": "case_responsibility",
            "caseprioritydesc": "case_priority",
            "violationdate": "violation_date",
            "violationcode": "violation_code",
            "violationcodetitle": "violation_title",
            "violationstatus": "violation_status",
            "violationresolutiondate": "resolution_date",
            "violationresolutioncode": "resolution_code",
            "systemofrecord": "system_of_record",
        }
    ).copy()
    if df["violation_number"].duplicated().any():
        raise ValueError("violation numbers repeat in the City's answer")
    for c in ("case_created_date", "case_completed_date", "violation_date", "resolution_date"):
        df[c] = _day(df[c])
    df["violation_title"] = _text(df["violation_title"])
    df["violation_group"] = df["violation_code"].map(violation_group)
    df["violation_year"] = pd.to_numeric(df["violation_date"].str[:4], errors="coerce").astype(
        "Int64"
    )
    df = _with_parcel(df, parcels)
    df["source_id"] = source_id
    cols = [
        "violation_number",
        "case_number",
        "opa_account",
        "address",
        "violation_date",
        "violation_year",
        "violation_group",
        "violation_code",
        "violation_title",
        "violation_status",
        "resolution_date",
        "resolution_code",
        "case_type",
        "case_status",
        "case_responsibility",
        "case_priority",
        "case_created_date",
        "case_completed_date",
        "system_of_record",
        *PARCEL_CONTEXT[1:],
        "source_id",
    ]
    return (
        df[cols]
        .sort_values(["opa_account", "violation_date", "violation_number"])
        .reset_index(drop=True)
    )


def write_district_li() -> dict[str, pd.DataFrame]:
    parcels = pd.read_parquet(CORE / "district_parcel.parquet")
    p_path, v_path = _latest(PERMIT_DIR, STEM), _latest(VIOLATION_DIR, STEM)
    out = {
        "district_parcel_permit": build_permits(
            _rows(p_path), parcels, f"{PERMIT_KEY}:{_snapshot(p_path)}"
        ),
        "district_parcel_violation": build_violations(
            _rows(v_path), parcels, f"{VIOLATION_KEY}:{_snapshot(v_path)}"
        ),
    }
    for name, df in out.items():
        df.to_parquet(CORE / f"{name}.parquet", index=False)
        df.to_csv(CORE / f"{name}.csv", index=False)
    return out


def summary(t: dict[str, pd.DataFrame]) -> str:
    p, v = t["district_parcel_permit"], t["district_parcel_violation"]
    return json.dumps(
        {
            "permits": len(p),
            "permit_parcels": int(p["opa_account"].nunique()),
            "violations": len(v),
            "violation_parcels": int(v["opa_account"].nunique()),
            "unlinked_permits": int(p["parcel_use"].isna().sum()),
        }
    )
