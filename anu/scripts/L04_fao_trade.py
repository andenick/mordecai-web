#!/usr/bin/env python3
"""
L04_fao_trade.py -- Extract agricultural trade data from FAO FAOSTAT bulk ZIP.

Extracts trade (Trade_CropsLivestock) and food balance (FoodBalanceSheets)
datasets from the already-downloaded FAOSTAT.zip (1.07 GB).

Filters to 22 priority countries and 15 commodities.
Trade elements: Export Quantity, Export Value, Import Quantity, Import Value.
FBS elements:  Food supply (kcal/capita/day), Protein (g/capita/day),
               Fat (g/capita/day), Import Quantity, Domestic supply, Production.

Outputs:
  data/processed/fao_ag_trade.csv         -- trade flows
  data/processed/fao_food_supply.csv      -- food balance sheet indicators

References L03_fao_faostat.py for the concatenated-ZIP extraction logic.
Filepath Safety: pathlib.Path throughout. Forward slashes. No backslash strings.
"""

from __future__ import annotations

import io
import struct
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# ===========================================================================
# Paths (ALL pathlib -- Filepath Safety Rule)
# ===========================================================================
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "fao"
PROCESSED_DIR = ROOT / "data" / "processed"

DATA_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

OUTER_ZIP_PATH = DATA_DIR / "FAOSTAT.zip"
FILE_SIZE = 1_124_932_929  # known from previous extraction

# ===========================================================================
# Priority commodities — item names as they appear in the FAOSTAT trade CSV
# ===========================================================================
TRADE_COMMODITIES: list[str] = [
    "Maize",
    "Wheat",
    "Rice, paddy",
    "Soybeans",
    "Cotton lint",
    "Cottonseed",
    "Barley",
    "Oats",
    "Sorghum",
    "Millet",
    "Potatoes",
    "Cassava",
    "Sweet potatoes",
    "Sugar cane",
    "Sugar beet",
]

# ===========================================================================
# Priority countries + regional aggregates
# ===========================================================================
COUNTRIES: list[str] = [
    "United States of America",
    "Brazil",
    "China",
    "India",
    "Argentina",
    "Canada",
    "Australia",
    "Russian Federation",
    "Ukraine",
    "France",
    "Germany",
    "Indonesia",
    "Thailand",
    "Viet Nam",
    "Nigeria",
    "Ethiopia",
    "South Africa",
    "World",
    "Africa",
    "Asia",
    "Europe",
    "Americas",
]

# ===========================================================================
# Trade elements
# ===========================================================================
TRADE_ELEMENTS: list[str] = [
    "Export Quantity",
    "Export Value",
    "Import Quantity",
    "Import Value",
]

# ===========================================================================
# FBS elements — food supply indicators
# ===========================================================================
FBS_ELEMENTS: list[str] = [
    "Food supply (kcal/capita/day)",
    "Protein supply quantity (g/capita/day)",
    "Fat supply quantity (g/capita/day)",
    "Import Quantity",
    "Domestic supply quantity",
    "Production",
]

# FBS item names — products, not primary commodities.
# NOTE: FAO uses British spelling "Soyabeans" in FBS.
FBS_COMMODITIES: list[str] = [
    "Maize and products",
    "Wheat and products",
    "Rice and products",
    "Soyabeans",          # FAO British spelling in FBS
    "Cottonseed",
    "Barley and products",
    "Oats",
    "Sorghum and products",
    "Millet and products",
    "Potatoes and products",
    "Cassava and products",
    "Sweet potatoes",
    "Sugar cane",
    "Sugar beet",
]

# Map FBS item names back to canonical commodity names for output
FBS_ITEM_TO_COMMODITY: dict[str, str] = {
    "Maize and products": "Maize",
    "Wheat and products": "Wheat",
    "Rice and products": "Rice, paddy",
    "Soyabeans": "Soybeans",
    "Cottonseed": "Cottonseed",
    "Barley and products": "Barley",
    "Oats": "Oats",
    "Sorghum and products": "Sorghum",
    "Millet and products": "Millet",
    "Potatoes and products": "Potatoes",
    "Cassava and products": "Cassava",
    "Sweet potatoes": "Sweet potatoes",
    "Sugar cane": "Sugar cane",
    "Sugar beet": "Sugar beet",
}


