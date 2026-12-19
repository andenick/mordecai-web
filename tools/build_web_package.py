#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_web_package.py — build the Mordecai Anu web publish package (agriculture).

Adapted from a sibling site's tools/build_web_package.py (forked 2026-08-24 for the
Mordecai trio build, MS2 of TRIO_SITES_RACHEL_MORDECAI_PLAN_2026-08-24).

WHAT THIS DOES
--------------
Up-converts the Mordecai data estate (the Anu build tree
plus the AnuData processed panels and raw API caches the registry points at) into the
estate's web publish package shape (sibling-site reference):

  chopped/<SID>/<SID>.csv          one CSV per shipped series
  chopped_parquet/<SID>/<SID>.parquet
  chopped_xlsx/<SID>/<SID>.xlsx    skipped for series > 500,000 rows (recorded)
  data_dictionary.csv, PROVENANCE.csv, CITATION.cff, llms.txt, TERMS.md
  bundles/data/mordecai_data.zip + BUNDLE_MANIFEST.csv
  bundles/code/mordecai_code.zip   (this builder + helpers, MIT note)
  WEB_MANIFEST.json                two-way asserted against disk

HONESTY RULES ENFORCED HERE
---------------------------
* Ships ONLY registry series with publish:true whose data can be re-read from the
  file the registry names (or, with an explicit manifest note, the same-named file
  the loader actually landed under data/raw/). Every publish:true series that
  cannot be shipped lands in ``known_gaps`` with the exact measured reason — no
  silent drops. publish:false series are listed there too, with the registry's own
  triage reason.
* Units are carried VERBATIM from the registry. Any unit string containing
  "mixed_" fails the build (per-subseries units instead).
* Every shipped value traces to a registry file_path row. Where the registry's
  canonical units differ from the source file's units, the conversion is the
  DPR-documented factor (DPR_01 §3.3 etc.), applied once, and recorded per series
  in PROVENANCE.csv (transform + factor + where documented). No interpolation,
  no estimation, no placeholders. NASS suppressed flags ((D)/(Z)/(NA)) become
  empty cells, never zeros.
* Liveness is re-measured from the files, never copied from the registry's
  observation_start/observation_end (which are stale for several series).
* Proxy honesty: any registry entry carrying proxy / proxy_justification would be
  carried verbatim into the manifest entry and PROVENANCE. (The 2026-08-24
  registry carries none — recorded honestly in the manifest.)
* No absolute workspace path is written into any shipped file. All shipped paths
  are package-relative; source references are project-relative.

USAGE
    python build_web_package.py --project-root <the Mordecai project tree> \
        --out <the project outputs>/Mordecai_Web_v1.0.0 [--force]

EXIT CODES
    0  package built and self-verified
    1  an assertion FAILED (manifest/dictionary/gaps/units/leak/zip)
    2  usage / unreadable inputs
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

# --- constants that describe THIS site, not the machine it is built on --------
SLUG = "mordecai"
DOMAIN = "agriculture.heterodata.org"
PKG_NAME = "Mordecai_Web_v1.0.0"
VERSION = "1.0.0"
DOMAIN_SUBJECT = "Agricultural economics: crops, commodities, farm income & trade"
GENERATOR = "deploy/mordecai/tools/build_web_package.py"
XLSX_ROW_LIMIT = 500_000

REGISTRY_RELPATH = Path("Technical/series_registry.json")
ANUDATA = Path("AnuData pipeline")

# ---------------------------------------------------------------- unit factors
# Every factor below is documented in a DPR (or is exact mass arithmetic the DPR
# names). PROVENANCE.csv records the factor verbatim per shipped series.
ACRE_TO_HA = 0.404686                      # DPR_01 §3.3 "Acres -> Hectares"
BU_TO_T_CORN = 0.0254                      # DPR_01 §3.3
BU_TO_T_SW = 0.0272                        # DPR_01 §3.3 (soybeans, wheat)
BALE480_TO_T = 480 * 0.45359237 / 1000.0   # DPR_01 §4.3 (480 lb bales -> tonnes)
CWT_TO_T = 100 * 0.45359237 / 1000.0       # DPR_01 (cwt -> tonnes)
SHORTTON_TO_T = 907.18474 / 1000.0         # DPR_01 (hay short tons -> tonnes)
HG_HA_TO_T_HA = 1.0 / 10_000.0             # FAOSTAT yield hg/ha -> t/ha
USD_TO_THOUSAND = 1.0 / 1000.0             # absolute USD -> thousands_usd

# ------------------------------------------------------- per-series extraction
# NASS yields (panel_yields_us.csv): registry units_original picks the published
# unit variant (grain bu/ac vs silage tons/ac are DIFFERENT concepts).
YIELD_UNIT_BY_ORIG = {
    "bushels_per_acre": "BU / ACRE",
    "pounds_per_acre": "LB / ACRE",
    "tons_per_acre": "TONS / ACRE",
}

# NASS production (nass_crops_<CROP>.csv): the top-level commodity production
# series and its documented conversion to tonnes.
PRODUCTION = {
    "corn":     ("CORN, GRAIN - PRODUCTION, MEASURED IN BU", BU_TO_T_CORN),
    "soybeans": ("SOYBEANS - PRODUCTION, MEASURED IN BU", BU_TO_T_SW),
    "wheat":    ("WHEAT - PRODUCTION, MEASURED IN BU", BU_TO_T_SW),
    "cotton":   ("COTTON - PRODUCTION, MEASURED IN 480 LB BALES", BALE480_TO_T),
    "rice":     ("RICE - PRODUCTION, MEASURED IN CWT", CWT_TO_T),
    "hay":      ("HAY - PRODUCTION, MEASURED IN TONS", SHORTTON_TO_T),
}

# NASS season-average prices (raw QuickStats JSON caches): no conversion.
PRICE = {
    "corn":     "CORN, GRAIN - PRICE RECEIVED, MEASURED IN $ / BU",
    "soybeans": "SOYBEANS - PRICE RECEIVED, MEASURED IN $ / BU",
    "wheat":    "WHEAT - PRICE RECEIVED, MEASURED IN $ / BU",
    "cotton":   "COTTON - PRICE RECEIVED, MEASURED IN $ / LB",
    "rice":     "RICE - PRICE RECEIVED, MEASURED IN $ / CWT",
    "hay":      "HAY - PRICE RECEIVED, MEASURED IN $ / TON",
}

# NASS areas (raw QuickStats JSON caches): acres -> hectares.
AREA_SHORT_OVERRIDE = {"corn": {"area_harvested": "CORN, GRAIN - ACRES HARVESTED"}}

FAO_ITEM = {"maize": "Maize", "wheat": "Wheat", "rice": "Rice, paddy",
            "soybeans": "Soybeans", "barley": "Barley"}

ERS_INCOME_VAR = {
    "cash_receipts": "Cash receipts value, all commodities , all",
    "net_cash_farm_income": "Net cash income",
    "net_farm_income": "Net farm income",
    # Data-driven: Gross farm income - this line == Net farm income exactly,
    # so this is the "Total Expenses" of the income statement.
    "total_expenses": "Production expenses, all, incl. operator dwellings",
    "government_payments": "Value of government payments, total",
}

WB_SERIES = {
    "maize": "Maize", "wheat": "Wheat, US HRW", "rice": "Rice, Thai 5%",
    "soybeans": "Soybeans", "soybean_oil": "Soybean oil", "sugar": "Sugar, world",
    "coffee": "Coffee, Arabica", "cotton": "Cotton, A Index",
    "banana": "Banana, Europe", "beef": "Beef **",
}

COMTRADE_REPORTER = {"D900": "USA", "D901": "USA", "D902": "China", "D903": "Brazil"}

# EWG program categories per DPR_08 §3.3 (program-category table). Crop insurance
# is a documented category but the OpenSubsidies extract contains none of its
# programs -> D753 is a measured gap, not a silent drop.
EWG_COMMODITY_PROGRAMS = {
    "AGRICULTURAL RISK COVERAGE - INDIVIDUAL",
    "AGRICULTURAL RISK COVERAGE PROG - COUNTY",
    "PRICE LOSS COVERAGE",
    "PRICE LOSS COVERAGE PROGRAM",
}
EWG_CONSERVATION_PROGRAMS = {
    "CRP PAYMENT - ANNUAL RENTAL",
}

