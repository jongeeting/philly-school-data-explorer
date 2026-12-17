"""Property the School District of Philadelphia owns, and property it has sold, from City data.

Two City of Philadelphia open datasets, queried through the City's Carto SQL API:

  city_opa_properties  OPA property assessments (`opa_properties_public`): one record per
                       OPA account with owner, location, land and building area, zoning,
                       building type, and the certified market value.
  city_rtt             Real estate transfers (`rtt_summary`): recorded deeds and other
                       documents, one row per property line in a document.

The queries are broad (any owner or grantor name that mentions a school or board of
education) and each answer is archived untouched in raw/ with its SQL beside it. Which names
mean the School District is decided here, in Python, so it can be tested and reviewed:
the City's records spell the district a dozen ways ("SCHOOL DISTRICT OF PHILA", "SCHOOL
DIST OF PHILA", "SCHOOL DISTRICT" + "OF PHILA", "PHILA CITY SCHOOL" + "DISTRICT", ...), and a
few City-owned parcels name a school or the Board of Education as second owner.

Outputs (core/):
  district_parcel           one row per OPA account whose owner is the district
  district_property_sale    one row per recorded deed document with the district as grantor

A parcel is linked to buildings by OPA account (core/building.opa_account). A campus can be
several parcels and a parcel several buildings; parcels with no building link are land, lots,
garages, offices, or buildings this project has not listed. `parcel_use` is derived from the
link and from which schools are in the linked buildings now; it is not the City's or the
district's own label.
"""

import hashlib
import json
import re
from datetime import UTC, datetime

import pandas as pd
import requests

from . import CORE, RAW, ROOT, USER_AGENT
from .fetch import append_download

CARTO = "https://phl.carto.com/api/v2/sql"
OPA_KEY = "city_opa_properties"
RTT_KEY = "city_rtt"
OPA_DIR = RAW / OPA_KEY
RTT_DIR = RAW / RTT_KEY
MARTS = CORE.parent / "marts"

OPA_FIELDS = [
    "parcel_number",
    "location",
    "unit",
    "zip_code",
    "owner_1",
    "owner_2",
    "mailing_care_of",
    "category_code_description",
    "building_code_description_new",
    "zoning",
    "total_area",
    "total_livable_area",
    "number_stories",
    "year_built",
    "exterior_condition",
    "interior_condition",
    "market_value",
    "exempt_land",
    "exempt_building",
    "taxable_land",
    "taxable_building",
    "assessment_date",
    "sale_date",
    "sale_price",
    "census_tract",
    "geographic_ward",
]
# Broad on purpose: the district test below narrows it.
OPA_QUERY = (
    "SELECT "
    + ", ".join(OPA_FIELDS)
    + ", ST_Y(the_geom) AS lat, ST_X(the_geom) AS lon FROM opa_properties_public "
    "WHERE (owner_1 || ' ' || coalesce(owner_2, '')) ~* '(school|sch dist|board of)' "
    "ORDER BY parcel_number"
)
RTT_FIELDS = [
    "document_id",
    "document_type",
    "document_date",
    "recording_date",
    "display_date",
    "grantors",
    "grantees",
    "street_address",
    "opa_account_num",
    "ward",
    "total_consideration",
    "cash_consideration",
    "fair_market_value",
    "property_count",
    "discrepancy",
]
RTT_QUERY = (
    "SELECT "
    + ", ".join(RTT_FIELDS)
    + " FROM rtt_summary WHERE grantors ~* '(school|sch dist|board of)' "
    "ORDER BY document_id, street_address"
)

# A name means the district when it names the district itself or the Board of Education.
_DISTRICT = re.compile(
    r"\bSCH(OOL)?\s+DIST(RICT)?\b"  # SCHOOL DISTRICT, SCHOOL DIST, SCH DIST
    r"|\bCITY\s+SCHOOL\s+DISTRICT\b"
    r"|\bBOARD\s+OF\s+(PUBLIC\s+)?ED(UCATION)?\b",
    re.IGNORECASE,
)
# ...but not another state's or county's district.
_OTHER_DISTRICT = re.compile(r"SCHOOL\s+DISTRICT\s+OF\s+(?!PHILA|PENN)\w", re.IGNORECASE)


