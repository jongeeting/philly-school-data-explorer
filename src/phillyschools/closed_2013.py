"""What became of the buildings of the 23 schools the district closed in June 2013.

registry/closures_2013_final.csv lists the schools. The district's own school lists before
2018 carry no addresses, so each school's 2012-13 address and point come from the federal
school directory (NCES Common Core of Data, through the Urban Institute's Education Data
Portal). registry/closed_2013_buildings.csv then records, by hand, the City parcel(s) for
each building and the district's deed(s) for any sale (document ids from
core/district_property_sale), with a note wherever the choice needed judgment.

For those parcels the City's open data (Carto SQL API) gives the owner and use today
(`opa_properties_public`), every deed since 2013 (`rtt_summary`), and permits and code
violations (`permits`, `violations`). The district's current use comes from the building
mart (which school, if any, the district lists in the building now).

Each answer is archived untouched in raw/ with its SQL beside it.

Outputs (core/):
  closed_2013_building   one row per closed school
  docs/closed_2013_buildings.md
"""

import hashlib
import json
from datetime import UTC, datetime

import pandas as pd
import requests

from . import CORE, RAW, ROOT, USER_AGENT
from .district_li import PERMIT_KEY, VIOLATION_KEY, li_queries
from .district_property import _archive, _latest, _query, _rows, _snapshot
from .fetch import append_download

REGISTRY = ROOT / "registry" / "closed_2013_buildings.csv"
DOC = ROOT / "docs" / "closed_2013_buildings.md"
MARTS = CORE.parent / "marts"
CCD_KEY = "urban_ccd_directory"
CCD_URL = "https://educationdata.urban.org/api/v1/schools/ccd/directory/2012/"
CCD_LEAID = "4218990"  # Philadelphia City SD
OPA_KEY, RTT_KEY = "city_opa_properties", "city_rtt"
STEM = "closed_2013"
CLOSED_ON = "2013-07-01"
OUTCOMES = {
    "sold": "sold by the district",
    "district_owns_school_in_use": "district still owns; a district school is listed there now",
    "district_owns_no_school_listed": "district still owns; no school is listed there now",
    "no_district_parcel_found": "no district-owned parcel found",
}


def load_registry() -> pd.DataFrame:
    reg = pd.read_csv(REGISTRY, dtype=str, keep_default_na=False)
    closed = pd.read_csv(ROOT / "registry" / "closures_2013_final.csv", dtype=str)
    if set(reg["school_id"]) != set(closed["school_id"]):
        raise ValueError("closed_2013_buildings.csv must list exactly the 2013 closures")
    return reg


def accounts(reg: pd.DataFrame) -> list[str]:
    return sorted({a for s in reg["opa_accounts"] for a in _split(s)})


def _split(s: str) -> list[str]:
    return [x.strip() for x in (s or "").split(";") if x.strip()]


def city_queries(accts: list[str]) -> dict[str, str]:
    where = "IN (" + ", ".join(f"'{a}'" for a in accts) + ")"
    opa = (
        "SELECT parcel_number, location, owner_1, owner_2, category_code_description, "
        "building_code_description, market_value, sale_date, sale_price, total_livable_area, "
        f"zoning FROM opa_properties_public WHERE parcel_number {where} ORDER BY parcel_number"
    )
    rtt = (
        "SELECT d.document_id, d.opa_account_num, d.document_type, d.document_date, "
        "d.recording_date, d.grantors, d.grantees, d.total_consideration, d.street_address, "
        "(SELECT count(*) FROM rtt_summary r WHERE r.document_id = d.document_id) AS n_lines "
        f"FROM rtt_summary d WHERE d.opa_account_num {where} AND d.document_date >= '2013-01-01' "
        "ORDER BY d.opa_account_num, d.document_date"
    )
    return {OPA_KEY: opa, RTT_KEY: rtt, **li_queries(accts)}


def _archive_ccd() -> None:
    now = datetime.now(UTC)
    resp = requests.get(
        CCD_URL, params={"leaid": CCD_LEAID}, timeout=300, headers={"User-Agent": USER_AGENT}
    )
    resp.raise_for_status()
    body = resp.content
    folder = RAW / CCD_KEY
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"philadelphia_2012_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_bytes(body)
    append_download(
        {
            "source_key": CCD_KEY,
            "url": f"{CCD_URL}?leaid={CCD_LEAID}",
            "local_path": str(path.relative_to(RAW.parent)),
            "retrieved_at_utc": now.isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
            "etag": "",
            "last_modified": "",
        }
    )