# ======================================================================
# Concatenated-ZIP reader — same logic as L03
# ======================================================================

def read_outer_zip() -> tuple[bytes, int]:
    """Read first valid ZIP stream from the concatenated FAOSTAT.zip.

    Returns (raw_bytes, first_zip_end) using the EOCD-scanning method
    from L03_fao_faostat.py.
    """
    scan_size = 2 * 1024 * 1024  # scan last 2 MB
    file_size = OUTER_ZIP_PATH.stat().st_size

    with open(OUTER_ZIP_PATH, "rb") as f:
        f.seek(file_size - scan_size)
        tail = f.read(scan_size)

    for i in range(len(tail) - 22, -1, -1):
        if tail[i:i + 4] != b"PK\x05\x06":
            continue
        eocd = tail[i:i + 22]
        _, _, _, _, _, cd_size, cd_offset, comment_len = (
            struct.unpack("<4sHHHHIIH", eocd)
        )
        # Verify central directory signature
        if cd_offset + 4 <= file_size:
            with open(OUTER_ZIP_PATH, "rb") as f2:
                f2.seek(cd_offset)
                cd_sig = f2.read(4)
            if cd_sig == b"PK\x01\x02":
                eocd_offset = file_size - scan_size + i
                first_zip_end = eocd_offset + 22 + comment_len
                with open(OUTER_ZIP_PATH, "rb") as f2:
                    f2.seek(0)
                    first_zip_data = f2.read(first_zip_end)
                return first_zip_data, first_zip_end

    raise RuntimeError("No valid ZIP stream found in FAOSTAT.zip")


# ======================================================================
# Core extraction
# ======================================================================

def extract_trade_crops_livestock(outer_data: bytes) -> pd.DataFrame:
    """Extract and filter the Trade_CropsLivestock dataset."""
    inner_zip_name = "Trade_CropsLivestock_E_All_Data_(Normalized).zip"
    csv_name = "Trade_CropsLivestock_E_All_Data_(Normalized).csv"
    cache_key = "Trade_CropsLivestock_E_All_Data_NOFLAG.csv"

    return _extract_inner_csv(
        outer_data, inner_zip_name, csv_name, cache_key,
        item_filter=TRADE_COMMODITIES,
        element_filter=TRADE_ELEMENTS,
    )


def extract_food_balance_sheets(outer_data: bytes) -> pd.DataFrame:
    """Extract and filter the FoodBalanceSheets dataset."""
    inner_zip_name = "FoodBalanceSheets_E_All_Data_(Normalized).zip"
    csv_name = "FoodBalanceSheets_E_All_Data_(Normalized).csv"
    cache_key = "FoodBalanceSheets_E_All_Data_NOFLAG.csv"

    return _extract_inner_csv(
        outer_data, inner_zip_name, csv_name, cache_key,
        item_filter=FBS_COMMODITIES,
        element_filter=FBS_ELEMENTS,
    )