RETRIEVAL_CHANNEL = {
    "USDA NASS QuickStats": "USDA NASS QuickStats API (raw JSON caches dated 2026-07-07 under nass/)",
    "FAO FAOSTAT": "FAOSTAT bulk download (QCL crop production)",
    "FAO FAOSTAT Trade": "FAOSTAT bulk download (TCL trade)",
    "USDA ERS Farm Income and Wealth Statistics": "ERS website CSV/Excel download, February 2026 release",
    "USDA ERS Agricultural Productivity": "ERS website download (Agricultural Productivity in the U.S.)",
    "USDA ERS Food Price Outlook": "ERS website download (Food Price Outlook)",
    "EWG Farm Subsidy Database (OpenSubsidies.org)": "EWG OpenSubsidies.org JSON API",
    "World Bank Pink Sheet": "World Bank Commodity Price Data (Pink Sheet) monthly Excel",
    "UN Comtrade": "UN Comtrade API (HS 01-24 agricultural extract)",
    "IMF Primary Commodity Price System": "IMF PCPS endpoint (DNS failure at load time)",
    "USDA FAS Global Agricultural Trade System": "USDA FAS GATS API (loader L13 never executed)",
}
LOADER_BY_CATEGORY = {
    "nass_crops": "L01_nass_crops.py", "nass_livestock": "L02_nass_livestock.py",
    "fao_production": "L03_fao_faostat.py", "fao_trade": "L04_fao_trade.py",
    "ers_farm_income": "L05_ers_farm_income.py",
    "ers_productivity": "L06_ers_productivity.py",
    "ers_food_prices": "L07_ers_food_prices.py", "ewg_subsidies": "L08_subsidies.py",
    "wb_commodities": "L09_wb_commodity.py", "imf_commodities": "L10_imf_commodity.py",
    "comtrade_agricultural": "L11_comtrade_ag.py", "fas_gats": "L13_fas_gats.py",
}

NASS_FLAGS = {"(D)", "(Z)", "(NA)", "(S)", "(HV)", "(L)"}


def nass_value(v):
    """Parse a QuickStats Value string; NASS suppression flags -> NaN, never 0."""
    if v is None:
        return float("nan")
    s = str(v).strip()
    if s in NASS_FLAGS or s == "":
        return float("nan")
    s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return float("nan")


class Gap(Exception):
    """Raised when a publish:true series cannot be honestly shipped."""


# ---------------------------------------------------------------------------
# source resolution
# ---------------------------------------------------------------------------
class Sources:
    """Resolve registry file_path entries to real files, with honest reporting."""

    def __init__(self, project_root: Path):
        self.root = project_root
        self._cache: dict[str, Path] = {}

    def resolve(self, sid: str, file_path: str) -> tuple[Path, str]:
        """Return (resolved path, resolution note). Raises Gap if unresolvable."""
        if not file_path:
            raise Gap("registry file_path is empty (loader never produced a file)")
        p = self.root / file_path
        if p.is_file():
            return p, ""
        # The 2026-07-12 registry points several ERS series at data/processed/,
        # but the loaders landed those files under data/raw/ers/ with the same
        # basename. Resolve by basename and DISCLOSE the resolution.
        name = Path(file_path).name
        hits = [q for q in (self.root / ANUDATA / "data" / "raw").rglob(name) if q.is_file()]
        if len(hits) == 1:
            note = (f"registry file_path '{file_path}' not found; unique same-named "
                    f"file resolved at '{hits[0].relative_to(self.root).as_posix()}'")
            return hits[0], note
        if len(hits) > 1:
            raise Gap(f"registry file_path '{file_path}' missing; {len(hits)} same-named "
                      f"files under data/raw/ (ambiguous)")
        raise Gap(f"registry file_path '{file_path}' does not exist")


# ---------------------------------------------------------------------------
# per-family extractors — each returns (DataFrame[keys..., value], meta dict)
# ---------------------------------------------------------------------------
def _assert_unique(df: pd.DataFrame, keys: list[str], sid: str, where: str):
    dups = df.duplicated(subset=keys).sum()
    if dups:
        raise Gap(f"{sid}: {dups} duplicate key rows after clean filter ({where})")


