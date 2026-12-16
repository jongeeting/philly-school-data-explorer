"""The district's Facilities Master Plan (February 2026): one page per school, parsed.

"Accelerating Opportunity: The School District of Philadelphia Facilities Master Plan" ends
with School-Specific Recommendations, one page per district school (218 pages). Each page
gives the school code (ULCS), the facility recommendation (Maintain, Modernize, Co-Locate,
Repurpose, Close, or a combination) with its text, catchment and grade band text, and the
four scores from the district's facilities dashboard:

  School Building score     quality, safety, and functionality of the buildings (percent)
  Program Alignment score   whether the site has spaces for PreK, CTE, PE, special courses,
                            arts, and special education (percent)
  Capacity/Utilization      students enrolled (plus allotted PreK seats) divided by site
                            capacity, from the October 1, 2024 count (percent)
  Neighborhood Vulnerability  1 (very low risk) to 5, from the CDC Social Vulnerability Index
                            and past school closures nearby

The page's boxes come in a different reading order from page to page, so text is placed by
its position: header (top), recommendation texts (left column), scores (right column).
The pages also name the principal and assistant superintendent; those are not extracted.

On the printed pages the text under "Catchment Recommendation" is usually about the grade
band and the text under "Grade Band Change" about the catchment. Both are kept under the
heading they are printed under (`catchment_heading_text`, `grade_band_heading_text`).
"""

import html
import re
import subprocess

import pandas as pd

from . import CORE, RAW, REGISTRY
from .metrics import write_metric_part

PLAN_DIR = RAW / "sdp_facilities_master_plan"
PLAN_PDF = PLAN_DIR / "fpp_master_plan_accelerating_opportunity_2026.pdf"
SOURCE_ID = "sdp_facilities_master_plan:sy2026"
PLAN_SY = 2026  # published February 2026
UTILIZATION_SY = 2025  # October 1 enrollment snapshot for SY2024-25, as each page says

STAFF_LABELS = r"Principal|Superintendent"  # names of employees are never stored
HEADINGS = {"Facility Recommendation", "Catchment Recommendation", "Grade Band Change"}
ACTIONS = {
    "maintain": "maintain",
    "modernize": "modernize",
    "co-locate": "co_locate",
    "repurpose": "repurpose",
    "close": "close",
    "relocate": "relocate",
}
_BLOCK = re.compile(
    r'(?s)<block xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</block>'
)
_WORD = re.compile(r">([^<]*)</word>")
_WORD_AT = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)"[^>]*>([^<]*)</word>')
HEADER_BOTTOM = 140.0
HEADER_SPLIT_X = 230.0  # name and address left of this, the labeled facts right of it
_VALUE = re.compile(r"^(\d+(?:\.\d+)?%|\d|-)$")


def page_blocks(bbox_html: str) -> list[dict]:
    """Per page: text blocks as (x0, y0, x1, y1, text) and header words as (x, y, word).

    The header is read word by word: on some pages a block mixes the school name with the
    facts beside it."""
    pages = []
    for page in re.split(r"<page ", bbox_html)[1:]:
        blocks = []
        for m in _BLOCK.finditer(page):
            text = " ".join(html.unescape(w) for w in _WORD.findall(m.group(5))).strip()
            if text:
                blocks.append((*(float(m.group(i)) for i in range(1, 5)), text))
        words = [
            (float(x), float(y), html.unescape(w))
            for x, y, w in _WORD_AT.findall(page)
            if float(y) < HEADER_BOTTOM and w.strip()
        ]
        pages.append({"blocks": sorted(blocks, key=lambda b: (b[1], b[0])), "words": words})
    return pages


def _lines(words: list[tuple]) -> list[str]:
    """Group words into lines (a new line when y moves more than 5 points), left to right."""
    lines: list[list[tuple]] = []
    for w in sorted(words, key=lambda w: (w[1], w[0])):
        if lines and w[1] - lines[-1][0][1] <= 5:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [" ".join(w[2] for w in sorted(line)) for line in lines]


def parse_header(words: list[tuple]) -> dict:
    """School name, address, and labeled facts. Principal and assistant superintendent
    names are on the page but are not returned."""
    left = _lines([w for w in words if w[0] < HEADER_SPLIT_X])
    info = " ".join(_lines([w for w in words if w[0] >= HEADER_SPLIT_X]))
    first_address = next((i for i, t in enumerate(left) if re.match(r"\d", t)), len(left))
    return {
        "ulcs": _field(info, "School Code"),
        "name_in_plan": " ".join(left[:first_address]) or None,
        "address_in_plan": " ".join(left[first_address:]) or None,
        "current_grades": _field(info, "Current Grades"),
        "network": _field(info, "Network", "City Council District"),
        "council_district": _field(info, "City Council District"),
        "has_prek": _field(info, "Currently has PreK Program") == "1",
    }


