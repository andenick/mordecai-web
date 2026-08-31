#!/usr/bin/env python3
"""
L02_nass_livestock.py — Download US livestock & farm economics data from USDA NASS QuickStats API.

Fetches inventory, production, price, sales, and slaughter data for major
livestock commodities at national and state levels, 1867–present.

Also fetches farm real estate (land values, cash rents) from sector_desc=ECONOMICS
for M03 (farm consolidation) analysis.

Caches raw JSON responses to data/raw/nass/ with date stamps.
Saves per-commodity CSVs plus one combined nass_livestock_all.csv.

API: https://quickstats.nass.usda.gov/api/api_GET/
Key: free key from https://quickstats.nass.usda.gov/api -- set NASS_API_KEY
Rate limit: ~5 req/s; API returns max 50,000 records per call.

Filepath Safety: pathlib.Path throughout.  Forward slashes.  No backslash strings.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Paths (ALL pathlib — Filepath Safety Rule)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "nass"
PROCESSED_DIR = ROOT / "data" / "processed"

# Ensure cache + output directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# API configuration
# ---------------------------------------------------------------------------
API_KEY = os.environ.get("NASS_API_KEY", "")
if not API_KEY:
    raise SystemExit(
        "NASS_API_KEY is not set. Get a free key at "
        "https://quickstats.nass.usda.gov/api and export it as NASS_API_KEY."
    )
BASE_URL = "https://quickstats.nass.usda.gov/api/api_GET/"
COUNTS_URL = "https://quickstats.nass.usda.gov/api/get_counts/"

# ---------------------------------------------------------------------------
# Query parameters — Livestock (sector: ANIMALS & PRODUCTS)
# ---------------------------------------------------------------------------
LIVESTOCK_COMMODITIES = [
    "CATTLE",
    "COWS",
    "CALVES",
    "HOGS",
    "BROILERS",
    "TURKEYS",
    "SHEEP",
    "MILK",
]

LIVESTOCK_STATISTICS = [
    "INVENTORY",
    "PRODUCTION",
    "PRICE RECEIVED",
    "SALES",
    "SLAUGHTERED",
]

# Farm Economics (sector: ECONOMICS)
ECON_COMMODITIES = [
    "AG LAND",   # land values
    "RENT",      # cash rents
]

ECON_STATISTICS = [
    "SALES",
    "AREA",
]

AGG_LEVELS = ["NATIONAL", "STATE"]

# Fixed params — livestock
LIVESTOCK_BASE_PARAMS: dict[str, str] = {
    "source_desc": "SURVEY",
    "sector_desc": "ANIMALS & PRODUCTS",
    "domain_desc": "TOTAL",
    "year__GE": "1867",
    "format": "JSON",
}

# Fixed params — economics
ECON_BASE_PARAMS: dict[str, str] = {
    "source_desc": "SURVEY",
    "sector_desc": "ECONOMICS",
    "domain_desc": "TOTAL",
    "year__GE": "1867",
    "format": "JSON",
}

# ---------------------------------------------------------------------------
# Rate-limiting / retry
# ---------------------------------------------------------------------------
SLEEP_SECONDS = 0.35  # ~3 req/s — safe margin below 5 req/s cap
MAX_RETRIES = 3

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_counts(params: dict[str, str]) -> int:
    """Pre-flight: get expected record count for a query."""
    counts_params = {k: v for k, v in params.items() if k != "format"}
    counts_params["key"] = API_KEY
    time.sleep(0.15)
    try:
        resp = requests.get(COUNTS_URL, params=counts_params, timeout=30)
        if resp.status_code == 403:
            print(f"\n    [RATE-LIMIT] get_counts 403", end="")
            return -1
        resp.raise_for_status()
        data = resp.json()
        return int(data.get("count", 0))
    except Exception as exc:
        print(f"\n    [WARN] get_counts failed: {exc}", end="")
        return -1


def fetch_with_retry(
    params: dict[str, str],
) -> tuple[dict[str, Any] | None, int]:
    """Fetch JSON from the NASS API with retries.

    Returns (data, status_code).  status_code 0 = unknown failure,
    200 = success, 413 = payload too large (non-retryable), 403 = forbidden.
    """
    params["key"] = API_KEY
    url = BASE_URL
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, params=params, timeout=60)
            # 413 Payload Too Large — not retryable, stop immediately
            if resp.status_code == 413:
                return None, 413
            # 403 Forbidden — likely rate-limit, back off
            if resp.status_code == 403:
                wait = 2 ** attempt
                print(f"\n    [403] backoff {wait}s (attempt {attempt})", end="")
                time.sleep(wait)
                continue
            # 429 Rate-limited
            if resp.status_code == 429:
                wait = 2 ** attempt
                print(f"\n    [429] sleeping {wait}s (attempt {attempt})", end="")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict) and "data" in data:
                return data, 200
            else:
                print(f"  Unexpected response shape: {list(data.keys())[:5]}")
                return data, 200
        except requests.exceptions.RequestException as exc:
            if attempt == MAX_RETRIES:
                print(f"\n    [FAIL] {exc}", end="")
                return None, 0
            time.sleep(2 ** attempt)

    return None, 0


def cache_key(commodity: str, statistic: str, suffix: str = "") -> Path:
    """Cache filename with date stamp."""
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    fname = f"nass_{commodity}_{statistic}{suffix}_{today}.json"
    # sanitise: replace spaces / slashes with underscores
    fname = fname.replace(" ", "_").replace("/", "_").replace("&", "_")
    return DATA_DIR / fname


def _cache_and_continue(commodity: str, statistic: str, data: dict) -> Path:
    """Write raw JSON to cache."""
    path = cache_key(commodity, statistic)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def _year_range(df: pd.DataFrame) -> str:
    """Return year range string for a DataFrame."""
    if df.empty:
        return "N/A"
    year_col = "year" if "year" in df.columns else None
    if year_col:
        years = pd.to_numeric(df[year_col], errors="coerce")
        return f"{int(years.min())}–{int(years.max())}"
    return "N/A"


def fetch_chunk_with_split(
    commodity: str,
    stat: str,
    agg: str,
    base_params: dict[str, str],
) -> list[pd.DataFrame]:
    """Fetch one commodity x stat x agg query.

    On 413 (payload too large), binary-split by year.  For STATE-level
    queries that hit 413, pre-flight a single recent year first — if that
    also 413s, the per-year data is too dense and we skip immediately.
    """
    params = {
        **base_params,
        "commodity_desc": commodity,
        "statisticcat_desc": stat,
        "agg_level_desc": agg,
    }

    print(f"  {stat:<20s} {agg:<8s} ...", end="", flush=True)

    # Try single fetch first
    data, status = fetch_with_retry(params)
    if status == 413:
        # Payload too large for the full range.
        # For STATE: pre-flight test a single recent year before attempting
        # the full binary split (saves hundreds of doomed API calls).
        if agg == "STATE":
            test_params = {**params, "year__GE": "2023", "year__LE": "2023"}
            _, test_status = fetch_with_retry(test_params)
            if test_status == 413:
                print(" 413 (per-year too dense — skipping)")
                return []

        # Try binary split by year (per-year queries fit)
        print(" 413, splitting by year ...")
        frames = _binary_split_fetch(commodity, stat, agg, params, 1867, 2026)
        if frames:
            return frames
        print("    [SKIP] all splits failed")
        return []

    if data is not None:
        records = data.get("data", [])
        if not records:
            print(" 0 rows")
            return []

        # Check for embedded API errors in 200 responses
        if isinstance(data, dict) and "error" in data:
            err_msg = str(data.get("error", []))
            if "invalid" in err_msg.lower() or "not found" in err_msg.lower():
                print(f" API error: {err_msg[:80]}")
                return []

        df = pd.DataFrame(records)
        cache_path = _cache_and_continue(commodity, f"{stat}_{agg}", data)
        yr = _year_range(df)
        print(f" {len(df)} rows -> {cache_path.name}  [{yr}]")
        return [df]

    # Other failure
    print(" FAILED")
    return []


def _binary_split_fetch(
    commodity: str,
    stat: str,
    agg: str,
    params: dict[str, str],
    yr_min: int,
    yr_max: int,
    depth: int = 0,
) -> list[pd.DataFrame]:
    """Binary-split a year range.  Returns empty list if even single-year queries
    exceed the API payload limit (common for STATE-level livestock inventory).

    Depth-limited to prevent runaway splits when every sub-range hits 413.
    """
    # Global depth guard — stop splitting after depth 6 (64-way split)
    if depth > 6:
        print(f"    [HALT] max split depth at {yr_min}-{yr_max}")
        return []

    if yr_min > yr_max:
        return []

    # Single year — can't split further
    if yr_min == yr_max:
        chunk_params = {**params, "year__GE": str(yr_min), "year__LE": str(yr_max)}
        data, status = fetch_with_retry(chunk_params)
        if status == 413:
            print(f"    {yr_min}: 413")
            return []
        if data is None:
            print(f"    {yr_min}: FAILED")
            return []
        records = data.get("data", [])
        df = pd.DataFrame(records) if records else pd.DataFrame()
        cache_path = _cache_and_continue(
            commodity, f"{stat}_{agg}_{yr_min}_{yr_min}", data
        )
        yr = _year_range(df)
        print(f"    {yr_min}: {len(df)} rows -> {cache_path.name}  [{yr}]")
        return [df]

    # Try this range
    chunk_params = {**params, "year__GE": str(yr_min), "year__LE": str(yr_max)}
    data, status = fetch_with_retry(chunk_params)
    if data is not None:
        records = data.get("data", [])
        df = pd.DataFrame(records) if records else pd.DataFrame()
        cache_path = _cache_and_continue(
            commodity, f"{stat}_{agg}_{yr_min}_{yr_max}", data
        )
        yr = _year_range(df)
        print(f"    {yr_min}-{yr_max}: {len(df)} rows -> {cache_path.name}  [{yr}]")
        return [df]

    # 413 — split in half.  If range is small, try a few sample years first.
    if yr_max - yr_min <= 3:
        # Tiny range still too large — per-year data is too dense; try each
        # year individually, but skip the rest after 2 consecutive 413s
        frames: list[pd.DataFrame] = []
        consecutive_413 = 0
        for yr in range(yr_min, yr_max + 1):
            single_params = {**params, "year__GE": str(yr), "year__LE": str(yr)}
            sdata, sstatus = fetch_with_retry(single_params)
            if sstatus == 413:
                print(f"    {yr}: 413")
                consecutive_413 += 1
                if consecutive_413 >= 2:
                    print("    ... (skipping remaining — per-year data too dense)")
                    break
                continue
            consecutive_413 = 0
            if sdata is None:
                print(f"    {yr}: FAILED")
                continue
            records = sdata.get("data", [])
            df = pd.DataFrame(records) if records else pd.DataFrame()
            cache_path = _cache_and_continue(
                commodity, f"{stat}_{agg}_{yr}_{yr}", sdata
            )
            yr_str = _year_range(df)
            print(f"    {yr}: {len(df)} rows -> {cache_path.name}  [{yr_str}]")
            if len(df):
                frames.append(df)
            time.sleep(SLEEP_SECONDS)
        return frames

    # Large range — split in half
    time.sleep(SLEEP_SECONDS)  # pause before split children to avoid 403s
    mid = (yr_min + yr_max) // 2
    left = _binary_split_fetch(commodity, stat, agg, params, yr_min, mid, depth + 1)
    right = _binary_split_fetch(commodity, stat, agg, params, mid + 1, yr_max, depth + 1)
    return left + right


# ---------------------------------------------------------------------------
# Main download loop
# ---------------------------------------------------------------------------

def download_sector(
    sector_label: str,
    commodities: list[str],
    statistics: list[str],
    base_params: dict[str, str],
) -> tuple[list[pd.DataFrame], list[dict[str, Any]]]:
    """Download all commodity × stat × agg_level combos for one sector."""
    all_frames: list[pd.DataFrame] = []
    summary_rows: list[dict[str, Any]] = []

    for commodity in commodities:
        print(f"\n--- {commodity} ---")
        commodity_frames: list[pd.DataFrame] = []

        for stat in statistics:
            for agg in AGG_LEVELS:
                frames = fetch_chunk_with_split(commodity, stat, agg, base_params)

                if not frames:
                    summary_rows.append({
                        "sector": sector_label,
                        "commodity": commodity,
                        "statistic": stat,
                        "agg_level": agg,
                        "records": 0,
                        "years_covered": "",
                        "status": "empty_or_failed",
                    })
                    continue

                n_total = sum(len(f) for f in frames)
                yr_range = _year_range(pd.concat(frames, ignore_index=True))
                summary_rows.append({
                    "sector": sector_label,
                    "commodity": commodity,
                    "statistic": stat,
                    "agg_level": agg,
                    "records": n_total,
                    "years_covered": yr_range,
                    "status": "ok",
                })
                commodity_frames.extend(frames)
                time.sleep(SLEEP_SECONDS)

        # Per-commodity CSV
        if commodity_frames:
            comm_df = pd.concat(commodity_frames, ignore_index=True)
            comm_csv = PROCESSED_DIR / f"nass_livestock_{commodity}.csv"
            comm_df.to_csv(comm_csv, index=False)
            print(f"  -> {len(comm_df)} rows written to {comm_csv.name}")
            all_frames.append(comm_df)

    return all_frames, summary_rows


def main() -> int:
    print("=" * 70)
    print("L02_nass_livestock — USDA NASS QuickStats Livestock Data Download")
    print(f"Start: {datetime.now().isoformat()}")
    print(f"Livestock commodities: {len(LIVESTOCK_COMMODITIES)}")
    print(f"  Statistics: {LIVESTOCK_STATISTICS}")
    print(f"Econ commodities: {len(ECON_COMMODITIES)}")
    print(f"  Statistics: {ECON_STATISTICS}")
    print(f"Agg levels: {len(AGG_LEVELS)}  |  Cache: {DATA_DIR}")
    print("=" * 70)

    all_frames: list[pd.DataFrame] = []
    all_summaries: list[dict[str, Any]] = []

    # ---- Phase 1: Livestock (ANIMALS & PRODUCTS) ----
    print("\n" + "=" * 50)
    print("PHASE 1: Animals & Products")
    print("=" * 50)

    livestock_frames, livestock_summary = download_sector(
        "ANIMALS & PRODUCTS",
        LIVESTOCK_COMMODITIES,
        LIVESTOCK_STATISTICS,
        LIVESTOCK_BASE_PARAMS,
    )
    all_frames.extend(livestock_frames)
    all_summaries.extend(livestock_summary)

    # ---- Phase 2: Farm Economics (ECONOMICS) ----
    print("\n" + "=" * 50)
    print("PHASE 2: Economics (Land Values & Rents)")
    print("=" * 50)

    econ_frames, econ_summary = download_sector(
        "ECONOMICS",
        ECON_COMMODITIES,
        ECON_STATISTICS,
        ECON_BASE_PARAMS,
    )
    all_frames.extend(econ_frames)
    all_summaries.extend(econ_summary)

    # ---- Combined CSV ----
    print("\n--- Combined ---")
    if all_frames:
        combined = pd.concat(all_frames, ignore_index=True)
        combined_csv = PROCESSED_DIR / "nass_livestock_all.csv"
        combined.to_csv(combined_csv, index=False)
        print(f"  {len(combined):,} total rows -> {combined_csv.name}")
    else:
        print("  No data retrieved — nothing to combine.")

    # ---- Summary table ----
    print("\n--- Summary ---")
    summary_df = pd.DataFrame(all_summaries)
    # Print compact
    print(summary_df[["sector", "commodity", "statistic", "agg_level", "records",
                       "years_covered"]].to_string(index=False))

    summary_path = PROCESSED_DIR / "nass_livestock_summary.csv"
    summary_df.to_csv(summary_path, index=False)
    print(f"\nSummary saved to {summary_path.name}")

    # ---- Grand totals ----
    ok_rows = summary_df[summary_df["status"] == "ok"]
    print(f"\nTotal records: {ok_rows['records'].sum():,}")
    print(f"Successful queries: {len(ok_rows)}")
    print(f"Empty/failed queries: {len(summary_df) - len(ok_rows)}")

    print(f"\nEnd: {datetime.now().isoformat()}")
    return 0


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sys.exit(main())