def fetch_closed_2013() -> None:
    _archive_ccd()
    for key, sql in city_queries(accounts(load_registry())).items():
        _archive(key, RAW / key, STEM, sql, _query(sql))


# --- build -------------------------------------------------------------------------------


def _day(v) -> str | None:
    return v[:10] if isinstance(v, str) and v else None


def check_ccd(reg: pd.DataFrame, ccd: pd.DataFrame) -> None:
    """The hand-entered address must be the directory's, school by school."""
    c = ccd.assign(ncessch=ccd["ncessch"].astype(str)).set_index("ncessch")
    for r in reg.itertuples():
        if r.ncessch not in c.index:
            raise ValueError(f"{r.school_id}: ncessch {r.ncessch} not in the 2012 directory")
        got = str(c.loc[r.ncessch, "street_location"]).upper().split()[0]
        if got != r.address_2012.upper().split()[0]:
            raise ValueError(f"{r.school_id}: address {r.address_2012} != directory {got}")


def later_deeds(rtt: pd.DataFrame, accts: list[str], after: str | None) -> pd.DataFrame:
    """Deeds on these parcels after the district's sale, between other parties."""
    d = rtt[rtt["opa_account_num"].astype(str).isin(accts)].copy()
    d = d[d["document_type"].str.upper().eq("DEED")]
    d = d[~d["grantors"].fillna("").str.contains("SCHOOL DISTRICT", case=False)]
    d = d[d["grantors"].fillna("") != d["grantees"].fillna("")]
    d["date"] = d["document_date"].map(_day)
    if after:
        d = d[d["date"] > after]
    return d.drop_duplicates("document_id").sort_values("date")