def is_district_name(name: str | None) -> bool:
    """True when an owner, grantor, or grantee name means the School District of Philadelphia."""
    if not name or not isinstance(name, str):
        return False
    s = re.sub(r"\s+", " ", name.upper()).strip()
    return bool(_DISTRICT.search(s)) and not _OTHER_DISTRICT.search(s)


def owner_match(owner_1: str | None, owner_2: str | None) -> str | None:
    """How a property record names the district as owner, or None if it does not.

    district      owner_1 (or owner_1 + owner_2 read together) is the district
    co_owner      owner_1 is someone else and owner_2 is the district
    city_for_school  owner_1 is the City and owner_2 names the Board of Education or a public
                  school (older deeds title school land to the City)
    """
    o1, o2 = (str(o).strip() if isinstance(o, str) else "" for o in (owner_1, owner_2))
    if is_district_name(o1) or (is_district_name(f"{o1} {o2}") and not is_district_name(o2)):
        return "district"
    if re.match(r"CITY OF PHILA", o1, re.IGNORECASE) and (
        is_district_name(o2) or re.search(r"PUBLIC SCHOOL", o2, re.IGNORECASE)
    ):
        return "city_for_school"
    if is_district_name(o2):
        return "co_owner"
    return None


def _split_names(names: str | None) -> list[str]:
    return [n.strip() for n in (names or "").split(";") if n.strip()]


def district_in(names: str | None) -> bool:
    return any(is_district_name(n) for n in _split_names(names))


# --- fetch -------------------------------------------------------------------------------


def _query(sql: str) -> bytes:
    resp = requests.get(CARTO, params={"q": sql}, timeout=300, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    body = resp.content
    if "error" in json.loads(body):
        raise RuntimeError(f"Carto error: {body[:300]!r}")
    return body


def _archive(source_key: str, folder, stem: str, sql: str, body: bytes) -> None:
    now = datetime.now(UTC)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stem}_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_bytes(body)
    path.with_suffix(".sql").write_text(sql + "\n")
    append_download(
        {
            "source_key": source_key,
            "url": CARTO,
            "local_path": str(path.relative_to(RAW.parent)),
            "retrieved_at_utc": now.isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
            "etag": "",
            "last_modified": "",
        }
    )


def fetch_district_property() -> None:
    """Archive today's answers to both queries."""
    _archive(OPA_KEY, OPA_DIR, "school_owners", OPA_QUERY, _query(OPA_QUERY))
    _archive(RTT_KEY, RTT_DIR, "school_grantors", RTT_QUERY, _query(RTT_QUERY))


def _latest(folder, stem: str):
    paths = sorted(folder.glob(f"{stem}_*.json"))
    if not paths:
        raise FileNotFoundError(f"no {stem} snapshot in {folder}; run psd fetch-district-property")
    return paths[-1]


def _rows(path) -> pd.DataFrame:
    return pd.DataFrame(json.loads(path.read_bytes())["rows"])


def _snapshot(path) -> str:
    stamp = path.stem.rsplit("_", 1)[1]
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"


# --- build -------------------------------------------------------------------------------


def _join(values) -> str | None:
    vals = sorted({v for v in values if isinstance(v, str) and v})
    return "; ".join(vals) if vals else None


def _building_links(buildings: pd.DataFrame, profile: pd.DataFrame) -> pd.DataFrame:
    """Per OPA account: linked building ids, kinds, current schools, their governance, and
    the facilities plan actions for those schools (when profile has a plan_actions column)."""
    gov = profile.set_index("school_id")["governance"].to_dict()
    plan = (
        profile.dropna(subset=["plan_actions"]).set_index("school_id")["plan_actions"].to_dict()
        if "plan_actions" in profile
        else {}
    )
    b = buildings.dropna(subset=["opa_account"]).copy()
    b["schools"] = (
        b["schools_current"]
        .fillna("")
        .map(lambda s: [x.strip() for x in s.split(",") if x.strip()])
    )
    rows = []
    for opa, g in b.groupby("opa_account"):
        schools = sorted({s for lst in g["schools"] for s in lst})
        rows.append(
            {
                "opa_account": opa,
                "building_ids": _join(g["building_id"]),
                "n_buildings": len(g),
                "building_kinds": _join(g["building_kind"]),
                "schools_current": _join(schools),
                "n_schools_current": len(schools),
                "governance_current": _join(gov.get(s) for s in schools),
                "plan_actions": _join(
                    a for s in schools for a in (plan.get(s) or "").split("; ") if a
                ),
            }
        )
    return pd.DataFrame(rows)


