"""app/package.py — the ONE place the Mordecai data root is resolved.

Structural inheritance (a sibling-site defect, 2026-07-28): that site resolved its
data root in TWO modules, so every page returned HTTP 200 while the site served
nothing. The remedy is that there is only ONE ``os.environ`` read for the data
root anywhere under ``app/`` — this one. ``tests/test_structure.py`` fails the
build if a second appears.

The default is the CONTAINER MOUNT PATH, never a workstation path — a workspace
absolute path in shipped code is a P10/P11 FAIL-severity leak, and a wrong
default is exactly how ERW-2 stayed invisible.

MORDECAI MANIFEST SHAPE (Anu Framework v12.2 web package, Mordecai_Web_v1.0.0 —
read from the package, not assumed)
---------------------------------------------------------------------------
* chopped trees are ``chopped/``, ``chopped_parquet/``, ``chopped_xlsx/``,
  each holding one SUBDIR per series (``chopped/D800/D800.csv``);
* the grouping axis is the registry CATEGORY (``by_category`` with the 9
  shipped category keys; ``by_category_registered`` also lists the 3 categories
  that registered series but shipped none) — there is no panel taxonomy;
* ``counts`` carries ``series_shipped`` (65) as the published-series measure:
  76 publish:true minus 11 honest measured blockers, which ``known_gaps``
  names one by one with the registry's own reason;
* series records carry ``category``, ``commodity``, ``geography``,
  ``frequency``, ``units``, ``chart_mode`` (single|grouped), ``group_column``,
  ``value_column`` and the three per-series relpaths;
* ``coverage`` is calendar endpoints re-measured from the files (1866→2026)
  with the package's own liveness note.
"""
from __future__ import annotations

import csv
import json
import os
import re
from functools import lru_cache
from pathlib import Path

#: The environment variable every deployment sets. Named once, read once.
#: docker-compose.yml sets it to the container mount target; a workstation
#: test run points it at the local package before importing the app.
ENV_VAR = "MORDECAI_DATA_DIR"

#: Container mount point, matching docker-compose.yml's volume target.
DEFAULT = "/data/Mordecai_Web_v1.0.0"

PKG = Path(os.environ.get(ENV_VAR, DEFAULT))

CHOPPED = PKG / "chopped"
CHOPPED_PARQUET = PKG / "chopped_parquet"
CHOPPED_XLSX = PKG / "chopped_xlsx"
MANIFEST = PKG / "WEB_MANIFEST.json"
DICTIONARY = PKG / "data_dictionary.csv"
PROVENANCE = PKG / "PROVENANCE.csv"
TERMS = PKG / "TERMS.md"
LLMS_TXT = PKG / "llms.txt"
CITATION = PKG / "CITATION.cff"
BUNDLES = PKG / "bundles"

#: Empty shape returned when the package is not mounted. It has the SAME KEYS
#: as a real manifest so a template can never silently render a blank number
#: as if it were a real one — every count is 0 and `available` is False.
EMPTY_META: dict = {
    "available": False,
    "counts": {
        "series_registered": 0, "series_publish_true": 0, "series_publish_false": 0,
        "series_shipped": 0, "chopped_csv": 0, "chopped_parquet": 0,
        "chopped_xlsx": 0, "xlsx_skipped_over_limit": 0, "series_with_data": 0,
        "series_chartable": 0, "known_gaps_total": 0,
        "known_gaps_publish_true": 0, "known_gaps_publish_false": 0,
        "categories_registered": 0, "categories_shipped": 0,
        "observations_total": 0, "data_dictionary_rows": 0,
    },
    "by_category": {},
    "by_category_registered": {},
    "coverage": {"first_observation": None, "last_real_observation": None,
                 "_liveness_note": None},
    "sources": [],
    "series": [],
    "by_id": {},
    "formats": [],
    "bundles": {},
    "known_gaps": [],
    "validators": {},
    "proxy_honesty": {},
    "generated_at": None,
}

#: The 9 shipped registry categories in SITE_SPEC in-scope order, each with its
#: public display name and the original authority a reader must defer to
#: (SITE_SPEC per-site source registry). Series counts NEVER come from here —
#: they come from the manifest's own ``by_category`` block.
CATEGORY_INFO: dict[str, dict] = {
    "nass_crops": {
        "display": "US Crop Production & Yields",
        "blurb": "Acreage, production and yield for corn, cotton, hay, rice, "
                 "soybeans and wheat — the national series back to 1866.",
        "authority": "USDA NASS QuickStats",
    },
    "nass_livestock": {
        "display": "US Livestock",
        "blurb": "National livestock inventories and production from the same "
                 "NASS survey machinery as the crop series.",
        "authority": "USDA NASS QuickStats",
    },
    "fao_production": {
        "display": "World Agricultural Production",
        "blurb": "Country-level yields and production for the major food crops, "
                 "plus land use, fertilizers and food supply.",
        "authority": "FAO (FAOSTAT)",
    },
    "fao_trade": {
        "blurb": "World agricultural trade — exports and imports by country.",
        "display": "World Agricultural Trade (FAOSTAT)",
        "authority": "FAO (FAOSTAT)",
    },
    "ers_farm_income": {
        "display": "US Farm Income",
        "blurb": "National and state farm income and wealth statistics, "
                 "including the most recent forecast vintage.",
        "authority": "USDA ERS",
    },
    "ers_productivity": {
        "display": "US Farm Productivity",
        "blurb": "Agricultural total factor productivity, rebased to the "
                 "registry's index contract (1948=100).",
        "authority": "USDA ERS",
    },
    "ewg_subsidies": {
        "display": "US Farm Subsidies",
        "blurb": "Farm subsidy programs and outlays as published in the EWG "
                 "aggregates — recipient-level analysis stays out of scope.",
        "authority": "Environmental Working Group",
    },
    "wb_commodities": {
        "display": "World Commodity Prices",
        "blurb": "World Bank Pink Sheet monthly nominal prices from 1960-01 "
                 "for the major crops and softs — the site's north-star series.",
        "authority": "World Bank (Pink Sheet)",
    },
    "comtrade_agricultural": {
        "display": "Agricultural Trade Flows",
        "blurb": "Bilateral agricultural trade flows by reporter and partner, "
                 "from the UN Comtrade extract.",
        "authority": "UN Comtrade",
    },
}