def build_closed_2013(
    reg: pd.DataFrame,
    sales: pd.DataFrame,
    opa: pd.DataFrame,
    rtt: pd.DataFrame,
    permits: pd.DataFrame,
    violations: pd.DataFrame,
    building: pd.DataFrame,
    names: pd.Series,
    source_id: str,
) -> pd.DataFrame:
    sales = sales.assign(document_id=sales["document_id"].astype(str)).set_index("document_id")
    opa = opa.assign(parcel_number=opa["parcel_number"].astype(str)).set_index("parcel_number")
    permits = permits.assign(acct=permits["opa_account_num"].astype(str).str.zfill(9))
    violations = violations.assign(acct=violations["opa_account_num"].astype(str).str.zfill(9))
    bld = building.dropna(subset=["opa_account"]).set_index("opa_account")
    rows = []
    for r in reg.itertuples():
        accts = _split(r.opa_accounts)
        deeds = _split(r.district_deed_ids)
        missing = [d for d in deeds if d not in sales.index]
        if missing:
            raise ValueError(f"{r.school_id}: deed ids not in district_property_sale: {missing}")
        sold = sales.loc[deeds] if deeds else sales.iloc[0:0]
        first = accts[0] if accts else None
        o = opa.loc[first] if first in opa.index else None
        in_bld = bld.loc[[a for a in accts if a in bld.index]]
        if in_bld["schools_current"].notna().any():
            in_bld = in_bld[in_bld["schools_current"].notna()]
        schools = sorted(
            {
                s.strip()
                for v in in_bld.get("schools_current", [])
                if isinstance(v, str)
                for s in v.split(",")
            }
        )
        owner_district = o is not None and "SCHOOL DIST" in str(o["owner_1"]).upper()
        if not accts:
            outcome = "no_district_parcel_found"
        elif deeds:
            outcome = "sold"
        elif owner_district and schools:
            outcome = "district_owns_school_in_use"
        elif owner_district:
            outcome = "district_owns_no_school_listed"
        else:
            raise ValueError(f"{r.school_id}: not district-owned and no district deed recorded")
        sale_day = _day(sold["recording_date"].min()) if len(sold) else None
        # Every district deed on the same addresses (re-recorded or corrective deeds too), so
        # a later City sale date that is one of them is not counted as a resale.
        addrs = {a for v in sold["addresses"].dropna() for a in v.split("; ")}
        same = sales[
            sales["addresses"].fillna("").map(lambda v, a=addrs: bool(a & set(v.split("; "))))
        ]
        district_days = {_day(d) for c in ("document_date", "recording_date") for d in same[c]}
        later = later_deeds(rtt, accts, sale_day)
        last = later.iloc[-1] if len(later) else None
        resale = (None, None)
        if o is not None and sale_day:
            day = _day(o["sale_date"])
            if day and day > sale_day and day not in district_days:
                resale = (day, o["sale_price"])
        p = permits[permits["acct"].isin(accts)]
        p = p[p["permitissuedate"].fillna("") >= CLOSED_ON]
        v = violations[violations["acct"].isin(accts)]
        mv = opa.loc[[a for a in accts if a in opa.index], "market_value"]
        rows.append(
            {
                "school_id": r.school_id,
                "closed_name": r.closed_name,
                "closed_after_sy": int(r.closed_after_sy),
                "ncessch": r.ncessch,
                "address_2012": r.address_2012,
                "opa_accounts": r.opa_accounts or None,
                "outcome": outcome,
                "district_deed_ids": r.district_deed_ids or None,
                "district_sale_recorded": sale_day,
                "district_sale_grantee": "; ".join(sorted(set(sold["grantees"].dropna()))) or None,
                "district_sale_consideration": sold["total_consideration"].sum()
                if len(sold)
                else None,
                "district_sale_n_parcels": int(sold["n_address_lines"].sum())
                if len(sold)
                else None,
                "later_deeds": len(later) if accts else None,
                "last_deed_date": last["date"] if last is not None else None,
                "last_deed_grantee": last["grantees"] if last is not None else None,
                "last_deed_consideration": last["total_consideration"]
                if last is not None
                else None,
                "last_deed_n_lines": int(last["n_lines"]) if last is not None else None,
                "owner_now": o["owner_1"] if o is not None else None,
                "resale_date": resale[0],
                "resale_price": resale[1],
                "opa_category_now": o["category_code_description"] if o is not None else None,
                "building_description_now": o["building_code_description"]
                if o is not None
                else None,
                "market_value_now": mv.sum() if len(mv) else None,
                "district_building_name": "; ".join(sorted(set(in_bld["building_name"]))) or None,
                "schools_listed_now": "; ".join(schools) or None,
                "school_names_now": "; ".join(names.get(s, s) for s in schools) or None,
                "permits_since_closing": len(p) if accts else None,
                "last_permit_date": _day(p["permitissuedate"].max()) if len(p) else None,
                "violations_open": int(v["violationstatus"].fillna("").str.upper().eq("OPEN").sum())
                if accts
                else None,
                "note": r.note or None,
                "source_id": source_id,
            }
        )
    out = pd.DataFrame(rows)
    bad = set(out["outcome"]) - set(OUTCOMES)
    if bad:
        raise ValueError(f"unknown outcome {bad}")
    return out


# --- page --------------------------------------------------------------------------------


def _money(v) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"${v / 1e6:,.2f}M" if v >= 1e6 else f"${v:,.0f}"


def _t(v) -> str:
    return v if isinstance(v, str) and v else "–"