SUPPORT_KINDS = {
    "field_house",
    "annex",
    "little_school_house",
    "garage_or_barn",
    "office_or_center",
    "farm_or_outdoor",
    "pool",
}


def parcel_use(row) -> str:
    """What the linked buildings say about the parcel now (derived, not the City's label).

    school_in_use                a district (or district and charter) school is there now
    school_charter_only          only charter schools are there now
    school_building_no_school    a school building with no school listed there now
    support_facility_only        only field houses, annexes, garages, offices, and the like
    not_in_building_list         no building in this project's list is on the parcel
    """
    if not isinstance(row["building_ids"], str):
        return "not_in_building_list"
    if row["n_schools_current"] > 0:
        return "school_charter_only" if row["governance_current"] == "Charter" else "school_in_use"
    kinds = set((row["building_kinds"] or "").split("; "))
    return "support_facility_only" if kinds <= SUPPORT_KINDS else "school_building_no_school"


CORRECTIONS = ROOT / "corrections" / "district_parcel.csv"
CORRECTABLE = {"land_area_sf", "building_area_sf", "market_value", "year_built"}


def apply_corrections(df: pd.DataFrame, corrections: pd.DataFrame | None = None) -> pd.DataFrame:
    """Withhold values the City publishes in error; the field's *_status says so."""
    if corrections is None:
        corrections = (
            pd.read_csv(CORRECTIONS, dtype=str) if CORRECTIONS.exists() else pd.DataFrame()
        )
    out = df.copy()
    for field in sorted(CORRECTABLE):
        out[f"{field}_status"] = out[field].map(
            lambda v: "reported" if pd.notna(v) else "not_reported"
        )
    out["correction_id"] = None
    for c in corrections.itertuples():
        if c.action != "withhold" or c.field not in CORRECTABLE:
            raise ValueError(f"unsupported district_parcel correction {c.correction_id}")
        hit = out["opa_account"] == c.opa_account
        if not hit.any():
            raise ValueError(f"correction {c.correction_id} matches no district parcel")
        out.loc[hit, c.field] = None
        out.loc[hit, f"{c.field}_status"] = "invalid_in_source"
        out.loc[hit, "correction_id"] = c.correction_id
    return out


def build_district_parcel(
    opa: pd.DataFrame,
    buildings: pd.DataFrame,
    profile: pd.DataFrame,
    snapshot: str,
    source_id: str,
    corrections: pd.DataFrame | None = None,
) -> pd.DataFrame:
    df = opa.copy()
    df["owner_match"] = [owner_match(a, b) for a, b in zip(df["owner_1"], df["owner_2"])]
    df = df[df["owner_match"].notna()].rename(
        columns={
            "parcel_number": "opa_account",
            "category_code_description": "opa_category",
            "building_code_description_new": "building_type",
            "total_area": "land_area_sf",
            "total_livable_area": "building_area_sf",
            "geographic_ward": "ward",
        }
    )
    df["opa_account"] = df["opa_account"].astype(str).str.zfill(9)
    for c in ("assessment_date", "sale_date"):
        df[c] = df[c].str[:10]
    links = _building_links(buildings, profile)
    df = df.merge(links, on="opa_account", how="left")
    df["n_buildings"] = df["n_buildings"].fillna(0).astype(int)
    df["n_schools_current"] = df["n_schools_current"].fillna(0).astype(int)
    df["parcel_use"] = df.apply(parcel_use, axis=1)
    df = apply_corrections(df, corrections)
    df["snapshot_date"] = snapshot
    df["status"] = "reported"
    df["source_id"] = source_id
    if df["opa_account"].duplicated().any():
        raise ValueError("duplicate OPA accounts in district_parcel")
    cols = [
        "opa_account",
        "location",
        "unit",
        "zip_code",
        "owner_1",
        "owner_2",
        "owner_match",
        "opa_category",
        "building_type",
        "zoning",
        "land_area_sf",
        "land_area_sf_status",
        "building_area_sf",
        "building_area_sf_status",
        "number_stories",
        "year_built",
        "year_built_status",
        "exterior_condition",
        "interior_condition",
        "market_value",
        "market_value_status",
        "exempt_land",
        "exempt_building",
        "taxable_land",
        "taxable_building",
        "assessment_date",
        "sale_date",
        "sale_price",
        "census_tract",
        "ward",
        "lat",
        "lon",
        "building_ids",
        "n_buildings",
        "building_kinds",
        "schools_current",
        "n_schools_current",
        "governance_current",
        "plan_actions",
        "parcel_use",
        "snapshot_date",
        "status",
        "correction_id",
        "source_id",
    ]
    return df[cols].sort_values("opa_account").reset_index(drop=True)


