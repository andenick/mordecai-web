#!/usr/bin/env python3
"""
L05_ers_farm_income.py — Download USDA ERS Farm Income and Wealth Statistics.

Downloads the bulk CSV from the USDA Economic Research Service (ERS) Farm Income
and Wealth Statistics data product.  Covers annual U.S. national and state-level
farm financial data, 1910–present.

Data product:  https://www.ers.usda.gov/data-products/farm-income-and-wealth-statistics/
Bulk download: https://www.ers.usda.gov/media/20808/february-5-2026-release.zip

Key variables extracted:
  - Cash receipts by commodity (crops, livestock, fruits/vegetables, etc.)
  - Net farm income / net cash income / net value-added
  - Production expenses (total + major subcomponents)
  - Government payments (total + by program type)
  - Farm assets, farm debt, farm equity (balance sheet)
  - Gross income, value of production, factor payments
  - Financial ratios (profitability, solvency, liquidity, efficiency)

Outputs:
  - ers_farm_income_national.csv   (variable, year, value, unit)
  - ers_farm_income_state.csv      (state, variable, year, value, unit)
  - ers_farm_income_variable_index.csv (variable catalog)

Cached:
  - data/raw/ers/february-5-2026-release.zip       (raw download)
  - data/raw/ers/FarmIncome_WealthStatisticsData_February2026.csv (extracted)

Filepath Safety:  pathlib.Path throughout.  Forward slashes.  No backslash strings.
"""

from __future__ import annotations

import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# Paths  (ALL pathlib — Filepath Safety Rule)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
CODE_DIR = ROOT / "code" / "loaders"
DATA_DIR = ROOT / "data" / "raw" / "ers"
PROCESSED_DIR = ROOT / "data" / "processed"

# Ensure cache + output directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BULK_URL = "https://www.ers.usda.gov/media/20808/february-5-2026-release.zip"
ARCHIVE_URL = "https://www.ers.usda.gov/media/20807/farm-income-data-archive.zip"

ZIP_PATH = DATA_DIR / "february-5-2026-release.zip"
CSV_PATH = DATA_DIR / "FarmIncome_WealthStatisticsData_February2026.csv"

# Encoding:  the ERS CSV uses latin-1 (contains non-breaking spaces and other
# extended-ASCII characters in the unit_desc column)
CSV_ENCODING = "latin-1"

# ---------------------------------------------------------------------------
# Step 1 — Download
# ---------------------------------------------------------------------------

def download_zip(url: str, dest: Path) -> bool:
    """Download the ERS bulk ZIP.  Returns True on success."""
    if dest.exists():
        size_mb = dest.stat().st_size / (1024 * 1024)
        print(f"  ZIP already cached at {dest} ({size_mb:.1f} MB)")
        return True

    print(f"  Downloading {url} …", end="", flush=True)
    try:
        resp = requests.get(url, stream=True, timeout=120)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        size_mb = dest.stat().st_size / (1024 * 1024)
        print(f" {size_mb:.1f} MB → {dest.name}")
        return True
    except Exception as exc:
        print(f" FAILED: {exc}")
        return False


# ---------------------------------------------------------------------------
# Step 2 — Extract
# ---------------------------------------------------------------------------