def page(t: pd.DataFrame, snapshot: str) -> str:
    counts = t["outcome"].value_counts()
    lines = [
        "# The buildings of the schools closed in 2013",
        "",
        (
            f"The district closed {len(t)} schools in June 2013. This page records what each "
            f"building is now, from City property, deed, permit and violation records fetched "
            f"{snapshot}. It reports owners, prices and uses as recorded; it does not judge them."
        ),
        "",
        *[f"- {OUTCOMES[k].capitalize()}: {counts.get(k, 0)}" for k in OUTCOMES],
        "",
        (
            "Generated by `uv run psd build-closed-2013`; the table behind it is "
            "`core/closed_2013_building`, and the parcel and deed choices are in "
            "`registry/closed_2013_buildings.csv`."
        ),
        "",
        "## Sold",
        "",
        (
            "| School | 2012-13 address | Sale recorded | Buyer | Price in deed | Later transfer (City) | "
            "Owner now | City use now | School there now (district list) |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for _, r in t[t["outcome"] == "sold"].sort_values("district_sale_recorded").iterrows():
        price = _money(r["district_sale_consideration"])
        if pd.notna(r["district_sale_n_parcels"]) and r["district_sale_n_parcels"] > 1:
            price += f" ({int(r['district_sale_n_parcels'])} parcels)"
        later = "–"
        if isinstance(r["resale_date"], str):
            later = f"{r['resale_date']}, {_money(r['resale_price'])}"
        lines.append(
            f"| {r['closed_name']} | {r['address_2012']} | {r['district_sale_recorded']} | "
            f"{_t(r['district_sale_grantee'])} | {price} | {later} | {_t(r['owner_now'])} | "
            f"{_t(r['building_description_now'])} | {_t(r['school_names_now'])} |"
        )
    lines += [
        "",
        "## Still owned by the district",
        "",
        (
            "| School | 2012-13 address | Building now | School there now (district list) | "
            "Permits since closing | Open violations |"
        ),
        "| --- | --- | --- | --- | --- | --- |",
    ]
    kept = t[t["outcome"].str.startswith("district_owns")].sort_values("closed_name")
    for _, r in kept.iterrows():
        lines.append(
            f"| {r['closed_name']} | {r['address_2012']} | {_t(r['district_building_name'])} | "
            f"{r['school_names_now'] if isinstance(r['school_names_now'], str) else 'none listed'} | "
            f"{int(r['permits_since_closing'])} | {int(r['violations_open'])} |"
        )
    lines += ["", "## Notes", ""]
    for _, r in t[t["note"].notna()].sort_values("closed_name").iterrows():
        lines.append(f"- **{r['closed_name']}.** {r['note']}")
    lines += [
        "",
        "## Limits",
        "",
        (
            "- The price is the consideration written in the deed. A deed covering several "
            "parcels states one price for all of them, and a later deed may cover a larger campus "
            "(the Wilson building's 2025 deed was part of a university campus sale)."
        ),
        (
            "- Later transfer is the latest sale the City's assessment records after the "
            "district's deed; it can be a transfer between related parties (Drexel's 2019 "
            "entries are $1)."
        ),
        (
            "- City use is the assessor's building description, which can lag a change of use. "
            '"No school listed" means the district\'s latest school list puts no school in the '
            "building; it does not say whether the building is empty."
        ),
        (
            "- Addresses come from the federal directory for 2012-13; parcels were matched to them "
            "by hand. Check the registry note where one is given."
        ),
        "",
        (
            "Sources: NCES Common Core of Data 2012-13 via the Urban Institute Education Data "
            "Portal; City of Philadelphia OPA assessments, Department of Records real estate "
            "transfers, and L&I permits and violations; district building list (marts/building)."
        ),
        "",
    ]
    return "\n".join(lines)


def write_closed_2013() -> pd.DataFrame:
    reg = load_registry()
    ccd_path = max((RAW / CCD_KEY).glob("philadelphia_2012_*.json"))
    check_ccd(reg, pd.DataFrame(json.loads(ccd_path.read_bytes())["results"]))
    paths = {k: _latest(RAW / k, STEM) for k in (OPA_KEY, RTT_KEY, PERMIT_KEY, VIOLATION_KEY)}
    snap = _snapshot(paths[OPA_KEY])
    profile = pd.read_parquet(
        MARTS / "school_profile.parquet", columns=["school_id", "current_name"]
    )
    t = build_closed_2013(
        reg,
        pd.read_parquet(CORE / "district_property_sale.parquet"),
        _rows(paths[OPA_KEY]),
        _rows(paths[RTT_KEY]),
        _rows(paths[PERMIT_KEY]),
        _rows(paths[VIOLATION_KEY]),
        pd.read_parquet(MARTS / "building.parquet"),
        profile.set_index("school_id")["current_name"],
        f"{CCD_KEY}:2012; {OPA_KEY}:{snap}; {RTT_KEY}:{snap}; {PERMIT_KEY}:{snap}; "
        f"{VIOLATION_KEY}:{snap}; district_property_sale",
    )
    t.to_parquet(CORE / "closed_2013_building.parquet", index=False)
    t.to_csv(CORE / "closed_2013_building.csv", index=False)
    DOC.write_text(page(t, snap))
    return t
