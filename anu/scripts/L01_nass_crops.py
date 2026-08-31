#!/usr/bin/env python3
"""
L01_nass_crops.py — Download US crop production data from USDA NASS QuickStats API.

Fetches yield, production, acreage (planted/harvested), and price-received data
for major commodities at national and state levels, 1866–present.

Caches raw JSON responses to data/raw/nass/ with date stamps.
Saves per-commodity CSVs plus one combined nass_crops_all.csv.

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
# Query parameters
# ---------------------------------------------------------------------------
COMMODITIES = ["CORN", "SOYBEANS", "WHEAT", "COTTON", "HAY", "RICE"]

STATISTICS = [
    "YIELD",
    "PRODUCTION",
    "AREA PLANTED",
    "AREA HARVESTED",
    "PRICE RECEIVED",
]

AGG_LEVELS = ["NATIONAL", "STATE"]

# Fixed params for every request
BASE_PARAMS: dict[str, str] = {
    "source_desc": "SURVEY",
    "sector_desc": "CROPS",
    "domain_desc": "TOTAL",
    "year__GE": "1866",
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
    time.sleep(0.15)  # gentle pace for counts endpoint
    try:
        resp = requests.get(COUNTS_URL, params=counts_params, timeout=30)
        if resp.status_code == 403:
            # Rate-limited — treat as unknown, let caller decide
            print(f"\n    [RATE-LIMIT] get_counts 403", end="")
            return -1
        resp.raise_for_status()
        data = resp.json()
        return int(data.get("count", 0))
    except Exception as exc:
        print(f"\n    [WARN] get_counts failed: {exc}", end="")
        return -1  # sentinel — let the real request decide


def fetch_with_retry(params: dict[str, str]) -> tuple[dict[str, Any] | None, str]:
    """Fetch JSON from the NASS API with retries.  Returns (data, cache_stem)."""
    params["key"] = API_KEY
    url = BASE_URL
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, params=params, timeout=60)
            if resp.status_code == 429:
                wait = 2 ** attempt
                print(f"  Rate-limited — sleeping {wait}s (attempt {attempt})")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict) and "data" in data:
                return data, ""
            else:
                print(f"  Unexpected response shape: {list(data.keys())[:5]}")
                return data, ""
        except requests.exceptions.RequestException as exc:
            if attempt == MAX_RETRIES:
                print(f"  [FAIL] {exc}")
                return None, ""
            time.sleep(2 ** attempt)

    return None, ""


def cache_key(commodity: str, statistic: str, suffix: str = "") -> Path:
    """Cache filename with date stamp."""
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    fname = f"nass_{commodity}_{statistic}{suffix}_{today}.json"
    # sanitise: replace spaces / slashes with underscores
    fname = fname.replace(" ", "_").replace("/", "_")
    return DATA_DIR / fname


def fetch_chunk_with_split(
    commodity: str,
    stat: str,
    agg: str,
    base_params: dict[str, str],
) -> list[pd.DataFrame]:
    """Fetch one commodity × stat × agg query.  On 413, split year range and retry."""
    params = {
        **base_params,
        "commodity_desc": commodity,
        "statisticcat_desc": stat,
        "agg_level_desc": agg,
    }

    print(f"  {stat}/{agg:8s} …", end="", flush=True)

    # Try single fetch first (skip get_counts to save time)
    data, _ = fetch_with_retry(params)
    if data is not None:
        records = data.get("data", [])
        if not records:
            print(" 0 rows")
            return []
        df = pd.DataFrame(records)
        cache_path = _cache_and_continue(commodity, f"{stat}_{agg}", data)
        yr = _year_range(df)
        print(f" {len(df)} rows → {cache_path.name}  [{yr}]")
        return [df]

    # Fetch failed (likely 413) — binary-split by year
    print(" 413 — splitting by year …")
    return _binary_split_fetch(commodity, stat, agg, params, 1866, 2026)


def _binary_split_fetch(
    commodity: str,
    stat: str,
    agg: str,
    params: dict[str, str],
    yr_min: int,
    yr_max: int,
) -> list[pd.DataFrame]:
    """Binary-split a year range until each chunk fits under the API limit."""
    if yr_min > yr_max:
        return []

    # Single year — can't split further, just try
    if yr_min == yr_max:
        chunk_params = {**params, "year__GE": str(yr_min), "year__LE": str(yr_max)}
        data, _ = fetch_with_retry(chunk_params)
        if data is None:
            print(f"    {yr_min}: FAILED — giving up")
            return []
        records = data.get("data", [])
        df = pd.DataFrame(records) if records else pd.DataFrame()
        cache_path = _cache_and_continue(
            commodity, f"{stat}_{agg}_{yr_min}_{yr_min}", data
        )
        yr = _year_range(df)
        print(f"    {yr_min}: {len(df)} rows → {cache_path.name}  [{yr}]")
        return [df]

    # Try this range
    chunk_params = {**params, "year__GE": str(yr_min), "year__LE": str(yr_max)}
    data, _ = fetch_with_retry(chunk_params)
    if data is not None:
        records = data.get("data", [])
        df = pd.DataFrame(records) if records else pd.DataFrame()
        cache_path = _cache_and_continue(
            commodity, f"{stat}_{agg}_{yr_min}_{yr_max}", data
        )
        yr = _year_range(df)
        print(f"    {yr_min}–{yr_max}: {len(df)} rows → {cache_path.name}  [{yr}]")
        return [df]

    # Still too large — split in half
    mid = (yr_min + yr_max) // 2
    left = _binary_split_fetch(commodity, stat, agg, params, yr_min, mid)
    right = _binary_split_fetch(commodity, stat, agg, params, mid + 1, yr_max)
    return left + right


def _year_range(df: pd.DataFrame) -> str:
    """Return year range string for a DataFrame."""
    if df.empty:
        return "N/A"
    year_col = "year" if "year" in df.columns else None
    if year_col:
        years = pd.to_numeric(df[year_col], errors="coerce")
        return f"{int(years.min())}–{int(years.max())}"
    return "N/A"


# ---------------------------------------------------------------------------
# Main download loop
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("L01_nass_crops — USDA NASS QuickStats Crop Data Download")
    print(f"Start: {datetime.now().isoformat()}")
    print(f"Commodities: {len(COMMODITIES)}  |  Statistics: {len(STATISTICS)}")
    print(f"Agg levels: {len(AGG_LEVELS)}  |  Cache: {DATA_DIR}")
    print("=" * 70)

    all_frames: list[pd.DataFrame] = []
    summary_rows: list[dict[str, Any]] = []

    for commodity in COMMODITIES:
        print(f"\n--- {commodity} ---")
        commodity_frames: list[pd.DataFrame] = []

        for stat in STATISTICS:
            for agg in AGG_LEVELS:
                label = f"{stat}/{agg}"

                frames = fetch_chunk_with_split(commodity, stat, agg, BASE_PARAMS)

                if not frames:
                    summary_rows.append({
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
            comm_csv = PROCESSED_DIR / f"nass_crops_{commodity}.csv"
            comm_df.to_csv(comm_csv, index=False)
            print(f"  → {len(comm_df)} rows written to {comm_csv.name}")
            all_frames.append(comm_df)

    # Combined CSV
    print("\n--- Combined ---")
    if all_frames:
        combined = pd.concat(all_frames, ignore_index=True)
        combined_csv = PROCESSED_DIR / "nass_crops_all.csv"
        combined.to_csv(combined_csv, index=False)
        print(f"  {len(combined)} total rows → {combined_csv.name}")
    else:
        print("  No data retrieved — nothing to combine.")

    # Summary table
    print("\n--- Summary ---")
    summary_df = pd.DataFrame(summary_rows)
    print(summary_df.to_string(index=False))
    summary_path = PROCESSED_DIR / "nass_crops_summary.csv"
    summary_df.to_csv(summary_path, index=False)
    print(f"\nSummary saved to {summary_path.name}")

    print(f"\nEnd: {datetime.now().isoformat()}")
    return 0


def _cache_and_continue(commodity: str, statistic: str, data: dict) -> Path:
    """Write raw JSON to cache."""
    path = cache_key(commodity, statistic)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sys.exit(main())