def school_pages(pdf=PLAN_PDF) -> dict[int, dict]:
    """Blocks for every page that carries a School Code, keyed by PDF page number."""
    plain = subprocess.run(
        ["pdftotext", "-q", str(pdf), "-"], capture_output=True, text=True, check=True
    ).stdout.split("\f")
    numbers = [i + 1 for i, p in enumerate(plain) if "School Code:" in p]
    if not numbers:
        return {}
    first, last = numbers[0], numbers[-1]
    bbox = subprocess.run(
        ["pdftotext", "-q", "-bbox-layout", "-f", str(first), "-l", str(last), str(pdf), "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    pages = dict(zip(range(first, last + 1), page_blocks(bbox), strict=True))
    return {n: pages[n] for n in numbers}


def _field(text: str, label: str, stop: str | None = None) -> str | None:
    pattern = rf"{label}:\s*(.*?)\s*(?={stop}:|$)" if stop else rf"{label}:\s*(\S+)"
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def actions(recommendation: str | None) -> str | None:
    """'Close, Modernize, + Repurpose' -> 'close; modernize; repurpose'."""
    if not recommendation:
        return None
    found = []
    for part in re.split(r"[,+]", recommendation.lower()):
        word = re.sub(r"\(.*?\)", "", part).strip()
        if word in ACTIONS and ACTIONS[word] not in found:
            found.append(ACTIONS[word])
    return "; ".join(found) or None


def _number(value: str | None) -> float | None:
    if value is None or value == "-":
        return None
    return float(value.rstrip("%"))


def parse_page(page: dict) -> dict:
    blocks = page["blocks"]
    body = [
        b
        for b in blocks
        if HEADER_BOTTOM <= b[1] < 740 and not b[4].startswith("For a more detailed")
    ]

    # Left column: the three headed sections, in page order.
    sections: dict[str, list[str]] = {h: [] for h in HEADINGS}
    current = None
    for b in (b for b in body if b[0] < 300):
        if b[4] in HEADINGS:
            current = b[4]
        elif current:
            sections[current].append(b[4])
    facility = sections["Facility Recommendation"]

    # Right column: four value boxes; the Capacity/Utilization header splits top from bottom.
    right = [b for b in body if b[0] >= 300]
    split = next((b[1] for b in right if b[4].startswith("Capacity/")), 330.0)
    scores: dict[tuple[bool, bool], tuple[str, str | None]] = {}
    for i, b in enumerate(right):
        if not _VALUE.match(b[4]):
            continue
        key = (b[1] > split, b[0] >= 450)  # (bottom row, right box)
        below = [c for c in right[i + 1 :] if (c[0] >= 450) == key[1] and c[1] > b[1]]
        label = below[0][4] if below and below[0][1] - b[1] < 45 else None
        scores.setdefault(key, (b[4], label))

    def score(bottom: bool, right_box: bool) -> tuple[str | None, str | None]:
        return scores.get((bottom, right_box), (None, None))

    bq, bq_r = score(False, False)
    pa, pa_r = score(False, True)
    ut, ut_r = score(True, False)
    nv, nv_r = score(True, True)
    return {
        **parse_header(page["words"]),
        "recommendation": facility[0] if facility else None,
        "actions": actions(facility[0] if facility else None),
        "facility_text": " ".join(facility[1:]) or None,
        "catchment_heading_text": " ".join(sections["Catchment Recommendation"]) or None,
        "grade_band_heading_text": " ".join(sections["Grade Band Change"]) or None,
        "building_quality_pct": _number(bq),
        "building_quality_rating": bq_r if bq != "-" else None,
        "program_alignment_pct": _number(pa),
        "program_alignment_rating": pa_r if pa != "-" else None,
        "utilization_pct": _number(ut),
        "utilization_rating": ut_r if ut != "-" else None,
        "neighborhood_vulnerability": _number(nv),
        "neighborhood_vulnerability_rating": nv_r if nv != "-" else None,
    }


def build_plan_table(pages: dict[int, dict], registry: pd.DataFrame) -> pd.DataFrame:
    rows = [{**parse_page(page), "pdf_page": n} for n, page in pages.items()]
    df = pd.DataFrame(rows)
    if df["ulcs"].isna().any() or df["ulcs"].duplicated().any():
        raise ValueError("facility plan pages without a unique school code")
    text = df.select_dtypes(include=["object", "str"]).astype(str)
    if text.apply(lambda c: c.str.contains(STAFF_LABELS)).any().any():
        raise ValueError("a staff name label leaked into the facility plan table")
    df.insert(0, "school_id", df["ulcs"].map(registry.set_index("ulcs")["school_id"]))
    df["status"] = "reported"
    df["source_id"] = SOURCE_ID
    return df.sort_values("ulcs").reset_index(drop=True)


METRICS = {
    "fpp_building_quality_pct": ("building_quality_pct", PLAN_SY),
    "fpp_program_alignment_pct": ("program_alignment_pct", PLAN_SY),
    "fpp_utilization_pct": ("utilization_pct", UTILIZATION_SY),
    "fpp_neighborhood_vulnerability": ("neighborhood_vulnerability", PLAN_SY),
}


def plan_metrics(plan: pd.DataFrame) -> pd.DataFrame:
    linked = plan.dropna(subset=["school_id"])
    frames = []
    for measure, (column, sy) in METRICS.items():
        frames.append(
            pd.DataFrame(
                {
                    "school_id": linked["school_id"],
                    "sy": sy,
                    "measure_id": measure,
                    "value": linked[column],
                    "status": linked[column].map(
                        lambda v: "reported" if pd.notna(v) else "not_reported"
                    ),
                    "source_id": SOURCE_ID,
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def write_facility_plan() -> dict[str, pd.DataFrame]:
    registry = pd.read_csv(REGISTRY / "school_id_registry.csv", dtype=str)
    plan = build_plan_table(school_pages(), registry)
    plan.to_parquet(CORE / "facility_plan_school.parquet", index=False)
    plan.to_csv(CORE / "facility_plan_school.csv", index=False)
    metrics = plan_metrics(plan)
    write_metric_part("fpp", metrics)
    return {"facility_plan_school": plan, "school_metric__fpp": metrics}
