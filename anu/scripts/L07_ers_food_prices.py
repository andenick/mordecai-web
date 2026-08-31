#!/usr/bin/env python3
"""
L07_ers_food_prices.py -- Download USDA ERS Food Price Outlook Data.

Downloads food CPI annual percent changes and 12-18 month price forecasts
from the USDA Economic Research Service (ERS) Food Price Outlook.

Data product: https://www.ers.usda.gov/data-products/food-price-outlook

Three datasets are downloaded:
  1. Annual percent changes in selected CPI, 1974-2025 (realized values)
  2. Current CPI changes and forecasts, 2023-2026 (monthly + forecasts)
  3. Historical CPI forecast series, 2002-present (monthly prediction intervals)

ERS publishes ANNUAL percent changes and forecasts -- not monthly CPI index levels.
Monthly CPI index levels are available from the BLS.  ERS data is the canonical
source for USDA food price forecasts with category-level detail.

Key categories:
  - All food, Food at home, Food away from home
  - Meats, poultry, and fish (beef/veal, pork, other meats, poultry, fish/seafood)
  - Cereals and bakery products
  - Dairy products, Eggs
  - Fruits and vegetables (fresh fruits, fresh vegetables, processed)
  - Fats and oils, Sugar and sweets
  - Nonalcoholic beverages, Other foods

Outputs:
  - food_price_outlook_annual.csv     (category, year, percent_change, is_forecast)
  - food_price_outlook_current.csv    (category hierarchy + attribute + value + is_forecast)
  - food_price_outlook_forecast_history.csv (monthly forecast tracker: when + what was forecast)

Cached:
  - data/raw/ers/ers_food_cpi_annual_1974_2025.csv
  - data/raw/ers/ers_food_cpi_current_2023_2026.csv
  - data/raw/ers/ers_food_cpi_forecast_history.csv

Filepath Safety: pathlib.Path throughout. Forward slashes. No backslash strings.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

# ── Paths (ALL pathlib -- Filepath Safety Rule) ─────────────────────
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "ers"
OUTPUT_DIR = ROOT / "data" / "processed"

DATA_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Download URLs ───────────────────────────────────────────────────
# Verified 2026-07-07 from ERS Food Price Outlook / File Downloads section.
ERS_BASE = "https://www.ers.usda.gov"

URLS: dict[str, tuple[str, str]] = {
    "annual_1974_2025": (
        f"{ERS_BASE}/media/6462/"
        "annual-percent-changes-in-selected-consumer-price-indexes-1974-through-2025.csv",
        "ers_food_cpi_annual_1974_2025.csv",
    ),
    "current_2023_2026": (
        f"{ERS_BASE}/media/6460/"
        "changes-in-consumer-price-indexes-2023-through-2026.csv",
        "ers_food_cpi_current_2023_2026.csv",
    ),
    "forecast_history": (
        f"{ERS_BASE}/media/6464/"
        "historical-consumer-price-index-cpi-forecast-series.csv",
        "ers_food_cpi_forecast_history.csv",
    ),
}

# ── Helpers ──────────────────────────────────────────────────────────

def download_if_needed(name: str, url: str, local_name: str) -> Path:
    """Download a CSV if not already cached. Returns path to cached file."""
    dest = DATA_DIR / local_name
    if dest.exists():
        size_kb = dest.stat().st_size / 1024
        print(f"  [{name}] Cache hit: {local_name} ({size_kb:.1f} KB)")
        return dest

    print(f"  [{name}] Downloading ...", end="", flush=True)
    try:
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        size_kb = len(resp.content) / 1024
        print(f" {size_kb:.1f} KB -> {local_name}")
        return dest
    except Exception as exc:
        print(f" FAILED: {exc}")
        raise


# ── Processing ───────────────────────────────────────────────────────

def process_annual_historical(csv_path: Path) -> pd.DataFrame:
    """
    Process annual CPI percent changes (1974-2025).

    Schema: "Consumer Price Index item", "Year", "Percent change"

    Returns long-format DataFrame:
      category, year, percent_change, is_forecast
    """
    print("\n--- Annual Historical CPI (1974-2025) ---")
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    # Clean up -- the CSV uses bare double-quotes on the "Meats" category
    # (some rows have stray newlines). Drop any header reappearances.
    df = df[df["Consumer Price Index item"] != "Consumer Price Index item"].copy()

    df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
    df["Percent change"] = pd.to_numeric(df["Percent change"], errors="coerce")
    df = df.dropna(subset=["Year", "Percent change"])

    df["Year"] = df["Year"].astype(int)

    out = pd.DataFrame({
        "category": df["Consumer Price Index item"],
        "year": df["Year"],
        "percent_change": df["Percent change"],
        "is_forecast": False,
    })

    categories = sorted(out["category"].unique())
    yr_min, yr_max = out["year"].min(), out["year"].max()
    print(f"  Records: {len(out):,}")
    print(f"  Years:   {yr_min}-{yr_max}")
    print(f"  Categories: {len(categories)}")
    for c in categories:
        print(f"    - {c}")

    return out.sort_values(["category", "year"]).reset_index(drop=True)


def process_current_forecasts(csv_path: Path) -> pd.DataFrame:
    """
    Process the 2023-2026 CPI changes and forecast file.

    Schema: Top-level, Aggregate, Mid-level, Low-level, Disaggregate,
            Attribute, Unit, Value

    Attributes include:
      - Relative importance (not a price change -- weight in CPI basket)
      - Month-to-month changes
      - Year-over-year changes
      - Year-to-date avg. changes
      - Annual 2023 / 2024 / 2025 (realized)
      - 20-year historical average
      - Lower/Mid/Upper bound of prediction interval 2026 (forecasts)

    Returns long-format with:
      top_level, aggregate, mid_level, low_level, disaggregate,
      attribute, year, unit, value, is_forecast
    """
    print("\n--- Current CPI & Forecasts (2023-2026) ---")
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    # Drop header reappearances
    df = df[df["Top-level"] != "Top-level"].copy()

    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df = df.dropna(subset=["Value"])

    # Parse year from attribute string
    # "Annual 2023" -> 2023, "Mid point of prediction interval 2026" -> 2026
    def _extract_year(attr: str) -> int | None:
        import re
        m = re.search(r"20\d{2}", str(attr))
        return int(m.group()) if m else None

    # Determine if this is a forecast
    def _is_forecast(attr: str) -> bool:
        a = str(attr).lower()
        return any(kw in a for kw in [
            "prediction interval", "lower bound", "mid point", "upper bound",
        ])

    # Determine if it's a realized annual value
    def _is_annual_realized(attr: str) -> bool:
        return str(attr).startswith("Annual ")

    out_rows = []
    for _, row in df.iterrows():
        attr = str(row["Attribute"])
        year = _extract_year(attr)
        is_fc = _is_forecast(attr)
        is_realized = _is_annual_realized(attr)

        out_rows.append({
            "top_level": row.get("Top-level", ""),
            "aggregate": row.get("Aggregate", ""),
            "mid_level": row.get("Mid-level", ""),
            "low_level": row.get("Low-level", ""),
            "disaggregate": row.get("Disaggregate", ""),
            "attribute": attr,
            "year": year,
            "unit": row["Unit"],
            "value": row["Value"],
            "is_forecast": is_fc,
            "is_realized_annual": is_realized,
        })

    out = pd.DataFrame(out_rows)

    n_rows = len(out)
    n_fc = int(out["is_forecast"].sum())
    n_realized = int(out["is_realized_annual"].sum())
    mid_vals = out["mid_level"].fillna("").unique()
    categories = sorted([c for c in mid_vals if c])

    print(f"  Records:   {n_rows:,}")
    print(f"  Forecasts: {n_fc:,}")
    print(f"  Realized annual: {n_realized:,}")
    print(f"  Mid-level categories: {len(categories)}")
    for c in categories:
        print(f"    - {c}")

    return out


def process_forecast_history(csv_path: Path) -> pd.DataFrame:
    """
    Process the historical CPI forecast series.

    Schema: Consumer Price Index item, Month of forecast, Year of forecast,
            Year being forecast, Attribute, Forecast percent change

    Where Attribute ∈ {Lower bound of prediction interval,
                        Mid point of prediction interval,
                        Upper bound of prediction interval}

    Returns:
      category, forecast_month, forecast_year, target_year,
      attribute, percent_change
    """
    print("\n--- Historical Forecast Series ---")
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]

    df = df[df["Consumer Price Index item"] != "Consumer Price Index item"].copy()

    df["Month of forecast"] = pd.to_numeric(df["Month of forecast"], errors="coerce")
    df["Year of forecast"] = pd.to_numeric(df["Year of forecast"], errors="coerce")
    df["Year being forecast"] = pd.to_numeric(df["Year being forecast"], errors="coerce")
    df["Forecast percent change"] = pd.to_numeric(df["Forecast percent change"], errors="coerce")
    df = df.dropna(subset=["Forecast percent change"])

    out = pd.DataFrame({
        "category": df["Consumer Price Index item"],
        "forecast_month": df["Month of forecast"].astype(int),
        "forecast_year": df["Year of forecast"].astype(int),
        "target_year": df["Year being forecast"].astype(int),
        "attribute": df["Attribute"],
        "percent_change": df["Forecast percent change"],
    })

    categories = sorted(out["category"].unique())
    fc_years = f"{out['forecast_year'].min()}-{out['forecast_year'].max()}"
    target_years = f"{out['target_year'].min()}-{out['target_year'].max()}"

    print(f"  Records:      {len(out):,}")
    print(f"  Forecast span: {fc_years}")
    print(f"  Target years:  {target_years}")
    print(f"  Categories:    {len(categories)}")

    return out


# ── Summary ──────────────────────────────────────────────────────────

def print_summary(
    annual: pd.DataFrame,
    current: pd.DataFrame,
    forecast_hist: pd.DataFrame,
) -> None:
    """Print a comprehensive summary of the extraction."""
    print()
    print("=" * 70)
    print("L07_ers_food_prices -- Extraction Summary")
    print("=" * 70)
    print(f"  Source:  USDA ERS Food Price Outlook")
    print(f"  URL:     https://www.ers.usda.gov/data-products/food-price-outlook")
    print()

    # Annual historical
    yr_min = int(annual["year"].min())
    yr_max = int(annual["year"].max())
    n_cats = annual["category"].nunique()
    print(f"  [1] Annual Historical CPI ({yr_min}-{yr_max})")
    print(f"      Records:   {len(annual):,}")
    print(f"      Categories: {n_cats}")
    print()

    # Current forecasts
    n_fc = int(current["is_forecast"].sum())
    n_real = int(current["is_realized_annual"].sum())
    print(f"  [2] Current CPI & Forecasts (2023-2026)")
    print(f"      Records:        {len(current):,}")
    print(f"      Forecast rows:  {n_fc:,}")
    print(f"      Realized annual:{n_real:,}")
    mid_vals = current["mid_level"].fillna("").unique()
    mid_cats = sorted([c for c in mid_vals if c])
    print(f"      Mid-level cats: {len(mid_cats)}")
    for c in mid_cats:
        print(f"        - {c}")
    print()

    # Historical forecasts
    fc_yr_min = int(forecast_hist["forecast_year"].min())
    fc_yr_max = int(forecast_hist["forecast_year"].max())
    tg_yr_min = int(forecast_hist["target_year"].min())
    tg_yr_max = int(forecast_hist["target_year"].max())
    print(f"  [3] Historical Forecast Series")
    print(f"      Records:       {len(forecast_hist):,}")
    print(f"      Forecast span: {fc_yr_min:04d}-{fc_yr_max:04d}")
    print(f"      Target years:  {tg_yr_min:04d}-{tg_yr_max:04d}")
    print(f"      Categories:    {forecast_hist['category'].nunique()}")

    print()
    print("  Output files:")
    print(f"    {OUTPUT_DIR / 'food_price_outlook_annual.csv'}")
    print(f"    {OUTPUT_DIR / 'food_price_outlook_current.csv'}")
    print(f"    {OUTPUT_DIR / 'food_price_outlook_forecast_history.csv'}")
    print()
    print("  Note: ERS publishes ANNUAL percent changes, not monthly CPI index")
    print("  levels. For monthly CPI index levels (1982-84=100), use BLS data")
    print("  via FRED series (CPIUFDNS, CUSR0000SAF11, etc.) or the BLS API.")
    print()


# ── Main ─────────────────────────────────────────────────────────────

def main() -> int:
    print("=" * 70)
    print("L07_ers_food_prices -- USDA ERS Food Price Outlook")
    print(f"Start: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 70)

    # ── Step 1: Download raw files ──────────────────────────────────
    print("\n[1/4] Downloading raw files ...")
    cache_paths: dict[str, Path] = {}
    for name, (url, local_name) in URLS.items():
        cache_paths[name] = download_if_needed(name, url, local_name)

    # ── Step 2: Process annual historical data ──────────────────────
    print("\n[2/4] Processing annual historical CPI ...")
    annual = process_annual_historical(cache_paths["annual_1974_2025"])
    annual_path = OUTPUT_DIR / "food_price_outlook_annual.csv"
    annual.to_csv(annual_path, index=False)
    print(f"  -> {annual_path} ({len(annual):,} rows)")

    # ── Step 3: Process current forecasts ───────────────────────────
    print("\n[3/4] Processing current CPI & forecasts ...")
    current = process_current_forecasts(cache_paths["current_2023_2026"])
    current_path = OUTPUT_DIR / "food_price_outlook_current.csv"
    current.to_csv(current_path, index=False)
    print(f"  -> {current_path} ({len(current):,} rows)")

    # ── Step 4: Process historical forecast series ──────────────────
    print("\n[4/4] Processing historical forecast series ...")
    forecast_hist = process_forecast_history(cache_paths["forecast_history"])
    fh_path = OUTPUT_DIR / "food_price_outlook_forecast_history.csv"
    forecast_hist.to_csv(fh_path, index=False)
    print(f"  -> {fh_path} ({len(forecast_hist):,} rows)")

    # ── Summary ────────────────────────────────────────────────────
    print_summary(annual, current, forecast_hist)

    print(f"\nEnd: {datetime.now(timezone.utc).isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())