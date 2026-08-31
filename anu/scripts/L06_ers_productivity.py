#!/usr/bin/env python
"""
L06_ers_productivity.py — Download USDA ERS Agricultural Productivity Data
============================================================================
Source: USDA Economic Research Service
  - Agricultural Productivity in the U.S.: https://www.ers.usda.gov/data-products/agricultural-productivity-in-the-united-states
  - International Agricultural Productivity: https://www.ers.usda.gov/data-products/international-agricultural-productivity

Downloads three datasets:
  1. National TFP, output, and input indices (Table 1), 1948-2021
  2. State-level TFP and indices (Table 2), 48 contiguous states, 1960-2015  
  3. International agricultural TFP and components, 1961-2023

Outputs:
  - ers_productivity_national.csv      (long-format: year, attribute, value)
  - ers_productivity_state.csv         (long-format: state, year, variable, units, value)
  - ers_productivity_international.csv (long-format: country, iso3, year, variable, value)
Raw files cached in data/raw/ers/

Usage:
  python L06_ers_productivity.py
"""

from pathlib import Path
import pandas as pd
import requests
import logging
from datetime import datetime
import io

# ── Paths ──────────────────────────────────────────────────────────
PKG_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = PKG_ROOT / "data" / "raw" / "ers"
OUTPUT_DIR = PKG_ROOT / "data" / "raw" / "ers"

# ── Download URLs (direct ERS media links, verified 2026-07-06) ────
URLS = {
    "national_table1": (
        "https://www.ers.usda.gov/media/5406/"
        "table-1-indices-of-farm-outputs-inputs-and-total-factor-"
        "productivity-for-the-united-states-1948-2021.csv?v=31511"
    ),
    "national_table1a": (
        "https://www.ers.usda.gov/media/5407/"
        "table-1a-price-indices-and-implicit-quantities-of-farm-"
        "outputs-and-inputs-for-the-united-states-1948-2021.csv?v=31172"
    ),
    "state_table2": (
        "https://www.ers.usda.gov/media/5410/"
        "table-2-relative-levels-of-agricultural-total-factor-"
        "productivity-tfp-and-price-and-quantity-indices-for-"
        "outputs-and-inputs-for-the-48-contiguous-states-for-"
        "the-years-1960-2015.csv?v=38359"
    ),
    "international": (
        "https://www.ers.usda.gov/media/5403/"
        "machine-readable-and-long-format-file-of-tfp-indices-"
        "and-components-for-countries-regions-countries-grouped-"
        "by-income-level-and-the-world-1961-2023.csv?v=16737"
    ),
}

# ── Logging ────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


def download_raw(name: str, url: str) -> Path:
    """Download a raw file to cache directory. Returns cached path."""
    ext = ".csv"
    cache_path = CACHE_DIR / f"raw_{name}{ext}"
    if cache_path.exists():
        log.info(f"  Cache hit: {cache_path.name} ({cache_path.stat().st_size / 1024:.1f} KB)")
        return cache_path

    log.info(f"  Downloading: {name} ...")
    resp = requests.get(url, allow_redirects=True, timeout=120)
    resp.raise_for_status()
    cache_path.write_bytes(resp.content)
    log.info(f"  Saved: {cache_path.name} ({len(resp.content) / 1024:.1f} KB)")
    return cache_path


def process_national(cache_path: Path) -> pd.DataFrame:
    """
    Process Table 1 (national TFP indices).
    Format: Year, Attribute, Value
    Pivot to wide format for output, but also preserve long format.
    """
    log.info("Processing national Table 1 ...")
    raw = cache_path.read_bytes()
    df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    # Convert to numeric
    df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df = df.dropna(subset=["Year", "Value"])

    # Get metadata
    years = f"{int(df['Year'].min())}-{int(df['Year'].max())}"
    n_attrs = df["Attribute"].nunique()
    n_rows = len(df)
    log.info(f"  National Table 1: {n_rows} rows, {n_attrs} attributes, {years}")

    # Create a clean output: long format with standardized names
    out = df.rename(columns={"Attribute": "attribute", "Value": "value", "Year": "year"})
    out = out[["year", "attribute", "value"]].sort_values(["year", "attribute"]).reset_index(drop=True)

    return out


def process_state(cache_path: Path) -> pd.DataFrame:
    """
    Process Table 2 (state-level TFP indices).
    Format: ID, Variable Name, Variable Description, State, Units, Year, Value
    """
    log.info("Processing state Table 2 ...")
    raw = cache_path.read_bytes()
    df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    # Convert to numeric
    df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df = df.dropna(subset=["Year", "Value"])

    # Metadata
    years = f"{int(df['Year'].min())}-{int(df['Year'].max())}"
    n_states = df["State"].nunique()
    n_vars = df["Variable Description"].nunique()
    n_rows = len(df)
    log.info(f"  State Table 2: {n_rows} rows, {n_states} states, {n_vars} variables, {years}")

    # Clean output
    out = df.rename(
        columns={
            "State": "state",
            "Year": "year",
            "Variable Description": "variable",
            "Units": "units",
            "Value": "value",
        }
    )
    out = out[["state", "year", "variable", "units", "value"]].sort_values(
        ["state", "year", "variable"]
    ).reset_index(drop=True)

    return out