def extract_zip(zip_path: Path, dest_dir: Path) -> Path | None:
    """Extract the first CSV from the ZIP.  Returns path to extracted CSV."""
    csv_in_zip: str | None = None
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if name.lower().endswith(".csv"):
                csv_in_zip = name
                break

    if csv_in_zip is None:
        print("  No CSV found in ZIP")
        return None

    extracted_path = dest_dir / csv_in_zip
    if extracted_path.exists():
        size_mb = extracted_path.stat().st_size / (1024 * 1024)
        print(f"  CSV already extracted: {extracted_path.name} ({size_mb:.1f} MB)")
        return extracted_path

    print(f"  Extracting {csv_in_zip} …", end="", flush=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extract(csv_in_zip, dest_dir)
    size_mb = extracted_path.stat().st_size / (1024 * 1024)
    print(f" {size_mb:.1f} MB")
    return extracted_path


# ---------------------------------------------------------------------------
# Step 3 — Load and prepare
# ---------------------------------------------------------------------------

def load_ers_csv(csv_path: Path) -> pd.DataFrame:
    """Load the ERS CSV and clean unit strings."""
    print(f"  Loading {csv_path.name} …", end="", flush=True)
    df = pd.read_csv(csv_path, encoding=CSV_ENCODING, low_memory=False)
    print(f" {len(df):,} rows × {len(df.columns)} cols")

    # Clean unit_desc: strip non-breaking spaces and extra whitespace
    if "unit_desc" in df.columns:
        df["unit_desc"] = (
            df["unit_desc"]
            .astype(str)
            .str.replace("\xa0", " ", regex=False)
            .str.strip()
        )
    return df


# ---------------------------------------------------------------------------
# Step 4 — Build variable catalog
# ---------------------------------------------------------------------------

def build_variable_catalog(df: pd.DataFrame) -> pd.DataFrame:
    """Produce a catalog of unique variables with their metadata."""
    catalog = (
        df.groupby(
            ["VariableDescriptionTotal", "VariableDescriptionPart1",
             "VariableDescriptionPart2", "unit_desc"],
            dropna=False,
        )
        .agg(
            year_min=("Year", "min"),
            year_max=("Year", "max"),
            state_count=("State", "nunique"),
            row_count=("Amount", "count"),
            us_present=("State", lambda x: int(("US" in x.values))),
        )
        .reset_index()
    )
    catalog.columns = [
        "variable", "category", "subcategory", "unit",
        "year_min", "year_max", "state_count", "row_count", "has_national",
    ]
    return catalog.sort_values(["category", "variable"]).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Step 5 — Produce clean output CSVs
# ---------------------------------------------------------------------------

def build_outputs(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split the raw DataFrame into national, state, and variable-index outputs."""

    # --- Variable catalog ---
    catalog = build_variable_catalog(df)

    # --- National ---
    us = df[df["State"] == "US"].copy()
    us_national = us[["VariableDescriptionTotal", "Year", "Amount", "unit_desc"]].copy()
    us_national.columns = ["variable", "year", "value", "unit"]
    us_national = us_national.dropna(subset=["value"])
    us_national["year"] = us_national["year"].astype(int)
    us_national["value"] = pd.to_numeric(us_national["value"], errors="coerce")
    us_national = us_national.dropna(subset=["value"])

    # --- State ---
    st = df[df["State"] != "US"].copy()
    st_state = st[["State", "VariableDescriptionTotal", "Year", "Amount", "unit_desc"]].copy()
    st_state.columns = ["state", "variable", "year", "value", "unit"]
    st_state = st_state.dropna(subset=["value"])
    st_state["year"] = st_state["year"].astype(int)
    st_state["value"] = pd.to_numeric(st_state["value"], errors="coerce")
    st_state = st_state.dropna(subset=["value"])

    return us_national, st_state, catalog


# ---------------------------------------------------------------------------
# Summary reporting
# ---------------------------------------------------------------------------

def print_summary(
    df: pd.DataFrame,
    national: pd.DataFrame,
    state: pd.DataFrame,
    catalog: pd.DataFrame,
) -> None:
    """Print a rich summary of what was extracted."""
    yr_min, yr_max = int(df["Year"].min()), int(df["Year"].max())
    n_vars = df["VariableDescriptionTotal"].nunique()
    n_states = df[df["State"] != "US"]["State"].nunique()

    # Top-level categories present
    categories = sorted(df["VariableDescriptionPart1"].unique())

    print()
    print("=" * 70)
    print("L05_ers_farm_income — Extraction Summary")
    print("=" * 70)
    print(f"  Source:       USDA ERS Farm Income and Wealth Statistics")
    print(f"  Release:      February 5, 2026")
    print(f"  Years:        {yr_min}–{yr_max}")
    print(f"  Total rows:   {len(df):,}")
    print(f"  Variables:    {n_vars}")
    print(f"  States:       {n_states} (+ US national)")
    print(f"  Categories:   {len(categories)}")
    print()
    print(f"  National CSV: {len(national):,} rows")
    print(f"  State CSV:    {len(state):,} rows")
    print(f"  Variable idx: {len(catalog):,} rows")

    # Key variable groups present
    print()
    print("  Key variable groups detected:")
    _check_group(catalog, "Net farm income", ["Net farm income", "Net cash income"])
    _check_group(catalog, "Cash receipts", ["Cash receipts value"])
    _check_group(catalog, "Production expenses", ["Production expenses"])
    _check_group(catalog, "Government payments", ["government payments", "program payments"])
    _check_group(catalog, "Farm assets", ["farm assets"])
    _check_group(catalog, "Farm debt", ["farm debt"])
    _check_group(catalog, "Farm equity", ["farm equity", "equity"])
    _check_group(catalog, "Gross income", ["Gross cash income", "Gross farm income"])
    _check_group(catalog, "Value of production", ["Value of production"])
    _check_group(catalog, "Financial ratios", ["ratio", "Rate of return"])
    _check_group(catalog, "Off-farm income", ["Farm related income"])

    # Top categories by row count
    print()
    print("  Top categories by variable count:")
    top_cats = catalog.groupby("category").size().sort_values(ascending=False).head(12)
    for cat, n in top_cats.items():
        print(f"    {cat:45s} {n:4d} variables")


def _check_group(catalog: pd.DataFrame, label: str, keywords: list[str]) -> None:
    """Check how many variables match the given keywords."""
    pattern = "|".join(keywords)
    matches = catalog[
        catalog["variable"].str.contains(pattern, case=False, na=False)
        | catalog["category"].str.contains(pattern, case=False, na=False)
    ]
    n_nat = matches["has_national"].sum()
    print(f"    {label:30s} {len(matches):4d} vars  ({n_nat:4d} w/ national)")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("L05_ers_farm_income — USDA ERS Farm Income and Wealth Statistics")
    print(f"Start: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 70)

    # --- Download ---
    print("\n[1/4] Downloading bulk ZIP …")
    if not download_zip(BULK_URL, ZIP_PATH):
        print("  [FAIL] Cannot download ZIP.  Aborting.")
        return 1

    # --- Extract ---
    print("\n[2/4] Extracting CSV …")
    csv_path = extract_zip(ZIP_PATH, DATA_DIR)
    if csv_path is None:
        print("  [FAIL] No CSV found in ZIP.  Aborting.")
        return 1

    # --- Load ---
    print("\n[3/4] Loading and preparing data …")
    df = load_ers_csv(csv_path)

    # --- Produce outputs ---
    print("\n[4/4] Building output CSVs …")
    national, state, catalog = build_outputs(df)

    # Write
    national_path = PROCESSED_DIR / "ers_farm_income_national.csv"
    state_path = PROCESSED_DIR / "ers_farm_income_state.csv"
    catalog_path = PROCESSED_DIR / "ers_farm_income_variable_index.csv"

    national.to_csv(national_path, index=False)
    state.to_csv(state_path, index=False)
    catalog.to_csv(catalog_path, index=False)

    print(f"  National:     {national_path}  ({len(national):,} rows)")
    print(f"  State:        {state_path}  ({len(state):,} rows)")
    print(f"  Var index:    {catalog_path}  ({len(catalog):,} rows)")

    # --- Summary ---
    print_summary(df, national, state, catalog)

    print(f"\nEnd: {datetime.now(timezone.utc).isoformat()}")
    return 0


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    sys.exit(main())