def transfer_kind(row) -> str:
    """sale: a DEED with a price over $1; nominal: a DEED for $1 or no stated price;
    condemnation: a deed of condemnation; other_deed: miscellaneous deeds (easements to
    utilities, corrections, confirmations), which are usually not sales."""
    kind = str(row["document_type"]).upper()
    if "CONDEMNATION" in kind:
        return "condemnation"
    if kind != "DEED":
        return "other_deed"
    price = row["total_consideration"]
    return "sale" if pd.notna(price) and price > 1 else "nominal"


def _first_date(values: pd.Series) -> str | None:
    dates = sorted(v[:10] for v in values if isinstance(v, str) and v)
    return dates[0] if dates else None


def build_district_sale(
    rtt: pd.DataFrame, buildings: pd.DataFrame, snapshot: str, source_id: str
) -> pd.DataFrame:
    """One row per deed document where the district is a grantor and not also a grantee."""
    df = rtt.copy()
    df = df[df["document_type"].str.contains("DEED", case=False, na=False)]
    df = df[df["grantors"].map(district_in) & ~df["grantees"].map(district_in)]
    opa_to_bldg = (
        buildings.dropna(subset=["opa_account"]).groupby("opa_account")["building_id"].apply(_join)
    )
    rows = []
    for doc, g in df.groupby("document_id"):
        accounts = sorted({str(a).zfill(9) for a in g["opa_account_num"].dropna() if a})
        rows.append(
            {
                "document_id": str(doc),
                "document_type": g["document_type"].iloc[0],
                "document_date": _first_date(g["document_date"]),
                "recording_date": _first_date(g["recording_date"]),
                "grantors": g["grantors"].iloc[0],
                "grantees": g["grantees"].iloc[0],
                "addresses": _join(g["street_address"]),
                "n_address_lines": g["street_address"].nunique(),
                "opa_accounts": _join(accounts),
                # Consideration and value are per document; the City repeats them on each line.
                "total_consideration": g["total_consideration"].max(),
                "fair_market_value": g["fair_market_value"].max(),
                "building_ids": _join(opa_to_bldg.get(a) for a in accounts),
            }
        )
    out = pd.DataFrame(rows)
    out["transfer_kind"] = out.apply(transfer_kind, axis=1)
    out["snapshot_date"] = snapshot
    out["status"] = "reported"
    out["source_id"] = source_id
    return out.sort_values(["recording_date", "document_id"]).reset_index(drop=True)


def write_district_property() -> dict[str, pd.DataFrame]:
    opa_path, rtt_path = _latest(OPA_DIR, "school_owners"), _latest(RTT_DIR, "school_grantors")
    buildings = pd.read_parquet(MARTS / "building.parquet")
    profile = pd.read_parquet(MARTS / "school_profile.parquet", columns=["school_id", "governance"])
    plan_path = CORE / "facility_plan_school.parquet"
    if plan_path.exists():  # built by psd build-facility-plan
        plan = pd.read_parquet(plan_path, columns=["school_id", "actions"])
        profile = profile.merge(
            plan.rename(columns={"actions": "plan_actions"}), on="school_id", how="left"
        )
    parcel = build_district_parcel(
        _rows(opa_path), buildings, profile, _snapshot(opa_path), f"{OPA_KEY}:{_snapshot(opa_path)}"
    )
    sale = build_district_sale(
        _rows(rtt_path), buildings, _snapshot(rtt_path), f"{RTT_KEY}:{_snapshot(rtt_path)}"
    )
    for name, df in (("district_parcel", parcel), ("district_property_sale", sale)):
        df.to_parquet(CORE / f"{name}.parquet", index=False)
        df.to_csv(CORE / f"{name}.csv", index=False)
    return {"district_parcel": parcel, "district_property_sale": sale}