def process_international(cache_path: Path) -> pd.DataFrame:
    """
    Process International Agricultural Productivity data.
    Format: Order, FAO, ISO3, Country/territory, Region, Sub-Region, Inc I, Year, Variable, Value
    """
    log.info("Processing international data ...")
    raw = cache_path.read_bytes()
    df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    # Convert to numeric
    df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df = df.dropna(subset=["Year", "Value"])

    # Metadata
    years = f"{int(df['Year'].min())}-{int(df['Year'].max())}"
    n_countries = df["Country/territory"].nunique() if "Country/territory" in df.columns else "?"
    n_vars = df["Variable"].nunique() if "Variable" in df.columns else "?"
    n_rows = len(df)
    log.info(f"  International: {n_rows} rows, {n_countries} countries/regions, {n_vars} variables, {years}")

    # Clean output
    col_map = {
        "Country/territory": "country",
        "ISO3": "iso3",
        "Year": "year",
        "Variable": "variable",
        "Value": "value",
        "Region": "region",
        "Sub-Region": "sub_region",
    }
    # only rename columns that exist
    rename_map = {k: v for k, v in col_map.items() if k in df.columns}
    out = df.rename(columns=rename_map)

    keep_cols = [v for v in rename_map.values() if v in out.columns]
    sort_cols = ["country", "year", "variable"]
    sort_cols = [c for c in sort_cols if c in out.columns]
    out = out[keep_cols].sort_values(sort_cols).reset_index(drop=True)

    return out


def main():
    log.info("=" * 60)
    log.info("L06_ers_productivity — USDA ERS Agricultural Productivity")
    log.info(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info("=" * 60)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── Step 1: Download raw files ─────────────────────────────────
    log.info("\n[Step 1] Downloading raw files ...")
    cache_paths = {}
    for name, url in URLS.items():
        cache_paths[name] = download_raw(name, url)

    # ── Step 2: Process each dataset ───────────────────────────────
    log.info("\n[Step 2] Processing datasets ...")

    # 2a. National Table 1 (TFP, output, and input indices)
    national = process_national(cache_paths["national_table1"])
    national_path = OUTPUT_DIR / "ers_productivity_national.csv"
    national.to_csv(national_path, index=False)
    log.info(f"  Output: {national_path} ({len(national)} rows)")

    # 2b. State Table 2 (state-level indices)
    state = process_state(cache_paths["state_table2"])
    state_path = OUTPUT_DIR / "ers_productivity_state.csv"
    state.to_csv(state_path, index=False)
    log.info(f"  Output: {state_path} ({len(state)} rows)")

    # 2c. International
    international = process_international(cache_paths["international"])
    intl_path = OUTPUT_DIR / "ers_productivity_international.csv"
    international.to_csv(intl_path, index=False)
    log.info(f"  Output: {intl_path} ({len(international)} rows)")

    # ── Summary ────────────────────────────────────────────────────
    log.info("\n" + "=" * 60)
    log.info("DOWNLOAD SUMMARY")
    log.info("=" * 60)

    # National summary
    nat_years = f"{int(national['year'].min())}-{int(national['year'].max())}"
    nat_attrs = national["attribute"].nunique()
    log.info(f"  National (Table 1):")
    log.info(f"    Records:  {len(national):,}")
    log.info(f"    Years:    {nat_years}")
    log.info(f"    Variables: {nat_attrs}")
    log.info(f"    Key vars: Total factor productivity (TFP), Total agricultural output, Farm inputs: Total, etc.")

    # State summary
    st_years = f"{int(state['year'].min())}-{int(state['year'].max())}"
    st_states = state["state"].nunique()
    st_vars = state["variable"].nunique()
    log.info(f"  State (Table 2):")
    log.info(f"    Records:  {len(state):,}")
    log.info(f"    Years:    {st_years}")
    log.info(f"    States:   {st_states} (48 contiguous)")
    log.info(f"    Variables: {st_vars}")

    # International summary
    intl_years = f"{int(international['year'].min())}-{int(international['year'].max())}"
    if "country" in international.columns:
        n_countries = international["country"].nunique()
    else:
        n_countries = "?"
    if "variable" in international.columns:
        n_vars = international["variable"].nunique()
    else:
        n_vars = "?"
    log.info(f"  International:")
    log.info(f"    Records:  {len(international):,}")
    log.info(f"    Years:    {intl_years}")
    log.info(f"    Countries: {n_countries}")
    log.info(f"    Variables: {n_vars}")

    log.info(f"\n  Output files:")
    log.info(f"    {national_path}")
    log.info(f"    {state_path}")
    log.info(f"    {intl_path}")
    log.info(f"\n  Raw cache: {CACHE_DIR}")
    for name in URLS:
        p = cache_paths[name]
        log.info(f"    {p.name} ({p.stat().st_size / 1024:.1f} KB)")

    log.info("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())