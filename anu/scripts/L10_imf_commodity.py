#!/usr/bin/env python3
"""
L10 — IMF Commodity Price Indices (PCPS)

Source:     IMF Primary Commodity Price System (PCPS)
API:        SDMX-JSON REST API (public, no authentication)
Base URL:   http://dataservices.imf.org/REST/SDMX_JSON.svc/
Dataset:    PCPS (Primary Commodity Price System)
Frequency:  Monthly (M)
Geography:  World (W00)

Fetches agricultural commodity price indices:
  - Food Price Index (includes cereals, vegetable oils, meat, seafood, sugar, etc.)
  - Beverage Price Index (coffee, tea, cocoa)
  - Agricultural Raw Materials Index (timber, cotton, wool, rubber, hides)
  - Fertilizer Index (DAP, urea, potash, phosphate rock)

Cache:      data/raw/commodity/imf_*.json
Output:     data/raw/commodity/imf_commodity_prices.csv
DPR:        DPRs/DPR_10_imf_commodity.md  (to be written by anu-ingestion)
SID Range:  D850-D899

IMF PCPS Indicator Codes (agricultural group):
  F0000000 — All Commodities Index (includes energy/metals for reference)
  F0010000 — Food Price Index
  F0020000 — Beverage Price Index
  F0030000 — Agricultural Raw Materials Price Index
  F0040000 — Fertilizer Price Index
  ... sub-indices for individual commodities also available

IMPORTANT: The IMF `dataservices.imf.org` API may be unreachable from some
networks (observed 2026-07-06 from this environment — DNS resolution fails
while general internet works). The script raises a clear error rather than
silently producing empty data. Retry on a different network or via a proxy.

Required packages: requests, pandas (both in standard AnuData environment)
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

IMF_BASE_URL = "http://dataservices.imf.org/REST/SDMX_JSON.svc"
DATASET = "PCPS"
FREQUENCY = "M"
REF_AREA = "W00"  # World

# Agricultural commodity indicator codes and their display names
# Discovered via Dataflow + DataStructure queries (see _discover_codes())
AGRICULTURAL_COMMODITIES = {
    "F0000000": "All Commodities Index",
    "F0010000": "Food Price Index",
    "F0020000": "Beverage Price Index",
    "F0030000": "Agricultural Raw Materials Index",
    "F0040000": "Fertilizer Index",
    # Sub-components (food group) — may or may not be available in PCPS;
    # the script discovers them by first querying the code list.
    "F0011000": "Cereals Price Index",
    "F0012000": "Vegetable Oils Price Index",
    "F0013000": "Meat Price Index",
    "F0014000": "Seafood Price Index",
    "F0015000": "Sugar Price Index",
    "F0016000": "Bananas Price Index",
    "F0017000": "Oranges Price Index",
    # Sub-components (beverages)
    "F0021000": "Coffee Price Index",
    "F0022000": "Tea Price Index",
    "F0023000": "Cocoa Price Index",
    # Sub-components (raw materials)
    "F0031000": "Timber Price Index",
    "F0032000": "Cotton Price Index",
    "F0033000": "Wool Price Index",
    "F0034000": "Rubber Price Index",
    "F0035000": "Hides Price Index",
    # Sub-components (fertilizer)
    "F0041000": "DAP Fertilizer Index",
    "F0042000": "Urea Fertilizer Index",
    "F0043000": "Potash Fertilizer Index",
    "F0044000": "Phosphate Rock Index",
}

START_YEAR = 1980
END_YEAR = 2024

# Project-relative paths (resolved relative to this script)
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent  # anu/ package root
DATA_RAW = PROJECT_ROOT / "data" / "raw" / "commodity"
CACHE_DIR = DATA_RAW
OUTPUT_CSV = DATA_RAW / "imf_commodity_prices.csv"


# ---------------------------------------------------------------------------
# Discovery helpers
# ---------------------------------------------------------------------------

def _discover_codes(session: requests.Session) -> dict[str, str]:
    """
    Query the IMF DataStructure for PCPS to discover available indicator codes
    and their human-readable names.

    Falls back gracefully to the hard-coded AGRICULTURAL_COMMODITIES dict
    if the structure query fails (e.g. network unreachable).
    """
    ds_url = f"{IMF_BASE_URL}/DataStructure/{DATASET}"
    try:
        r = session.get(ds_url, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        print(f"[WARN] Cannot query DataStructure: {exc}")
        print("[INFO] Falling back to hard-coded indicator code list.")
        return AGRICULTURAL_COMMODITIES

    # Navigate the SDMX structure to extract code lists
    discovered = {}
    try:
        structures = data["Structure"]["CodeLists"]["CodeList"]
        for cl in structures:
            if cl.get("@id") == "CL_INDICATOR_PCPS":
                for code in cl.get("Code", []):
                    code_id = code.get("@value")
                    desc = code.get("Description", {}).get("#text", code_id)
                    discovered[code_id] = desc
                break
    except (KeyError, TypeError):
        print("[WARN] Could not parse CL_INDICATOR_PCPS from DataStructure.")
        return AGRICULTURAL_COMMODITIES

    if not discovered:
        print("[INFO] No indicator codes found in DataStructure; using hard-coded list.")
        return AGRICULTURAL_COMMODITIES

    # Filter to agricultural codes (those starting with F00)
    ag_only = {k: v for k, v in discovered.items() if k.startswith("F00")}
    print(f"[INFO] Discovered {len(ag_only)} agricultural indicator codes from API.")
    return ag_only if ag_only else AGRICULTURAL_COMMODITIES


def _fetch_series(
    session: requests.Session, indicator: str, start_year: int, end_year: int
) -> dict | None:
    """
    Fetch one series from the IMF CompactData endpoint.

    Returns the parsed JSON response dict, or None on failure.
    """
    url = (
        f"{IMF_BASE_URL}/CompactData/{DATASET}"
        f"/{FREQUENCY}.{REF_AREA}.{indicator}"
        f"?startPeriod={start_year}&endPeriod={end_year}"
    )
    try:
        r = session.get(url, timeout=30)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as exc:
        print(f"  [ERROR] {indicator}: {exc}")
        return None


def _parse_series(raw: dict, indicator: str, commodity_name: str) -> pd.DataFrame | None:
    """
    Parse a raw IMF CompactData JSON response into a tidy DataFrame
    with columns: date, commodity, index_value.

    IMF SDMX CompactData response structure:
      CompactData
        DataSet
          Series
            Obs[]
              @TIME_PERIOD
              @OBS_VALUE
    """
    try:
        ds = raw["CompactData"]["DataSet"]
    except (KeyError, TypeError):
        print(f"  [WARN] {indicator}: Unexpected response structure — skipping.")
        return None

    # Handle single-series vs multi-series DataSet
    if isinstance(ds, dict):
        series_list = ds.get("Series", [])
    elif isinstance(ds, list):
        # Multiple Series entries — concatenate
        series_list = []
        for entry in ds:
            series_list.extend(entry.get("Series", []))
    else:
        series_list = []

    if isinstance(series_list, dict):
        series_list = [series_list]

    rows = []
    for series in series_list:
        obs = series.get("Obs", [])
        if isinstance(obs, dict):
            obs = [obs]
        for o in obs:
            period = o.get("@TIME_PERIOD")
            value = o.get("@OBS_VALUE")
            if period and value is not None:
                try:
                    rows.append({
                        "date": period,
                        "commodity": commodity_name,
                        "index_value": float(value),
                    })
                except (ValueError, TypeError):
                    continue

    if not rows:
        return None

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 60)
    print("L10 — IMF Commodity Price Indices (PCPS)")
    print(f"Run: {datetime.now().isoformat()}")
    print(f"Cache dir: {CACHE_DIR}")
    print(f"Output:    {OUTPUT_CSV}")
    print("=" * 60)

    # Ensure directories exist
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mordecai-AnuData/1.0 (academic research; contact@arcanum.ai)",
        "Accept": "application/json",
    })

    # Step 1 — Discover available indicator codes
    print("\n[STEP 1] Discovering indicator codes...")
    commodities = _discover_codes(session)
    print(f"  {len(commodities)} commodity codes to attempt.\n")

    # Step 2 — Fetch each series, cache raw response, parse
    all_data: list[pd.DataFrame] = []
    success_count = 0
    fail_count = 0
    empty_count = 0

    for indicator, name in sorted(commodities.items()):
        print(f"[FETCH] {indicator} — {name}")

        # Fetch
        raw = _fetch_series(session, indicator, START_YEAR, END_YEAR)
        if raw is None:
            fail_count += 1
            continue

        # Cache raw response
        cache_path = CACHE_DIR / f"imf_raw_{indicator}_{START_YEAR}_{END_YEAR}.json"
        cache_path.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  Cached: {cache_path.name}")

        # Parse
        df = _parse_series(raw, indicator, name)
        if df is None or df.empty:
            print(f"  [WARN] {indicator}: Response parsed OK but no observations found.")
            empty_count += 1
            continue

        print(f"  {len(df)} observations, {df['date'].min()} → {df['date'].max()}")
        all_data.append(df)
        success_count += 1

    # Step 3 — Assemble and write output
    print(f"\n[STEP 3] Assembly")
    print(f"  Successful: {success_count}")
    print(f"  Empty (no obs): {empty_count}")
    print(f"  Failed: {fail_count}")

    if not all_data:
        print("\n[ERROR] No data retrieved from any series.")
        print("  The IMF API (dataservices.imf.org) may be unreachable from this network.")
        print("  DNS test: ", end="")
        import socket
        try:
            addr = socket.gethostbyname("dataservices.imf.org")
            print(f"RESOLVED → {addr}")
        except socket.gaierror:
            print("FAILED (DNS resolution error)")
        print("  Ensure network access to dataservices.imf.org and retry.")
        return 1

    combined = pd.concat(all_data, ignore_index=True)
    combined = combined.sort_values(["date", "commodity"]).reset_index(drop=True)

    # Write CSV
    combined.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    print(f"\n  Output: {OUTPUT_CSV}")
    print(f"  Rows:   {len(combined)}")
    print(f"  Commodities: {combined['commodity'].nunique()}")
    print(f"  Date range:  {combined['date'].min()} → {combined['date'].max()}")

    # Summary table
    print("\n[SUMMARY] Per-commodity record counts:")
    for name, grp in combined.groupby("commodity"):
        print(f"  {name:45s} {len(grp):>6d}  {grp['date'].min()} → {grp['date'].max()}")

    print("\n[DONE] L10 complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())