@lru_cache(maxsize=1)
def _load_manifest_cached(mtime: float) -> dict:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data["available"] = True
    # `by_id` lets a TEMPLATE cite a per-series fact (e.g. how far D800 really
    # runs) without a literal being typed into the HTML — a number typed once
    # and then the data moved underneath it is how a sibling site's README came to
    # contradict itself.
    data["by_id"] = {s["series_id"]: s for s in data.get("series", [])}
    return data


def meta() -> dict:
    """The site's real numbers, read from the package's own WEB_MANIFEST.json.

    Never a literal typed into a template.
    """
    try:
        return _load_manifest_cached(MANIFEST.stat().st_mtime)
    except Exception:
        return EMPTY_META


def series_index() -> dict[str, dict]:
    """series_id -> the manifest's per-series record."""
    return {s["series_id"]: s for s in meta().get("series", [])}


def categories() -> list[dict]:
    """The SHIPPED category directory, in SITE_SPEC in-scope order.

    Only categories present in the manifest's own ``by_category`` get site
    pages (rs3 pattern): a registered-but-blocked category (ers_food_prices,
    imf_commodities, fas_gats) has no series here and is named honestly on
    /methodology via ``known_gaps`` instead of getting an empty page.
    """
    shipped = meta().get("by_category", {})
    order = [k for k in CATEGORY_INFO if k in shipped] + \
            [k for k in shipped if k not in CATEGORY_INFO]
    out = []
    for key in order:
        info = CATEGORY_INFO.get(key, {
            "display": key.replace("_", " ").title(),
            "blurb": "", "authority": ""})
        out.append({
            "key": key,
            "slug": key,          # URL axis IS the registry category verbatim
            "display": info["display"],
            "blurb": info["blurb"],
            "authority": info["authority"],
            "series_count": shipped[key],
        })
    return out


def category_by_key(key: str) -> dict | None:
    """The shipped category record whose key matches, or None."""
    for c in categories():
        if c["key"] == key:
            return c
    return None


def series_for_category(key: str) -> list[dict]:
    """The manifest's series records for one category, in shipped order."""
    return [s for s in meta().get("series", []) if s.get("category") == key]


def known_gaps() -> list[dict]:
    """Every registered series that is NOT shipped, with the manifest's own
    reason (11 measured blockers + 4 publish:false triage).

    The reason text is carried VERBATIM except that workspace-internal tree
    prefixes (e.g. an AnuData path naming where a registry file lives) are
    stripped to the file basename — a workspace-relative tree reference in
    served content is a P10/P11 leak. Nothing else is altered.
    """
    gaps = meta().get("known_gaps", [])
    for g in gaps:
        if g.get("reason"):
            g["reason"] = sanitize_reason(g["reason"])
    return gaps


#: An internal tree reference (any path prefix containing AnuData, Technical/
#: or similar workspace-relative markers) up to and including its last slash.
_INTERNAL_TREE = re.compile(r"[\w\-.,/\\]*AnuData[\w\-.,/\\]*[/\\]")
_INTERNAL_TECH = re.compile(r"[\w\-.,/\\]*Technical[\w\-.,/\\]*[/\\]")


def sanitize_reason(text: str) -> str:
    """Strip workspace-internal tree prefixes, keeping the file basename."""
    text = _INTERNAL_TREE.sub("", text or "")
    return _INTERNAL_TECH.sub("", text)


@lru_cache(maxsize=1)
def _provenance_cached(mtime: float) -> tuple[dict, ...]:
    with PROVENANCE.open(encoding="utf-8", newline="") as fh:
        return tuple(csv.DictReader(fh))


def provenance_rows() -> list[dict]:
    """PROVENANCE.csv as dicts (series_id -> one row per series). Used by
    /methodology for the L09 date-parse and D650 rebase disclosures so those
    paragraphs quote the package's own recorded facts, never typed numbers."""
    try:
        return list(_provenance_cached(PROVENANCE.stat().st_mtime))
    except Exception:
        return []


def provenance_for(sid: str) -> dict | None:
    for row in provenance_rows():
        if row.get("series_id") == sid:
            return row
    return None


#: Preferred landing chart for /explore. D5 requires a default chart on load —
#: an empty plot frame reads as "broken" or, worse, as "no data".
PREFERRED_DEFAULT = "D800"


def default_series() -> str | None:
    """A series id that is CHARTABLE according to the manifest, or None.

    Never a hardcoded id on its own: the preference is checked against the
    manifest first, so a package where D800 stopped being chartable falls back
    to a real series instead of rendering a broken default.
    """
    idx = series_index()
    rec = idx.get(PREFERRED_DEFAULT)
    if rec and rec.get("chartable"):
        return PREFERRED_DEFAULT
    for sid, r in idx.items():
        if r.get("chartable"):
            return sid
    return None