def _extract_inner_csv(
    outer_data: bytes,
    inner_zip_name: str,
    csv_name: str,
    cache_key: str,
    item_filter: list[str],
    element_filter: list[str],
) -> pd.DataFrame:
    """Generic: extract inner ZIP → CSV → filter.

    Caches the raw CSV to DATA_DIR so subsequent runs skip re-extraction.
    """
    cache_path = DATA_DIR / cache_key

    # --- Check cache ---
    if cache_path.exists():
        size_mb = cache_path.stat().st_size / (1024 ** 2)
        print(f"  [CACHE] {cache_key} ({size_mb:.1f} MB) — loading...")
        raw_csv = cache_path.read_bytes()
    else:
        # --- Extract inner ZIP from outer ---
        print(f"  Extracting {inner_zip_name} from outer ZIP ...")
        z_outer = zipfile.ZipFile(io.BytesIO(outer_data))
        if inner_zip_name not in z_outer.namelist():
            msg = f"Inner ZIP '{inner_zip_name}' not found in archive"
            print(f"  [FAIL] {msg}")
            print(f"  Available: {z_outer.namelist()[:10]} ...")
            raise FileNotFoundError(msg)

        inner_data = z_outer.read(inner_zip_name)
        inner_cache = DATA_DIR / inner_zip_name
        inner_cache.write_bytes(inner_data)
        print(f"  [OK] Cached inner ZIP -> {inner_cache.name}"
              f" ({len(inner_data):,} bytes)")

        # --- Extract CSV from inner ZIP ---
        z_inner = zipfile.ZipFile(io.BytesIO(inner_data))
        if csv_name not in z_inner.namelist():
            # Try without "(Normalized)"
            alt_names = [n for n in z_inner.namelist() if n.endswith(".csv")]
            if alt_names:
                csv_name = alt_names[0]
                print(f"  Using alternate CSV name: {csv_name}")
            else:
                msg = f"CSV not found in {inner_zip_name}: {z_inner.namelist()}"
                raise FileNotFoundError(msg)

        raw_csv = z_inner.read(csv_name)
        cache_path.write_bytes(raw_csv)
        print(f"  [OK] Cached CSV -> {cache_key}"
              f" ({len(raw_csv):,} bytes)")

    # --- Load and filter ---
    size_mb = len(raw_csv) / (1024 ** 2)
    print(f"  Loading DataFrame ({size_mb:.0f} MB) ...")
    df = pd.read_csv(io.BytesIO(raw_csv), encoding="latin-1", low_memory=False)
    print(f"  Full CSV: {len(df):,} rows x {len(df.columns)} cols")

    # Standardize column names
    col_map = {
        "Area": "country",
        "Item": "item",
        "Element": "element",
        "Year": "year",
        "Unit": "unit",
        "Value": "value",
    }
    # Only rename columns that exist
    rename = {k: v for k, v in col_map.items() if k in df.columns}
    df = df.rename(columns=rename)

    # Filter
    mask = (
        df["item"].isin(item_filter)
        & df["country"].isin(COUNTRIES)
        & df["element"].isin(element_filter)
    )
    df_filt = df[mask].copy()
    print(f"  Filtered: {len(df_filt):,} rows (from {len(df):,})")

    # Clean
    df_filt["value"] = pd.to_numeric(df_filt["value"], errors="coerce")
    df_filt["year"] = pd.to_numeric(df_filt["year"], errors="coerce")

    # Drop rows where value is NaN
    before = len(df_filt)
    df_filt = df_filt.dropna(subset=["value"])
    if len(df_filt) < before:
        print(f"  Dropped {before - len(df_filt):,} rows with NaN values")

    # Keep only needed columns
    cols = ["country", "item", "element", "year", "unit", "value"]
    df_out = df_filt[cols].copy()

    return df_out


# ======================================================================
# Post-processing
# ======================================================================