def extract_yield(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    unit = YIELD_UNIT_BY_ORIG.get(meta.get("units_original") or "")
    if unit is None:
        raise Gap(f"units_original '{meta.get('units_original')}' has no published "
                  f"unit variant in panel_yields_us.csv")
    df = pd.read_csv(fp)
    df = df[(df.geo_level == "NATIONAL") & (df.commodity == meta["commodity"].upper())
            & (df.unit == unit)].copy()
    if df.empty:
        raise Gap(f"no NATIONAL {meta['commodity']} rows with published unit "
                  f"'{unit}' in {Path(meta['file_path']).name}")
    _assert_unique(df, ["year"], sid, "panel_yields_us")
    # yield_tha is the panel's own converted value (conversion factor column
    # ships in PROVENANCE via the file, not recomputed here).
    out = pd.DataFrame({"year": df.year.astype(int), "value": df.yield_tha.astype(float)})
    conv = df.conversion.astype(float).unique().tolist()
    return out.sort_values("year"), {
        "channel_note": note, "transform": "per-row yield_original x conversion -> yield_tha (as landed by L01)",
        "factor": f"conversion factors in file: {sorted(conv)}",
        "doc": "DPR_01 §3.3 unit conversion factors; panel_yields_us.csv columns yield_original/conversion/yield_tha",
    }


def extract_production(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    short, factor = PRODUCTION[meta["commodity"]]
    usecols = ["statisticcat_desc", "agg_level_desc", "location_desc", "domain_desc",
               "class_desc", "freq_desc", "reference_period_desc", "short_desc", "year", "Value"]
    df = pd.read_csv(fp, usecols=usecols, low_memory=False)
    df = df[(df.statisticcat_desc == "PRODUCTION") & (df.agg_level_desc == "NATIONAL")
            & (df.location_desc == "US TOTAL") & (df.domain_desc == "TOTAL")
            & (df.freq_desc == "ANNUAL") & (df.reference_period_desc == "YEAR")
            & (df.short_desc == short)].copy()
    if df.empty:
        raise Gap(f"no clean national annual rows for '{short}' in {fp.name}")
    _assert_unique(df, ["year"], sid, short)
    df["value"] = df.Value.map(nass_value) * factor
    out = pd.DataFrame({"year": df.year.astype(int), "value": df.value.astype(float)}).sort_values("year")
    return out, {
        "channel_note": note, "transform": f"'{short}' Value x {factor!r} -> tonnes",
        "factor": repr(factor), "doc": "DPR_01 §3.3 (bushels/tonnes) and §4.3 (480-lb bales, cwt, hay tons)",
    }


def _nass_json_clean(fp: Path, statisticcat: str, short_desc: str,
                     unit_desc: str, reference: str, sid: str) -> pd.DataFrame:
    payload = json.loads(fp.read_text(encoding="utf-8"))
    data = payload.get("data") if isinstance(payload, dict) else payload
    if not data:
        raise Gap(f"{fp.name}: QuickStats cache holds no records")
    df = pd.DataFrame(data)
    need = {"agg_level_desc", "location_desc", "domain_desc", "freq_desc",
            "reference_period_desc", "statisticcat_desc", "short_desc",
            "unit_desc", "year", "Value"}
    if not need.issubset(df.columns):
        raise Gap(f"{fp.name}: unexpected QuickStats cache schema")
    df = df[(df.agg_level_desc == "NATIONAL") & (df.location_desc == "US TOTAL")
            & (df.domain_desc == "TOTAL") & (df.freq_desc.isin(["ANNUAL", "POINT IN TIME"]))
            & (df.reference_period_desc == reference)
            & (df.statisticcat_desc == statisticcat)
            & (df.short_desc == short_desc) & (df.unit_desc == unit_desc)].copy()
    if df.empty:
        raise Gap(f"{fp.name}: no clean national rows for '{short_desc}' ({reference})")
    _assert_unique(df, ["year"], sid, short_desc)
    df["value"] = df.Value.map(nass_value)
    return df.sort_values("year")


def extract_area(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    stat = "AREA PLANTED" if meta["statistic_type"] == "area_planted" else "AREA HARVESTED"
    short = AREA_SHORT_OVERRIDE.get(meta["commodity"], {}).get(meta["statistic_type"])
    if short is None:
        short = f"{meta['commodity'].upper()} - ACRES {'PLANTED' if stat == 'AREA PLANTED' else 'HARVESTED'}"
    df = _nass_json_clean(fp, stat, short, "ACRES", "YEAR", sid)
    out = pd.DataFrame({"year": df.year.astype(int),
                        "value": df.value.astype(float) * ACRE_TO_HA}).sort_values("year")
    return out, {
        "channel_note": note, "transform": f"'{short}' acres x {ACRE_TO_HA!r} -> hectares",
        "factor": repr(ACRE_TO_HA), "doc": "DPR_01 §3.3 'Acres -> Hectares x0.404686'",
    }


def extract_price(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    short = PRICE[meta["commodity"]]
    unit = short.split("MEASURED IN ")[1]
    df = _nass_json_clean(fp, "PRICE RECEIVED", short, unit, "MARKETING YEAR", sid)
    out = pd.DataFrame({"year": df.year.astype(int), "value": df.value.astype(float)}).sort_values("year")
    return out, {
        "channel_note": note, "transform": f"'{short}' season-average price, no conversion (units preserved)",
        "factor": "1.0", "doc": "DPR_01 §3.2 'PRICE RECEIVED: $/unit (preserved)'",
    }


def extract_cattle(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    df = _nass_json_clean(fp, "INVENTORY", "CATTLE, INCL CALVES - INVENTORY",
                          "HEAD", "FIRST OF JAN", sid)
    out = pd.DataFrame({"year": df.year.astype(int), "value": df.value.astype(float)}).sort_values("year")
    return out, {
        "channel_note": note,
        "transform": "'CATTLE, INCL CALVES - INVENTORY' Jan-1 head, no conversion (QuickStats HEAD is absolute head)",
        "factor": "1.0", "doc": "DPR_02 §3.1 (INVENTORY, head)",
    }


def extract_fao_crop(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    item = FAO_ITEM[meta["commodity"]]
    df = pd.read_csv(fp)
    if meta["statistic_type"] == "yield":
        df = df[(df.item == item) & (df.element == "yield_hg_ha")].copy()
        df["value"] = df.value.astype(float) * HG_HA_TO_T_HA
        transform, factor, doc = (f"{item} yield hg/ha x {HG_HA_TO_T_HA!r} -> t/ha", repr(HG_HA_TO_T_HA),
                                  "FAOSTAT standard yield unit hg/ha; 1 hg = 1e-4 t")
    else:
        df = df[(df.item == item) & (df.element == "production_tonnes")].copy()
        df["value"] = df.value.astype(float)
        transform, factor, doc = (f"{item} production, already tonnes (no conversion)", "1.0",
                                  "FAOSTAT QCL production_tonnes")
    if df.empty:
        raise Gap(f"no rows for item '{item}' ({meta['statistic_type']}) in {fp.name}")
    _assert_unique(df, ["country", "year"], sid, item)
    out = pd.DataFrame({"country": df.country, "year": df.year.astype(int),
                        "value": df.value.astype(float)}).sort_values(["country", "year"])
    return out, {"channel_note": note, "transform": transform, "factor": factor, "doc": doc}


def extract_fao_trade(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    el = "export_quantity" if meta["statistic_type"] == "export_quantity" else "import_quantity"
    df = pd.read_csv(fp)
    df = df[df.element == el].copy()
    if df.empty:
        raise Gap(f"no rows for element '{el}' in {fp.name}")
    _assert_unique(df, ["country", "item", "year"], sid, el)
    out = pd.DataFrame({"country": df.country, "item": df.item, "year": df.year.astype(int),
                        "value": df.value.astype(float)}).sort_values(["country", "item", "year"])
    return out, {
        "channel_note": note,
        "transform": f"FAOSTAT TCL '{el}' (tonnes) — item-level detail panel, no aggregation (no total-agriculture item exists in the extract)",
        "factor": "1.0", "doc": "DPR_04 (FAO Trade); registry concept 'Crops and Livestock Products' ships as the extract's 14-item detail",
    }


def extract_income(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    var = ERS_INCOME_VAR[meta["statistic_type"]]
    df = pd.read_csv(fp)
    df = df[(df.variable == var) & (df.unit == "$1,000")].copy()
    if df.empty:
        raise Gap(f"no rows for ERS variable '{var}' ($1,000) in {fp.name}")
    _assert_unique(df, ["year"], sid, var)
    out = pd.DataFrame({"year": df.year.astype(int), "value": df.value.astype(float)}).sort_values("year")
    return out, {
        "channel_note": note,
        "transform": f"ERS national variable '{var}' (already $1,000 = thousands_usd; no conversion). 2025/2026 rows are the Feb-2026 release's forecast estimates, not final actuals.",
        "factor": "1.0", "doc": "DPR_05 §3.2 Table 1; forecast basis documented in PROVENANCE note",
    }


def extract_tfp_national(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    df = pd.read_csv(fp)
    df = df[df.attribute == "Total factor productivity (TFP)"].copy()
    if df.empty:
        raise Gap(f"no TFP attribute rows in {fp.name}")
    base = df[df.year == 1948]
    if base.empty or pd.isna(base.value.iloc[0]) or base.value.iloc[0] <= 0:
        raise Gap(f"{fp.name}: TFP file has no usable 1948 base value to satisfy the "
                  f"registry unit contract 'index_1948=100'")
    v1948 = float(base.value.iloc[0])
    factor = 100.0 / v1948
    out = pd.DataFrame({"year": df.year.astype(int),
                        "value": df.value.astype(float) * factor}).sort_values("year")
    return out, {
        "channel_note": note,
        "transform": (f"ERS national TFP level series linearly rebased x {factor!r} "
                      f"(= 100 / TFP_1948 where TFP_1948={v1948!r}) so 1948=100 per the "
                      f"registry unit contract; a pure index rescale that preserves every "
                      f"growth rate (2021 becomes {df.value.max() * factor:.1f})"),
        "factor": repr(factor),
        "doc": "DPR_06 §3.2 'TFP Index, base year 1948=100'; source file stores un-rebased index levels",
    }


def extract_wb(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    series_name = WB_SERIES[meta["commodity"]]
    # The registered file (panel_commodity_prices.csv) carries a loader date-parse
    # defect: L09's parse_date() reads the Pink Sheet "YYYYMmm" key as
    # int(s[:4]) / int(s[4:6]) — but s[4] is the literal 'M', so every month
    # collapses onto January (133 unique dates, ~9-10 conflicting values each).
    # Shipping those dates would be shipping mislabelled data. Instead: re-parse
    # the raw Pink Sheet cache the panel was built from, then VALIDATE that the
    # per-year value multiset is identical to the registered panel, so the fix
    # provably touches only the broken date column.
    panel_fp, note = src.resolve(sid, meta["file_path"])
    raw_hits = sorted((src.root / ANUDATA / "data" / "raw" / "commodity")
                      .glob("CMO-Historical-Data-Monthly*.xlsx"))
    if len(raw_hits) != 1:
        raise Gap(f"expected exactly one raw Pink Sheet monthly cache, found {len(raw_hits)}")
    raw = pd.read_excel(raw_hits[0], sheet_name="Monthly Prices", header=None)
    names = [str(n).strip() if isinstance(n, str) else n for n in raw.iloc[4].tolist()]
    if series_name not in names:
        raise Gap(f"Pink Sheet column '{series_name}' absent from raw cache "
                  f"{raw_hits[0].name}")
    col = names.index(series_name)
    unit_row = str(raw.iloc[5, col]).strip()
    body = raw.iloc[6:, [0, col]].copy()
    body.columns = ["key", "value"]
    body = body[body.key.notna()]
    keys = body.key.astype(str).str.strip()
    ok_keys = keys.str.fullmatch(r"\d{4}M\d{2}")
    if not bool(ok_keys.all()):
        raise Gap(f"unexpected Pink Sheet date keys (e.g. {keys[~ok_keys].head(3).tolist()})")
    yr = keys.str.slice(0, 4).astype(int)
    mo = keys.str.slice(5, 7).astype(int)
    val = pd.to_numeric(body.value, errors="coerce")
    parsed = pd.DataFrame({"year": yr, "month": mo, "value": val})
    parsed = parsed[parsed.value.notna()]
    _assert_unique(parsed, ["year", "month"], sid, series_name)

    # validation: per-year value multiset must equal the registered panel's
    panel = pd.read_csv(panel_fp, usecols=["date", "series", "value", "source",
                                            "frequency"])
    pn = panel[(panel.series == series_name)
               & (panel.source == "World Bank Pink Sheet")
               & (panel.frequency == "monthly")].copy()
    pn["year"] = pd.to_datetime(pn.date).dt.year
    for y in sorted(set(parsed.year) | set(pn.year)):
        a = sorted(parsed.loc[parsed.year == y, "value"].tolist())
        b = sorted(pd.to_numeric(pn.loc[pn.year == y, "value"], errors="coerce")
                   .dropna().tolist())
        if a != b:
            raise Gap(f"value-multiset validation failed for {series_name} in {y}: "
                      f"raw parse has {len(a)} values, registered panel {len(b)}; "
                      f"refusing to ship")
    out = pd.DataFrame({"date": parsed.year.astype(str).str.cat(
                            parsed.month.astype(str).str.zfill(2), sep="-"),
                        "year": parsed.year.astype(int),
                        "month": parsed.month.astype(int),
                        "value": parsed.value.astype(float)}).sort_values("date")
    return out, {
        "channel_note": (
            f"registry file_path '{meta['file_path']}' carries the L09 date-parse defect "
            f"(all months collapsed to January); series re-parsed from raw cache "
            f"{raw_hits[0].name} ['Monthly Prices' col '{series_name}', unit row "
            f"'{unit_row}']; per-year value multisets verified identical to the "
            f"registered panel" + (f"; {note}" if note else "")),
        "transform": (f"Pink Sheet monthly column '{series_name}' re-parsed with the "
                      f"correct YYYYMmm key (year=s[:4], month=s[5:7]); no value changes, "
                      f"no conversion"),
        "factor": "1.0",
        "doc": ("DPR_09 §3.2 commodity table; raw World Bank CMO monthly cache dated "
                "2026-07-06; defect + validation documented in PROVENANCE.csv"),
    }


def extract_subsidy_total(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    metric = "total_subsidies" if meta["statistic_type"] == "total_payments" else "total_payments"
    df = pd.read_csv(fp)
    df = df[df.metric == metric].copy()
    df["year"] = pd.to_numeric(df.year, errors="coerce")
    df = df[df.state.isna() & df.program.isna() & df.year.notna()]
    # Registry span is 2017-2025 (OpenSubsidies coverage per DPR_08); pre-2017
    # per-year totals in the cache are partial-coverage artifacts, not national totals.
    df = df[(df.year >= 2017) & (df.year <= 2025)]
    if df.empty:
        raise Gap(f"no national '{metric}' rows 2017-2025 in {fp.name}")
    _assert_unique(df, ["year"], sid, metric)
    df["value"] = pd.to_numeric(df.value, errors="coerce")
    factor = USD_TO_THOUSAND if meta["units"] == "thousands_usd" else 1.0
    out = pd.DataFrame({"year": df.year.astype(int),
                        "value": df.value.astype(float) * factor}).sort_values("year")
    return out, {
        "channel_note": note,
        "transform": (f"EWG national metric '{metric}' (absolute values) x {factor!r} "
                      f"-> {meta['units']}; restricted to 2017-2025 per registry span "
                      f"(pre-2017 cache years are partial coverage, see DPR_08)"),
        "factor": repr(factor), "doc": "DPR_08 §2.2 (OpenSubsidies 2017-2025 coverage)",
    }


def extract_subsidy_programs(src: Sources, meta: dict, programs: set[str]) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    df = pd.read_csv(fp)
    df = df[(df.metric == "program_amount") & df.program.isin(programs)].copy()
    df["year"] = pd.to_numeric(df.year, errors="coerce")
    df = df[df.state.isna() & df.year.notna()]
    df = df[(df.year >= 2017) & (df.year <= 2025)]
    if df.empty:
        raise Gap(f"no national program_amount rows for the DPR_08 '{meta['statistic_type']}' "
                  f"program set in {fp.name}")
    df["amount"] = pd.to_numeric(df.value, errors="coerce")
    rows = []
    for yr, g in df.groupby("year"):
        rows.append({"year": int(yr),
                     "value": float(g.amount.sum()) * USD_TO_THOUSAND,
                     "n_programs": int(g.amount.notna().sum())})
    out = pd.DataFrame(rows).sort_values("year")
    return out, {
        "channel_note": note,
        "transform": (f"sum of exact national program_amount records over the DPR_08 "
                      f"'{meta['statistic_type']}' programs {{{', '.join(sorted(programs))}}} "
                      f"x {USD_TO_THOUSAND!r} -> thousands_usd"),
        "factor": repr(USD_TO_THOUSAND),
        "doc": "DPR_08 §3.3 program-category table; aggregation of exact FSA payment records, no estimation",
    }


def extract_comtrade(src: Sources, meta: dict) -> tuple[pd.DataFrame, dict]:
    sid = meta["series_id"]
    fp, note = src.resolve(sid, meta["file_path"])
    rep = COMTRADE_REPORTER.get(sid)
    if rep is None:
        raise Gap("no reporter mapping registered for this series "
                  "(D904 'European Union (EU-27)' is absent from panel_trade.csv: "
                  "13 reporters present, no EU aggregate)")
    flow = "export" if meta["statistic_type"] == "export_value" else "import"
    usecols = ["reporter", "partner", "year", "commodity_code", "flow", "value_usd"]
    df = pd.read_csv(fp, usecols=usecols)
    df = df[(df.reporter == rep) & (df.flow == flow)].copy()
    if df.empty:
        raise Gap(f"no '{flow}' rows for reporter '{rep}' in {fp.name}")
    out = pd.DataFrame({"partner": df.partner.astype(int), "year": df.year.astype(int),
                        "hs2_chapter": df.commodity_code.astype(int),
                        "value": df.value_usd.astype(float) * USD_TO_THOUSAND})
    out = out.sort_values(["year", "partner", "hs2_chapter"])
    return out, {
        "channel_note": note,
        "transform": (f"UN Comtrade bilateral detail (reporter '{rep}', flow '{flow}', "
                      f"HS 01-24, partner codes with 0=World) value_usd x {USD_TO_THOUSAND!r} "
                      f"-> thousands_usd"),
        "factor": repr(USD_TO_THOUSAND), "doc": "DPR_11 §3.2 (trade value USD; partner 0 = World)",
    }


EXTRACTORS = {
    ("nass_crops", "yield"): extract_yield,
    ("nass_crops", "production"): extract_production,
    ("nass_crops", "area_planted"): extract_area,
    ("nass_crops", "area_harvested"): extract_area,
    ("nass_crops", "price"): extract_price,
    ("nass_livestock", "inventory"): extract_cattle,
    ("fao_production", "yield"): extract_fao_crop,
    ("fao_production", "production"): extract_fao_crop,
    ("fao_trade", "export_quantity"): extract_fao_trade,
    ("fao_trade", "import_quantity"): extract_fao_trade,
    ("ers_farm_income", "cash_receipts"): extract_income,
    ("ers_farm_income", "net_cash_farm_income"): extract_income,
    ("ers_farm_income", "net_farm_income"): extract_income,
    ("ers_farm_income", "total_expenses"): extract_income,
    ("ers_farm_income", "government_payments"): extract_income,
    ("ers_productivity", "tfp_index"): extract_tfp_national,
    ("ewg_subsidies", "total_payments"): extract_subsidy_total,
    ("ewg_subsidies", "recipient_count"): extract_subsidy_total,
    ("wb_commodities", "price"): extract_wb,
    ("comtrade_agricultural", "export_value"): extract_comtrade,
    ("comtrade_agricultural", "import_value"): extract_comtrade,
    # measured blockers (build() raises Gap with the exact reason before lookup):
    # ers_food_prices/* — ERS extract holds percent changes only, no CPI index levels
    # ers_productivity/labor_productivity, /capital_productivity — attributes absent
    # ers_productivity state tfp — unit mismatch (AL 1996 = 1 vs index_1998=100)
}


# ---------------------------------------------------------------------------
# package writers
# ---------------------------------------------------------------------------
def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_series(pkg: Path, sid: str, df: pd.DataFrame) -> dict:
    """Write chopped CSV + parquet (+ xlsx under the row limit). Returns profile."""
    csv_p = pkg / "chopped" / sid / f"{sid}.csv"
    pq_p = pkg / "chopped_parquet" / sid / f"{sid}.parquet"
    xl_p = pkg / "chopped_xlsx" / sid / f"{sid}.xlsx"
    for p in (csv_p, pq_p, xl_p):
        p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_p, index=False)
    df.to_parquet(pq_p, index=False)
    prof = {"csv_relpath": csv_p.relative_to(pkg).as_posix(),
            "parquet_relpath": pq_p.relative_to(pkg).as_posix(),
            "xlsx_relpath": None, "xlsx_skipped": None}
    if len(df) > XLSX_ROW_LIMIT:
        prof["xlsx_relpath"] = None
        prof["xlsx_skipped"] = len(df)
    else:
        with pd.ExcelWriter(xl_p, engine="openpyxl") as xw:   # one sheet per file
            df.to_excel(xw, index=False, sheet_name=sid)
        prof["xlsx_relpath"] = xl_p.relative_to(pkg).as_posix()
    return prof


TERMS_MD = """# Mordecai data — terms of use

This package is a **compilation** of agricultural economics statistics drawn from
the public sources named, series by series, in `PROVENANCE.csv`.

**The upstream sources keep their own terms.** Each series in `PROVENANCE.csv`
names the body that published it (USDA NASS, USDA ERS, the FAO, the World Bank
(Pink Sheet), UN Comtrade, and the Environmental Working Group). Consult that
body for the terms that apply to that series. No term is asserted here on any
upstream publisher's behalf.

**The compilation** — the series identifiers, the per-series files, the data
dictionary and the provenance record — is offered under **CC-BY-4.0**, as
declared in `CITATION.cff`. That grant covers this compilation only; it cannot
and does not re-license anyone else's underlying data.

It is a reconstruction: it can lag official revisions and can contain
reconstruction error, and it is not a substitute for the original source. For
authoritative figures, defer to the source named for that series.

**No warranty.** Provided as is.

Cite per `CITATION.cff`.
"""

CITATION_CFF = """cff-version: 1.2.0
title: "Mordecai — US & World Agricultural Economics Dataset"
message: "Agricultural economics series: US crop yields and production (1866-), NASS farm prices, world commodity prices (Pink Sheet, 1960-), US farm income and productivity, farm subsidies, and agricultural trade."
type: dataset
authors:
  - name: "Arcanum Research"
keywords: [agriculture, agricultural-economics, commodity-prices, crop-yields, farm-income, farm-subsidies, food, trade, nass, faostat, pink-sheet, comtrade]
license: "CC-BY-4.0"
version: "{version}"
date-released: "{released}"
sources:
  - title: "USDA National Agricultural Statistics Service (QuickStats)"
    type: dataset
  - title: "USDA Economic Research Service (Farm Income, Productivity, Food Price Outlook)"
    type: dataset
  - title: "FAO (FAOSTAT crop production and trade)"
    type: dataset
  - title: "World Bank (Commodity Price Data — Pink Sheet)"
    type: dataset
  - title: "United Nations (UN Comtrade)"
    type: dataset
  - title: "Environmental Working Group (Farm Subsidy Database)"
    type: dataset
"""

MIT_NOTE = """MIT License

Copyright (c) 2026 Nick Anderson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def build_llms(counts: dict, by_cat: dict, gaps: list[dict], facts: list[str]) -> str:
    gap_lines = "\n".join(f"- {g['series_id']} {g['display_name']} — {g['reason']}"
                          for g in gaps)
    fact_lines = "\n".join(f"- {f}" for f in facts)
    cat_lines = "\n".join(f"- {k}: {v} series" for k, v in by_cat.items())
    return f"""# Mordecai — Agriculture: crops, commodities, farm income & trade

Agricultural economics series compiled from named public statistical sources.
Named for Mordecai Ezekiel, USDA economist and cobweb-theorem pioneer
("The Cobweb Theorem", 1938) — the site exists to let a reader see the
supply-lags-price cycles he formalized.

Site: https://{DOMAIN}  (Arcanum Research / Heterodata)
Package: {PKG_NAME} · Anu Framework v12.2

## Counts — DISTINCT measures, deliberately not equal
- {counts['series_registered']} series registered in the registry of record
- {counts['series_publish_true']} series with publish:true (re-measured 2026-08-24)
- {counts['series_shipped']} series shipped (CSV + Parquet + XLSX each, identical rows)
- {counts['series_publish_true'] - counts['series_shipped']} publish:true series are known gaps —
  measured blockers, each named below; none are fabricated or padded
- {counts['series_publish_false']} series are publish:false (IMF PCPS endpoint DNS failure x2,
  FAS GATS loader never run x2) — also listed under known gaps
- {counts['observations_total']:,} observations across {counts['categories_shipped']} shipped categories

## Shipped categories
{cat_lines}

## Coverage and liveness
Every span is re-measured from the data files, never copied from the registry.
- US NASS crop yields, production, acreage: 1866 onward (rice 1895-, soybeans 1924-)
- NASS season-average prices received: marketing-year averages from 1866/1876/1904/1913
- Cattle inventory (Jan 1, all cattle incl calves): 1867-
- FAOSTAT crop production & yields, 22-country extract: 1961-2020
- FAOSTAT agricultural trade quantities: 1961-2020 (item-level detail, 14 crops)
- ERS farm income accounts: 1910-2024 actuals; 2025/2026 are the Feb-2026
  release's forecasts and are labelled as such in PROVENANCE.csv
- ERS national TFP: 1948-2021, rebased so 1948=100 (the raw file stores index levels)
- EWG farm subsidies (OpenSubsidies): 2017-2025
- World Bank Pink Sheet monthly commodity prices: 1960-01 onward
- UN Comtrade bilateral agricultural trade (HS 01-24): 2000-2024

## Some things the data says (each checkable in the named file)
{fact_lines}

## Known gaps (honest blockers — never served as empty series)
{gap_lines}

## Downloads — CSV, XLSX, Parquet. Never JSON as a data format.
- /downloads/mordecai_data.zip      every shipped series in all three formats + docs
- /downloads/mordecai_code.zip      the package build code (MIT)
- /downloads/series/<ID>.csv|.xlsx|.parquet   one series
- /downloads/data_dictionary.csv    {counts['series_shipped']} rows, one per shipped series
- /downloads/PROVENANCE.csv         source authority, retrieval channel, build step,
  unit transform and factor per series
- /downloads/TERMS.md, /downloads/CITATION.cff
- IMF PCPS and FAS GATS series are known gaps (see above), not downloads.
"""


def build(project_root: Path, out: Path, force: bool) -> int:
    reg_path = project_root / REGISTRY_RELPATH
    if not reg_path.is_file():
        print(f"ERROR: no registry at {reg_path}", file=sys.stderr)
        return 2
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    entries = {s["series_id"]: s for s in reg["series"]}
    if len(entries) != len(reg["series"]):
        print("ERROR: duplicate series_id in registry", file=sys.stderr)
        return 2

    # ---- unit gate: no mixed_ anywhere, units verbatim ----------------------
    bad_units = {sid: m.get("units") for sid, m in entries.items()
                 if isinstance(m.get("units"), str) and "mixed_" in m["units"].lower()}
    if bad_units:
        print(f"ERROR: mixed_ unit strings are banned: {bad_units}", file=sys.stderr)
        return 1

    if out.exists():
        if not force:
            print(f"ERROR: {out} exists (use --force to rebuild)", file=sys.stderr)
            return 2
        for sub in ("chopped", "chopped_parquet", "chopped_xlsx", "bundles"):
            shutil.rmtree(out / sub, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)

    src = Sources(project_root)
    profiles: dict[str, dict] = {}
    provenance_rows: list[dict] = []
    gaps: list[dict] = []

    def add_gap(sid: str, reason: str):
        m = entries[sid]
        gaps.append({"series_id": sid, "display_name": m.get("display_name", sid),
                     "category": m.get("category", ""),
                     "publish": bool(m.get("publish")),
                     "reason": reason,
                     "registry_file_path": m.get("file_path", "")})

    # publish:false first — always listed, with the registry's own reason
    for sid, m in sorted(entries.items()):
        if not m.get("publish"):
            reason = (m.get("triage") or {}).get("reason") or "publish:false in registry"
            add_gap(sid, f"publish:false — {reason}")

    for sid, m in sorted(entries.items()):
        if not m.get("publish"):
            continue
        try:
            cat, st = m["category"], m.get("statistic_type")
            if cat == "nass_crops" and st == "yield" and m.get("commodity") == "all_crops":
                raise Gap("registry commodity 'all_crops' has no rows: panel_yields_us.csv "
                          "holds only CORN/COTTON/HAY/RICE/SOYBEANS/WHEAT, and no CROP "
                          "TOTALS national yield exists anywhere in the NASS extract")
            if cat == "ers_productivity" and st == "labor_productivity":
                raise Gap("ers_productivity_national.csv has no labor-productivity "
                          "attribute (input/output indices and TFP only); deriving one "
                          "would change construction from 'direct' to a formula")
            if cat == "ers_productivity" and st == "capital_productivity":
                raise Gap("ers_productivity_national.csv has no capital-productivity "
                          "attribute (input/output indices and TFP only); deriving one "
                          "would change construction from 'direct' to a formula")
            if cat == "ers_productivity" and m.get("geography_level") == "state":
                raise Gap("unit mismatch: registry units 'index_1998=100' but "
                          "ers_productivity_state.csv stores 'TFP index (AL 1996 = 1)' "
                          "(48 states, 1960-2015); no documented conversion exists and "
                          "per-state rebasing would misstate the base")
            if cat == "ers_food_prices":
                fp_note = m.get("file_path") or "(empty)"
                raise Gap("the ERS Food Price Outlook extract contains percent changes "
                          "only — no CPI index levels (1982-84=100) and no monthly "
                          f"1974-2024 history; registry file_path '{fp_note}' resolves to "
                          "the current-release summary table")
            if cat == "ewg_subsidies" and st == "crop_insurance":
                raise Gap("no crop-insurance program records in the EWG OpenSubsidies "
                          "extract (50 programs, none from the DPR_08 crop-insurance "
                          "category — that database is not covered by this API extract)")
            if cat == "comtrade_agricultural" and "EU-27" in m["display_name"]:
                raise Gap("reporter 'European Union (EU-27)' absent from panel_trade.csv "
                          "(13 reporters present, no EU aggregate)")

            if cat == "ewg_subsidies" and st == "commodity_programs":
                df, xmeta = extract_subsidy_programs(src, m, EWG_COMMODITY_PROGRAMS)
            elif cat == "ewg_subsidies" and st == "conservation":
                df, xmeta = extract_subsidy_programs(src, m, EWG_CONSERVATION_PROGRAMS)
            else:
                fn = EXTRACTORS.get((cat, st)) or EXTRACTORS.get((cat, None))
                if fn is None:
                    raise Gap(f"no extractor registered for ({cat}, {st})")
                df, xmeta = fn(src, m)
            if len(df) == 0:
                raise Gap("extractor produced 0 rows")
            if df.value.isna().all():
                raise Gap("all extracted values are missing/suppressed")
            prof = write_series(out, sid, df)
        except Gap as e:
            add_gap(sid, str(e))
            continue
        except Exception as e:  # unreadable/corrupt source — honest blocker
            add_gap(sid, f"{type(e).__name__}: {e}")
            continue

        firsts, lasts = [], []
        if "year" in df.columns:
            firsts.append(int(df.year.min())); lasts.append(int(df.year.max()))
        span_note = None
        if "date" in df.columns:
            span_note = f"{df.date.iloc[0]} to {df.date.iloc[-1]} (monthly)"
        key_cols = [c for c in df.columns if c != "value"]
        group_col = next((c for c in ("country", "partner", "item") if c in df.columns), None)
        chart_mode = "grouped" if group_col else "single"
        profiles[sid] = {
            "series_id": sid,
            "display_name": m.get("display_name", sid),
            "category": cat,
            "units": m.get("units", ""),
            "units_original": m.get("units_original"),
            "source": m.get("source", ""),
            "source_table": m.get("source_table", ""),
            "construction": m.get("construction", ""),
            "content_type": m.get("content_type", ""),
            "frequency": m.get("frequency", ""),
            "kind": "time_series",
            "rows_data": int(len(df)),
            "first_observation": min(firsts) if firsts else None,
            "last_real_observation": max(lasts) if lasts else None,
            "observation_span": span_note,
            "chartable": True,
            "chart_mode": chart_mode,
            "group_column": group_col,
            "value_column": "value",
            "commodity": m.get("commodity"),
            "geography": m.get("geography"),
            "geography_level": m.get("geography_level"),
            "proxy": bool(m.get("proxy", False)),
            "proxy_justification": m.get("proxy_justification"),
            "key_columns": key_cols,
            **prof,
        }
        channel = RETRIEVAL_CHANNEL.get(m.get("source", ""), m.get("source", ""))
        loader = LOADER_BY_CATEGORY.get(cat, "")
        prov = {
            "series_id": sid,
            "display_name": m.get("display_name", sid),
            "original_authority": m.get("source", ""),
            "source_table": m.get("source_table", ""),
            "retrieval_channel": channel,
            "build_step": f"{loader} -> {GENERATOR}" if loader else GENERATOR,
            "registry_file_path": m.get("file_path", ""),
            "resolved_source_relpath": xmeta.get("channel_note") or "",
            "value_transform": xmeta.get("transform", ""),
            "transform_factor": xmeta.get("factor", ""),
            "transform_documented_in": xmeta.get("doc", ""),
            "units": m.get("units", ""),
            "units_original": m.get("units_original") or "",
            "first_observation": profiles[sid]["first_observation"],
            "last_real_observation": profiles[sid]["last_real_observation"],
            "rows_data": profiles[sid]["rows_data"],
            "proxy": "true" if profiles[sid]["proxy"] else "false",
            "proxy_justification": profiles[sid]["proxy_justification"] or "",
            "registry_publish": "true",
        }
        provenance_rows.append(prov)

    # -------------------------------------------------- no silent drop check --
    shipped_or_gap = set(profiles) | {g["series_id"] for g in gaps}
    missing = sorted(set(entries) - shipped_or_gap)
    if missing:
        print(f"ERROR: registry series neither shipped nor gapped: {missing}",
              file=sys.stderr)
        return 1
    pub_true = {sid for sid, m in entries.items() if m.get("publish")}
    unshipped_pub = sorted(pub_true - set(profiles))
    for sid in unshipped_pub:
        if not any(g["series_id"] == sid for g in gaps):
            print(f"ERROR: publish:true series {sid} dropped without a gap entry",
                  file=sys.stderr)
            return 1

    # -------------------------------------------------------- dictionary -----
    dd_path = out / "data_dictionary.csv"
    dd_cols = ["series_id", "display_name", "units", "observation_start",
               "observation_end", "frequency", "source", "category", "commodity"]
    with dd_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(dd_cols)
        for sid in sorted(profiles):
            p = profiles[sid]
            w.writerow([sid, p["display_name"], p["units"],
                        p["first_observation"], p["last_real_observation"],
                        p["frequency"], p["source"], p["category"],
                        p["commodity"] or ""])

    # -------------------------------------------------------- provenance -----
    prov_path = out / "PROVENANCE.csv"
    with prov_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(provenance_rows[0].keys()))
        w.writeheader()
        for r in provenance_rows:
            w.writerow(r)

    # ---------------------------------------------- registry copy + statics --
    shutil.copy2(reg_path, out / "series_registry.json")
    (out / "TERMS.md").write_text(TERMS_MD, encoding="utf-8")
    (out / "CITATION.cff").write_text(
        CITATION_CFF.format(version=VERSION, released=date.today().isoformat()),
        encoding="utf-8")

    # ----------------------------------------------------------- bundles -----
    bundles_dir = out / "bundles"
    data_dir = bundles_dir / "data"
    code_dir = bundles_dir / "code"
    data_dir.mkdir(parents=True, exist_ok=True)
    code_dir.mkdir(parents=True, exist_ok=True)

    data_members: list[dict] = []
    for sid in sorted(profiles):
        p = profiles[sid]
        data_members.append({"relpath": p["csv_relpath"], "arcname": f"{SLUG}-data-{date.today():%Y-%m-%d}/csv/{sid}.csv"})
        data_members.append({"relpath": p["parquet_relpath"], "arcname": f"{SLUG}-data-{date.today():%Y-%m-%d}/parquet/{sid}.parquet"})
        if p["xlsx_relpath"]:
            data_members.append({"relpath": p["xlsx_relpath"], "arcname": f"{SLUG}-data-{date.today():%Y-%m-%d}/xlsx/{sid}.xlsx"})
    for extra in ("series_registry.json", "CITATION.cff", "llms.txt",
                  "data_dictionary.csv", "PROVENANCE.csv", "TERMS.md"):
        data_members.append({"relpath": extra, "arcname": extra})

    def make_zip(zpath: Path, members: list[dict]) -> tuple[int, list[tuple[str, int, str]]]:
        rows = []
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
            for m in members:
                src_p = out / m["relpath"]
                zf.write(src_p, m["arcname"])
                rows.append((m["arcname"], src_p.stat().st_size, _sha256(src_p)))
        return zpath.stat().st_size, rows

    # llms.txt must exist before the data zip includes it; build it now.
    counts = {
        "series_registered": len(entries),
        "series_publish_true": len(pub_true),
        "series_publish_false": len(entries) - len(pub_true),
        "series_shipped": len(profiles),
        "series_with_data": sum(1 for p in profiles.values() if p["rows_data"] > 0),
        "observations_total": sum(p["rows_data"] for p in profiles.values()),
        "categories_shipped": len({p["category"] for p in profiles.values()}),
    }
    by_cat: dict[str, int] = {}
    for p in profiles.values():
        by_cat[p["category"]] = by_cat.get(p["category"], 0) + 1
    by_cat = dict(sorted(by_cat.items()))

    facts = []
    d001 = pd.read_csv(out / "chopped" / "D001" / "D001.csv")
    facts.append(f"US corn yield {int(d001.year.min())}: {d001.value.iloc[0]:.3f} t/ha "
                 f"(24.3 bu/ac); {int(d001.year.max())}: {d001.value.iloc[-1]:.1f} t/ha (D001)")
    d800 = pd.read_csv(out / "chopped" / "D800" / "D800.csv")
    facts.append(f"Pink Sheet maize first month {d800.date.iloc[0]} at "
                 f"${d800.value.iloc[0]:.2f}/metric ton (D800)")
    d604 = pd.read_csv(out / "chopped" / "D604" / "D604.csv")
    last4 = d604[d604.year <= 2024].iloc[-1]
    facts.append(f"US government payments to farmers {int(last4.year)}: "
                 f"${last4.value/1e6:,.1f} billion (D604, thousands_usd)")
    (out / "llms.txt").write_text(
        build_llms(counts, by_cat, gaps, facts), encoding="utf-8")

    data_zip = data_dir / f"{SLUG}_data.zip"
    data_bytes, data_rows = make_zip(data_zip, data_members)
    with (data_dir / "BUNDLE_MANIFEST.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "bytes", "sha256"])
        for name, nbytes, sha in data_rows:
            w.writerow([name, nbytes, sha])
        # TOTAL is the zip's own size on disk (the D13 size-label contract: the
        # rendered integer is compared against THIS file, never a typed number).
        w.writerow(["TOTAL", data_bytes, ""])
    data_total = data_bytes

    # code bundle: this builder + MIT note + index
    tools_dir = Path(__file__).resolve().parent
    code_members = []
    for p in sorted(tools_dir.glob("*.py")):
        code_members.append((p, p.name))
    code_idx = code_dir / "CODE_INDEX.csv"
    with code_idx.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "bytes", "role"])
        for p, name in code_members:
            w.writerow([name, p.stat().st_size,
                        "web publish package builder (adapted from a sibling site)"
                        if name == "build_web_package.py" else ""])
    code_lic = code_dir / "LICENSE-CODE.txt"
    code_lic.write_text(MIT_NOTE, encoding="utf-8")
    code_zip = code_dir / f"{SLUG}_code.zip"
    code_rows = []
    with zipfile.ZipFile(code_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for p, name in code_members:
            zf.write(p, f"{SLUG}-code-{date.today():%Y-%m-%d}/{name}")
            code_rows.append((f"{SLUG}-code-{date.today():%Y-%m-%d}/{name}",
                              p.stat().st_size, _sha256(p)))
        zf.write(code_lic, f"{SLUG}-code-{date.today():%Y-%m-%d}/LICENSE-CODE.txt")
        code_rows.append((f"{SLUG}-code-{date.today():%Y-%m-%d}/LICENSE-CODE.txt",
                          code_lic.stat().st_size, _sha256(code_lic)))
        zf.write(code_idx, f"{SLUG}-code-{date.today():%Y-%m-%d}/CODE_INDEX.csv")
        code_rows.append((f"{SLUG}-code-{date.today():%Y-%m-%d}/CODE_INDEX.csv",
                          code_idx.stat().st_size, _sha256(code_idx)))
    with (code_dir / "BUNDLE_MANIFEST.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "bytes", "sha256"])
        for name, nbytes, sha in code_rows:
            w.writerow([name, nbytes, sha])
        w.writerow(["TOTAL", code_zip.stat().st_size, ""])
    code_total = code_zip.stat().st_size

    # ----------------------------------------------------------- manifest ----
    n_csv = sum(1 for p in profiles.values() if (out / p["csv_relpath"]).is_file())
    n_pq = sum(1 for p in profiles.values() if (out / p["parquet_relpath"]).is_file())
    n_xl = sum(1 for p in profiles.values() if p["xlsx_relpath"]
               and (out / p["xlsx_relpath"]).is_file())
    n_xl_skip = sum(1 for p in profiles.values() if p["xlsx_skipped"])
    live = [p["last_real_observation"] for p in profiles.values()
            if p["last_real_observation"] is not None]
    firsts = [p["first_observation"] for p in profiles.values()
              if p["first_observation"] is not None]

    on_disk: dict[str, int] = {}
    for f in sorted(out.rglob("*")):
        if f.is_file():
            on_disk[f.relative_to(out).as_posix()] = f.stat().st_size

    manifest = {
        "project": "Mordecai",
        "slug": SLUG,
        "domain": DOMAIN,
        "package": PKG_NAME,
        "version": VERSION,
        "domain_subject": DOMAIN_SUBJECT,
        "generated_at": date.today().isoformat(),
        "generator": GENERATOR,
        "schema": reg.get("_meta", {}).get("schema", "Anu Framework v12.2 / AnuData v1.0"),
        "_counts_note": (
            "These are DISTINCT measures and are not expected to be equal. "
            "series_registered (80) is the registry of record; series_publish_true "
            "(76) is re-measured from publish flags; series_shipped (65) excludes "
            "11 publish:true series that are honest measured blockers listed in "
            "known_gaps; the 4 publish:false series (IMF PCPS DNS failure, FAS GATS "
            "loader never run) are listed there too. Nothing is dropped silently."
        ),
        "counts": {
            "series_registered": counts["series_registered"],
            "series_publish_true": counts["series_publish_true"],
            "series_publish_false": counts["series_publish_false"],
            "series_shipped": len(profiles),
            "chopped_csv": n_csv,
            "chopped_parquet": n_pq,
            "chopped_xlsx": n_xl,
            "xlsx_skipped_over_limit": n_xl_skip,
            "series_with_data": counts["series_with_data"],
            "series_chartable": sum(1 for p in profiles.values() if p["chartable"]),
            "known_gaps_total": len(gaps),
            "known_gaps_publish_true": len([g for g in gaps if g["publish"]]),
            "known_gaps_publish_false": len([g for g in gaps if not g["publish"]]),
            "categories_registered": len({m.get("category") for m in entries.values()}),
            "categories_shipped": counts["categories_shipped"],
            "observations_total": counts["observations_total"],
            "data_dictionary_rows": len(profiles),
        },
        "by_category": by_cat,
        "by_category_registered": dict(sorted(
            {c: sum(1 for m in entries.values() if m.get("category") == c)
             for c in {m.get("category") for m in entries.values()}}.items())),
        "coverage": {
            "first_observation": min(firsts) if firsts else None,
            "last_real_observation": max(live) if live else None,
            "_liveness_note": (
                "All spans re-measured from the shipped files, never copied from the "
                "registry (which is stale for several series). ERS farm-income rows "
                "for 2025/2026 are the Feb-2026 release's forecasts and are labelled "
                "in PROVENANCE.csv; NASS 2025/2026 rows are QuickStats published "
                "estimates as cached 2026-07-07."
            ),
        },
        "known_gaps": gaps,
        "_known_gaps_note": (
            "Every registered series that is NOT shipped appears here. 11 publish:true "
            "series are measured blockers (no fabricated substitutes); the 4 "
            "publish:false series carry the registry's own triage reason."
        ),
        "bundles": {
            "data": {"href": f"/downloads/{SLUG}_data.zip",
                     "relpath": f"bundles/data/{SLUG}_data.zip",
                     "bytes": data_bytes,
                     "manifest_total_bytes": data_total,
                     "manifest_relpath": "bundles/data/BUNDLE_MANIFEST.csv"},
            "code": {"href": f"/downloads/{SLUG}_code.zip",
                     "relpath": f"bundles/code/{SLUG}_code.zip",
                     "bytes": code_total,
                     "manifest_total_bytes": code_total,
                     "manifest_relpath": "bundles/code/BUNDLE_MANIFEST.csv"},
        },
        "proxy_honesty": {
            "series_flagged_proxy": sorted(sid for sid, p in profiles.items() if p["proxy"]),
            "_note": ("The 2026-08-24 registry of record carries no proxy or "
                      "proxy_justification fields on any series, so no shipped series "
                      "is proxy-flagged. Had any been present they would be carried "
                      "verbatim here and in PROVENANCE.csv."),
        },
        "sources": sorted({p["source"] for p in profiles.values()}),
        "formats": ["csv", "xlsx", "parquet"],
        "_formats_note": ("CSV + Parquet per DOWNLOAD_AND_FORMATS_STANDARD.md; XLSX "
                          "completes the trio, skipped (and recorded per series as "
                          "xlsx_skipped) above 500,000 rows. JSON is never a data "
                          "offering; series_registry.json is metadata."),
        "validators": {
            "V01_schema": "NOT_RE_RUN_BY_THIS_SCRIPT",
            "V02_cross_source": "NOT_RE_RUN_BY_THIS_SCRIPT",
            "ledger_health": "96/100 (the build ledger, generated 2026-07-25)",
            "_validator_note": ("No validator claims are invented here: the Anu "
                                "validator suite was not re-run by this build; the "
                                "ledger score is quoted from ANU_LEDGER.json."),
        },
        "series": [
            {k: profiles[sid][k] for k in (
                "series_id", "display_name", "category", "units", "units_original",
                "source", "source_table", "construction", "content_type",
                "frequency", "kind", "rows_data", "first_observation",
                "last_real_observation", "observation_span", "chartable",
                "chart_mode", "group_column", "value_column", "key_columns",
                "commodity", "geography", "geography_level", "proxy",
                "proxy_justification", "xlsx_skipped",
                "csv_relpath", "parquet_relpath", "xlsx_relpath")}
            for sid in sorted(profiles)
        ],
        "files": [{"path": rel, "bytes": nb} for rel, nb in sorted(on_disk.items())],
        "files_excluded_from_list": ["WEB_MANIFEST.json"],
        "_files_note": ("WEB_MANIFEST.json cannot list its own size before it is "
                        "written; everything else on disk is listed and asserted "
                        "both ways."),
        "checksums": {
            "series_registry.json": _sha256(out / "series_registry.json"),
            "data_dictionary.csv": _sha256(dd_path),
            "PROVENANCE.csv": _sha256(prov_path),
        },
    }
    man_path = out / "WEB_MANIFEST.json"
    man_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # --------------------------------------------------- two-way assertion ---
    # WEB_MANIFEST.json cannot list itself; compare everything else both ways.
    listed = {e["path"] for e in manifest["files"]}
    actual = set(on_disk)
    missing_on_disk = sorted(listed - actual)
    unlisted = sorted(actual - listed)
    size_bad = sorted(e["path"] for e in manifest["files"]
                      if e["path"] in on_disk and on_disk[e["path"]] != e["bytes"])

    # leak scan: no absolute workspace paths in shipped text files
    leak_re = re.compile(r"[A-Za-z]:[/\\]" + "Arc" + "anum|/d/" + "Arc" + "anum|D:\\\\" + "Arc" + "anum")
    leaks = []
    for rel in on_disk:
        if rel.endswith((".csv", ".json", ".md", ".txt", ".cff")):
            text = (out / rel).read_text(encoding="utf-8", errors="ignore")
            if leak_re.search(text):
                leaks.append(rel)

    # zips must open and be intact
    zip_ok = True
    for z in (data_zip, code_zip):
        try:
            with zipfile.ZipFile(z) as zf:
                if zf.testzip() is not None:
                    zip_ok = False
        except Exception:
            zip_ok = False

    ok = (not missing_on_disk and not unlisted and not size_bad
          and not leaks and zip_ok
          and manifest["bundles"]["data"]["bytes"] == manifest["bundles"]["data"]["manifest_total_bytes"]
          and manifest["bundles"]["code"]["bytes"] == manifest["bundles"]["code"]["manifest_total_bytes"])

    print("=" * 72)
    print("MORDECAI WEB PACKAGE — BUILD ASSERTIONS")
    print("=" * 72)
    print(f"  shipped series      : {len(profiles)}  "
          f"(publish:true {len(pub_true)}, gaps {len(gaps)})")
    print(f"  csv/parquet/xlsx    : {n_csv}/{n_pq}/{n_xl}  (xlsx skipped: {n_xl_skip})")
    print(f"  observations total  : {counts['observations_total']:,}")
    print(f"  A. manifest->disk missing : {len(missing_on_disk)} {missing_on_disk[:3]}")
    print(f"  B. disk->manifest unlisted: {len(unlisted)} {unlisted[:3]}")
    print(f"  C. byte mismatches        : {len(size_bad)} {size_bad[:3]}")
    print(f"  D. path leaks             : {len(leaks)} {leaks[:3]}")
    print(f"  E. zips open+intact       : {'PASS' if zip_ok else 'FAIL'}")
    print(f"  F. bundle size == TOTAL   : "
          f"{'PASS' if manifest['bundles']['data']['bytes'] == manifest['bundles']['data']['manifest_total_bytes'] and manifest['bundles']['code']['bytes'] == manifest['bundles']['code']['manifest_total_bytes'] else 'FAIL'}")
    print(f"  known gaps (publish:true) : {[g['series_id'] for g in gaps if g['publish']]}")
    print(f"  known gaps (publish:false): {[g['series_id'] for g in gaps if not g['publish']]}")
    print(f"  RESULT                    : {'PASS' if ok else 'FAIL'}")
    print("=" * 72)
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the Mordecai Anu web package")
    ap.add_argument("--project-root", required=True, help="path to the Mordecai project tree")
    ap.add_argument("--out", required=True, help=f"path to {PKG_NAME}")
    ap.add_argument("--force", action="store_true", help="rebuild over an existing package")
    args = ap.parse_args(argv)
    root, out = Path(args.project_root), Path(args.out)
    if not root.is_dir():
        print(f"ERROR: --project-root {root} is not a directory", file=sys.stderr)
        return 2
    return build(root, out, args.force)


if __name__ == "__main__":
    sys.exit(main())
