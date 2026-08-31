#!/usr/bin/env python3
"""
V06_registry_contract.py — registry-vs-output contract validator.

Checks the anu package against series_registry.json (the ANU_REPLICATION_TEMPLATE
"validator" contract, layered on the project's V01-V05 data validators):

  1. Structure  — series count, unique IDs, required fields, counts block
                  consistency, quality statuses, publish/quality coherence.
  2. Files      — every verified series' file_path exists under anu/data/.
  3. Content    — per-series extraction (mapping table below): row presence,
                  year coverage vs the registry's declared observation window,
                  value sanity (non-null, plausible range).
  4. Regression — the World Bank monthly panel must span more than one month
                  per year (guards the L09 "YYYYMmm" month-collapse fix).

known_issues series are NOT data-checked: they are documented gaps. The
validator exits non-zero on any FAIL.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

PKG = Path(__file__).resolve().parents[1]          # anu/
REGISTRY = PKG / "series_registry.json"
DATA = PKG / "data"

FAILS: list[str] = []
WARNS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"  FAIL  {msg}")


def warn(msg: str) -> None:
    WARNS.append(msg)
    print(f"  WARN  {msg}")


# ---------------------------------------------------------------------------
# per-series extraction rules
#   file   : path under data/
#   where  : {column: value-or-tuple} equality filter (None = no filter)
#   year   : column holding the year (or a date column named via date_col)
#   value  : value column for sanity checks
# ---------------------------------------------------------------------------
WB_NAMES = {
    "D800": "Maize", "D801": "Wheat, US HRW", "D802": "Rice, Thai 5%",
    "D803": "Soybeans", "D804": "Soybean oil", "D805": "Sugar, world",
    "D806": "Coffee, Arabica", "D807": "Cotton, A Index",
    "D808": "Banana, Europe", "D809": "Beef **",
}
FAO_YIELD_ITEMS = {
    "D400": "Maize", "D401": "Wheat", "D402": "Rice, paddy",
    "D403": "Soybeans", "D404": "Barley",
}
FAO_PROD_ITEMS = {
    "D405": "Maize", "D406": "Wheat", "D407": "Rice, paddy", "D408": "Soybeans",
}
FI_VARS = {
    "D600": "Cash receipts value, all commodities , all",
    "D601": "Net cash income",
    "D602": "Net farm income",
    "D603": "Production expenses, all, incl. operator dwellings",
    "D604": "Value of government payments, total",
}
TRADE = {
    "D900": ("USA", "export"), "D901": ("USA", "import"),
    "D902": ("China", "export"), "D903": ("Brazil", "export"),
}
YIELD_COMMODITY = {
    "D001": "CORN", "D006": "SOYBEANS", "D011": "WHEAT",
    "D016": "COTTON", "D021": "RICE", "D026": "HAY",
}


def rules_for(s: dict) -> dict | None:
    sid, cat = s["series_id"], s["category"]
    if cat == "nass_crops":
        fp = s.get("file_path", "")
        if "panel_yields_us" in fp:
            return {"file": fp, "where": {"commodity": YIELD_COMMODITY[sid]},
                    "year": "year", "value": "yield_tha", "vmin": 0, "vmax": 50}
        if fp.endswith(".json"):
            return {"file": fp, "json": True}
        stat = {
            "production": "PRODUCTION", "area_planted": "AREA PLANTED",
            "area_harvested": "AREA HARVESTED", "price": "PRICE RECEIVED",
            "yield": "YIELD",
        }.get(s.get("statistic_type", ""), None)
        w = {"statisticcat_desc": stat} if stat else {}
        return {"file": fp, "where": w, "year": "year", "value": "Value"}
    if cat == "nass_livestock":
        return {"file": s["file_path"], "json": True}
    if cat == "fao_production":
        if sid in FAO_YIELD_ITEMS:
            return {"file": s["file_path"],
                    "where": {"item": FAO_YIELD_ITEMS[sid], "element": "yield_hg_ha"},
                    "year": "year", "value": "value", "vmin": 0}
        return {"file": s["file_path"],
                "where": {"item": FAO_PROD_ITEMS[sid], "element": "production_tonnes"},
                "year": "year", "value": "value", "vmin": 0}
    if cat == "fao_trade":
        elem = "export_quantity" if sid == "D409" else "import_quantity"
        return {"file": s["file_path"], "where": {"element": elem},
                "year": "year", "value": "value", "vmin": 0}
    if cat == "ers_farm_income":
        return {"file": s["file_path"], "where": {"variable": FI_VARS[sid]},
                "year": "year", "value": "value"}
    if cat == "ers_productivity":
        return {"file": s["file_path"],
                "where": {"attribute": "Total factor productivity (TFP)"},
                "year": "year", "value": "value", "vmin": 0}
    if cat == "wb_commodities":
        return {"file": s["file_path"], "where": {"series": WB_NAMES[sid]},
                "date": "date", "value": "value", "vmin": 0}
    if cat == "ewg_subsidies":
        # per-program/metric decomposition lives in the site package builder;
        # here the panel is checked at file level (presence, years, values)
        return {"file": s["file_path"], "where": {}, "year": "year",
                "value": "value", "vmin": 0}
    if cat == "comtrade_agricultural":
        rep, flow = TRADE[sid]
        return {"file": s["file_path"], "where": {"reporter": rep, "flow": flow},
                "year": "year", "value": "value_usd", "vmin": 0}
    return None


def check_series(s: dict) -> None:
    sid = s["series_id"]
    q = s.get("quality", {})
    if q.get("status") != "verified":
        if not q.get("notes"):
            fail(f"{sid}: known_issues series without notes")
        if s.get("publish") is False and q.get("status") != "known_issues":
            fail(f"{sid}: publish:false but quality.status != known_issues")
        return

    rule = rules_for(s)
    if rule is None:
        warn(f"{sid}: no extraction rule; skipped content check")
        return
    path = DATA / rule["file"].removeprefix("data/")
    if not path.exists():
        fail(f"{sid}: file missing: {rule['file']}")
        return

    if rule.get("json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            n = len(payload.get("data", payload)) if isinstance(payload, dict) else len(payload)
            if n <= 0:
                fail(f"{sid}: JSON payload empty ({rule['file']})")
        except Exception as e:  # noqa: BLE001
            fail(f"{sid}: unreadable JSON {rule['file']}: {e}")
        return

    try:
        df = pd.read_csv(path, low_memory=False)
    except Exception as e:  # noqa: BLE001
        fail(f"{sid}: unreadable {rule['file']}: {e}")
        return
    where = rule.get("where") or {}
    sub = df
    missing_filter = False
    for col, val in where.items():
        if val is None:
            continue
        if col not in df.columns:
            warn(f"{sid}: filter column '{col}' absent in {rule['file']}; file-level check only")
            missing_filter = True
            break
        sub = sub[sub[col].astype(str) == str(val)]
    if missing_filter:
        sub = df
    if len(sub) == 0:
        fail(f"{sid}: 0 rows after filter {where} in {rule['file']}")
        return

    # year / date coverage
    if rule.get("date"):
        dt = pd.to_datetime(sub[rule["date"]], errors="coerce")
        yrs = dt.dt.year.dropna()
        months = dt.dt.month.dropna()
        if dt.isna().all():
            fail(f"{sid}: no parseable dates in {rule['file']}")
        else:
            if months.nunique() < 2:
                fail(f"{sid}: monthly series has a single distinct month "
                     f"({months.max()}) -- L09 month-collapse regression")
    else:
        yrs = pd.to_numeric(sub.get(rule["year"]), errors="coerce").dropna()

    if len(yrs):
        obs_s, obs_e = s.get("observation_start"), s.get("observation_end")
        if obs_s and yrs.min() > obs_s:
            fail(f"{sid}: first year {int(yrs.min())} later than declared start {obs_s}")
        if obs_e and yrs.max() < obs_e - 1:
            fail(f"{sid}: last year {int(yrs.max())} earlier than declared end {obs_e}")

    vc = rule.get("value")
    if vc and vc in sub.columns:
        vals = pd.to_numeric(sub[vc], errors="coerce")
        if vals.notna().sum() == 0:
            fail(f"{sid}: value column '{vc}' all-null in {rule['file']}")
        else:
            vmax = rule.get("vmax")
            # Silage yields (unit_original 'tons/ac', fresh matter) legitimately
            # convert above 50 t/ha; cap silage rows at 80 (same rule as V01).
            if (vc == "yield_tha" and vmax is not None
                    and "unit_original" in sub.columns):
                _sil = sub["unit_original"].astype(str).str.strip() == "tons/ac"
                _v = vals.dropna()
                _sil = _sil.reindex(_v.index, fill_value=False)
                over = ((_v > vmax) & ~_sil).sum() + ((_v > 80) & _sil).sum()
                if rule.get("vmin") is not None and (_v < rule["vmin"]).any():
                    fail(f"{sid}: values below {rule['vmin']} in {rule['file']}")
                if over:
                    fail(f"{sid}: {int(over)} values above cap in {rule['file']}")
            else:
                if rule.get("vmin") is not None and (vals.dropna() < rule["vmin"]).any():
                    fail(f"{sid}: values below {rule['vmin']} in {rule['file']}")
                if vmax is not None and (vals.dropna() > vmax).any():
                    fail(f"{sid}: values above {vmax} in {rule['file']}")


def main() -> int:
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    series = reg["series"]
    counts = reg.get("counts", {})

    print("=" * 64)
    print("V06 REGISTRY CONTRACT VALIDATION")
    print("=" * 64)

    # 1. structure
    ids = [s["series_id"] for s in series]
    if len(ids) != len(set(ids)):
        fail("duplicate series_ids in registry")
    for s in series:
        for field in ("display_name", "units", "source", "frequency",
                      "observation_start", "observation_end", "quality"):
            if not s.get(field):
                fail(f"{s['series_id']}: missing {field}")
    n_ver = sum(1 for s in series if s["quality"]["status"] == "verified")
    n_gap = sum(1 for s in series if s["quality"]["status"] == "known_issues")
    bad_status = [s["series_id"] for s in series
                  if s["quality"]["status"] not in ("verified", "known_issues")]
    if bad_status:
        fail(f"non-canonical quality.status: {bad_status}")
    if counts.get("primary_D") != len(series):
        fail(f"counts.primary_D {counts.get('primary_D')} != {len(series)} series")
    if counts.get("shipped") != n_ver or counts.get("known_gaps") != n_gap:
        fail(f"counts block ({counts.get('shipped')}/{counts.get('known_gaps')}) "
             f"!= quality census ({n_ver}/{n_gap})")
    print(f"structure: {len(series)} series = {n_ver} verified + {n_gap} known_issues")

    # 2-4. files, content, regression
    for s in series:
        check_series(s)

    # script + DPR references resolve
    for s in series:
        for sc in s.get("scripts", []):
            if not (PKG / "scripts" / sc).exists():
                fail(f"{s['series_id']}: script {sc} not in scripts/")
        dpr = s.get("dpr_reference")
        if dpr and not (PKG / "dpr" / dpr).exists():
            fail(f"{s['series_id']}: DPR {dpr} not in dpr/")

    print("=" * 64)
    print(f"PASS-checks complete | FAIL: {len(FAILS)} | WARN: {len(WARNS)}")
    if FAILS:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