def normalize_trade_elements(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize trade element names to snake_case."""
    elem_map = {
        "Export Quantity": "export_quantity",
        "Export Value": "export_value",
        "Import Quantity": "import_quantity",
        "Import Value": "import_value",
    }
    df["element"] = df["element"].map(elem_map).fillna(df["element"])
    return df


def normalize_fbs(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize FBS element names to snake_case; convert item names."""
    elem_map = {
        "Food supply (kcal/capita/day)": "food_supply_kcal_per_capita_day",
        "Protein supply quantity (g/capita/day)": "protein_g_per_capita_day",
        "Fat supply quantity (g/capita/day)": "fat_g_per_capita_day",
        "Import Quantity": "import_quantity",
        "Domestic supply quantity": "domestic_supply_quantity",
        "Production": "production",
    }
    df["element"] = df["element"].map(elem_map).fillna(df["element"])
    df["item"] = df["item"].map(FBS_ITEM_TO_COMMODITY).fillna(df["item"])
    return df


# ======================================================================
# Main
# ======================================================================

def main() -> int:
    print("=" * 70)
    print("L04_fao_trade -- FAO FAOSTAT Agricultural Trade Data")
    print(f"Start: {datetime.now().isoformat()}")
    print(f"Commodities: {len(TRADE_COMMODITIES)}  |  Countries: {len(COUNTRIES)}")
    print(f"Trade elements: {len(TRADE_ELEMENTS)}  |  FBS elements: {len(FBS_ELEMENTS)}")
    print(f"Source: {OUTER_ZIP_PATH}")
    print("=" * 70)

    # --- Check source ZIP exists ---
    if not OUTER_ZIP_PATH.exists():
        print(f"\n[FAIL] FAOSTAT.zip not found at {OUTER_ZIP_PATH}")
        print("Run L03_fao_faostat.py first to download the bulk ZIP.")
        return 1

    size_gb = OUTER_ZIP_PATH.stat().st_size / (1024 ** 3)
    print(f"\nSource ZIP: {size_gb:.2f} GB")

    # --- Read outer ZIP ---
    print("\n--- Reading outer ZIP ---")
    outer_data, zip_end = read_outer_zip()
    print(f"  [OK] Read {zip_end:,} bytes ({zip_end / (1024**3):.2f} GB)")

    # ==================================================================
    # 1. TRADE DATA
    # ==================================================================
    print("\n" + "=" * 60)
    print("1. Trade Crops Livestock")
    print("=" * 60)
    try:
        trade_df = extract_trade_crops_livestock(outer_data)
    except FileNotFoundError as exc:
        print(f"\n[FAIL] Trade extraction failed: {exc}")
        trade_df = pd.DataFrame()

    if not trade_df.empty:
        trade_df = normalize_trade_elements(trade_df)

        # Save
        trade_path = PROCESSED_DIR / "fao_ag_trade.csv"
        trade_df.to_csv(trade_path, index=False)
        n_countries = trade_df["country"].nunique()
        n_items = trade_df["item"].nunique()
        n_elements = trade_df["element"].nunique()
        yrs = trade_df["year"].dropna()
        yr_range = f"{int(yrs.min())}–{int(yrs.max())}" if not yrs.empty else "n/a"
        size_mb = trade_path.stat().st_size / (1024 ** 2)

        print(f"\n  Trade output:")
        print(f"    Records:    {len(trade_df):,}")
        print(f"    Countries:  {n_countries}")
        print(f"    Items:      {n_items}")
        print(f"    Elements:   {n_elements}")
        print(f"    Years:      {yr_range}")
        print(f"    Size:       {size_mb:.2f} MB")
        print(f"    Path:       {trade_path}")
    else:
        print("\n  [WARN] No trade data extracted")

    # ==================================================================
    # 2. FOOD BALANCE SHEETS
    # ==================================================================
    print("\n" + "=" * 60)
    print("2. Food Balance Sheets (FBS)")
    print("=" * 60)
    try:
        fbs_df = extract_food_balance_sheets(outer_data)
    except FileNotFoundError as exc:
        print(f"\n[FAIL] FBS extraction failed: {exc}")
        fbs_df = pd.DataFrame()

    if not fbs_df.empty:
        fbs_df = normalize_fbs(fbs_df)

        # Save
        fbs_path = PROCESSED_DIR / "fao_food_supply.csv"
        fbs_df.to_csv(fbs_path, index=False)
        n_countries = fbs_df["country"].nunique()
        n_items = fbs_df["item"].nunique()
        n_elements = fbs_df["element"].nunique()
        yrs = fbs_df["year"].dropna()
        yr_range = f"{int(yrs.min())}–{int(yrs.max())}" if not yrs.empty else "n/a"
        size_mb = fbs_path.stat().st_size / (1024 ** 2)

        print(f"\n  FBS output:")
        print(f"    Records:    {len(fbs_df):,}")
        print(f"    Countries:  {n_countries}")
        print(f"    Items:      {n_items}")
        print(f"    Elements:   {n_elements}")
        print(f"    Years:      {yr_range}")
        print(f"    Size:       {size_mb:.2f} MB")
        print(f"    Path:       {fbs_path}")

        # Print element breakdown
        print(f"\n  Elements breakdown:")
        for elem in sorted(fbs_df["element"].unique()):
            n = (fbs_df["element"] == elem).sum()
            print(f"    {elem}: {n:,} rows")
    else:
        print("\n  [WARN] No FBS data extracted")

    # ==================================================================
    # Summary
    # ==================================================================
    print("\n" + "=" * 70)
    print("EXTRACTION COMPLETE")
    print("=" * 70)
    if not trade_df.empty:
        print(f"  fao_ag_trade.csv:     {len(trade_df):,} records")
        print(f"    Elements: {', '.join(sorted(trade_df['element'].unique()))}")
    if not fbs_df.empty:
        print(f"  fao_food_supply.csv:   {len(fbs_df):,} records")
        print(f"    Elements: {', '.join(sorted(fbs_df['element'].unique()))}")

    print(f"\nEnd: {datetime.now().isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())