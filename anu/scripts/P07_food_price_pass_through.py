#!/usr/bin/env python3
"""
P07_food_price_pass_through.py

Build a panel linking farm-level commodity prices to retail food prices and
compute pass-through rates (β from rolling 10-year regression).

Data sources:
  - NASS PRICE RECEIVED (JSON): corn, soybeans, wheat (monthly, $/BU)
  - World Bank commodity prices: beef, chicken, maize, soybeans, wheat (monthly)
  - ERS Food CPI: annual percent changes by category (1974-2025)

Output:
  data/processed/panel_pass_through.csv
  Columns: year, category, farm_price_change, food_cpi_change, pass_through_beta

Method:
  1. Compute annual average prices from NASS + WB monthly data
  2. Compute year-over-year percent changes for each commodity
  3. Build farm price index = equal-weighted avg of commodity % changes
  4. Merge with ERS food CPI annual changes
  5. Rolling 10-year regression: ΔCPI_food = α + β·ΔP_farm(t-1) + ε
  6. Asymmetry test: separate β for rising vs falling farm prices
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

# ── Paths ───────────────────────────────────────────────────────────────────
PKG_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PKG_ROOT / "data" / "raw"
NASS_DIR = RAW_DIR / "nass"
WB_PATH = RAW_DIR / "commodity/wb_commodity_prices_tidy.csv"
ERS_PATH = RAW_DIR / "ers/ers_food_cpi_annual_1974_2025.csv"
OUT_DIR = PKG_ROOT / "data" / "processed"
OUT_PATH = OUT_DIR / "panel_pass_through.csv"

# ── ERS food CPI categories for pass-through analysis ───────────────────────
ERS_CATEGORIES = [
    "All food",
    "Food at home",
    "Food away from home",
    "Meats",
    "Beef and veal",
    "Pork",
    "Poultry",
    "Cereals and bakery products",
    "Dairy products",
    "Eggs",
    "Fresh fruits and vegetables",
    "Fruits and vegetables",
]


def load_nass_crop_prices(nass_dir: Path, commodity: str) -> pd.Series:
    """
    Load NASS PRICE RECEIVED for a crop commodity from JSON.
    Returns annual average $/BU series indexed by year.
    """
    fname_map = {
        "corn": "nass_CORN_PRICE_RECEIVED_NATIONAL_20260707.json",
        "soybeans": "nass_SOYBEANS_PRICE_RECEIVED_NATIONAL_20260707.json",
        "wheat": "nass_WHEAT_PRICE_RECEIVED_NATIONAL_20260707.json",
    }
    if commodity not in fname_map:
        raise ValueError(f"No NASS file mapped for commodity: {commodity}")

    with open(nass_dir / fname_map[commodity]) as fh:
        data = json.load(fh)

    records = data["data"]
    df = pd.DataFrame(records)
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df["year"] = pd.to_numeric(df["year"], errors="coerce")

    # Filter to national, GRAIN (for corn), $/BU
    mask = (
        (df["agg_level_desc"] == "NATIONAL")
        & (df["statisticcat_desc"] == "PRICE RECEIVED")
        & (df["unit_desc"] == "$ / BU")
    )
    if commodity == "corn":
        mask &= df["short_desc"].str.contains("GRAIN", na=False)
    if commodity == "wheat":
        # For wheat, take ALL CLASSES only (avoid double-counting sub-varieties)
        mask &= df["class_desc"].str.contains("ALL CLASSES", na=False)

    df = df[mask].copy()

    # Annual average price
    annual = df.groupby("year")["Value"].mean()
    annual.name = commodity
    return annual


def load_wb_commodity_prices(wb_path: Path) -> pd.DataFrame:
    """
    Load World Bank commodity prices, annualise, return wide DataFrame
    with commodities as columns indexed by year.
    """
    df = pd.read_csv(wb_path)
    df["date"] = pd.to_datetime(df["date"])
    df["year"] = df["date"].dt.year
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    # Map WB commodity names to short labels
    wb_map = {
        "Maize": "maize_wb",
        "Soybeans": "soybeans_wb",
        "Wheat, US HRW": "wheat_wb",
        "Beef **": "beef",
        "Chicken **": "chicken",
    }

    annual_prices = {}
    for wb_name, label in wb_map.items():
        sub = df[df["commodity"] == wb_name].copy()
        if sub.empty:
            continue
        annual_avg = sub.groupby("year")["price"].mean()
        annual_prices[label] = annual_avg

    return pd.DataFrame(annual_prices)


def build_farm_price_index(nass_dir: Path, wb_path: Path) -> pd.DataFrame:
    """
    Build farm price index: annual % changes for NASS crops + WB livestock,
    combined into an equal-weighted index of commodity percent changes.
    """
    # Load NASS crop prices (annual $/BU)
    nass_corn = load_nass_crop_prices(nass_dir, "corn")
    nass_soy = load_nass_crop_prices(nass_dir, "soybeans")
    nass_wheat = load_nass_crop_prices(nass_dir, "wheat")

    # Load WB prices (annual $)
    wb_prices = load_wb_commodity_prices(wb_path)

    # Combine all annual price levels
    prices = pd.DataFrame(
        {
            "corn": nass_corn,
            "soybeans": nass_soy,
            "wheat": nass_wheat,
        }
    )
    prices = prices.join(wb_prices, how="outer")
    prices = prices.sort_index()

    # Compute year-over-year percent changes for all commodities
    pct_changes = prices.pct_change() * 100

    # Farm price index: equal-weighted average of available commodity % changes
    # Use NASS crops first; WB as fallback for crops; WB only for livestock
    components = {
        "corn": "corn",
        "soybeans": "soybeans",
        "wheat": "wheat",
        "beef": "beef",
        "chicken": "chicken",
    }

    available = [col for col in components.values() if col in pct_changes.columns]
    print(f"  Farm index components: {available}")
    print(f"  Price level coverage: {prices[available].notna().sum().to_dict()}")

    farm_idx = pct_changes[available].mean(axis=1, skipna=True)
    farm_idx.name = "farm_price_change"
    farm_idx = farm_idx.dropna()

    return farm_idx


def load_ers_food_cpi(ers_path: Path) -> pd.DataFrame:
    """Load ERS food CPI annual percent changes, pivot to wide (year × category)."""
    df = pd.read_csv(ers_path)
    df = df.rename(
        columns={
            "Consumer Price Index item": "category",
            "Year": "year",
            "Percent change": "percent_change",
        }
    )
    df["percent_change"] = pd.to_numeric(df["percent_change"], errors="coerce")
    # Filter to categories of interest
    df = df[df["category"].isin(ERS_CATEGORIES)]
    return df


def rolling_pass_through(
    food: pd.Series,
    farm: pd.Series,
    window: int = 10,
) -> pd.Series:
    """
    Compute rolling pass-through β from:
        ΔCPI_food_t = α + β · ΔP_farm_{t-1} + ε

    Uses expanding-until-window, then rolling window.
    Returns Series of β coefficients indexed by year.
    """
    # Align on years
    common = food.index.intersection(farm.index)
    food = food.loc[common].sort_index()
    farm = farm.loc[common].sort_index()

    years = list(food.index)
    n = len(years)
    betas = {}

    for i in range(window, n + 1):
        if i < window:
            continue
        start_idx = max(0, i - window)
        y = food.iloc[start_idx:i].values
        x = farm.iloc[start_idx:i].values
        # Remove any NaN
        valid = ~(np.isnan(y) | np.isnan(x))
        y, x = y[valid], x[valid]
        if len(y) < 5:  # need minimum observations
            continue
        slope, intercept, r, p, se = stats.linregress(x, y)
        betas[years[i - 1]] = slope

    return pd.Series(betas, name="pass_through_beta")


def asymmetry_test(
    food: pd.Series,
    farm: pd.Series,
    window: int = 10,
) -> pd.DataFrame:
    """
    Test for asymmetric pass-through:
    Does the pass-through coefficient differ when farm prices are rising vs falling?

    For each rolling window, compute separate β for positive and negative
    farm price changes (using interaction specification).
    """
    # Align on years
    common = food.index.intersection(farm.index)
    food = food.loc[common].sort_index()
    farm = farm.loc[common].sort_index()

    years = list(food.index)
    n = len(years)
    results = []

    for i in range(window, n + 1):
        start_idx = max(0, i - window)
        y = food.iloc[start_idx:i].values
        x = farm.iloc[start_idx:i].values
        valid = ~(np.isnan(y) | np.isnan(x))
        y, x = y[valid], x[valid]
        if len(y) < 5:
            continue

        # Rising and falling dummies
        rising = (x >= 0).astype(float)
        falling = (x < 0).astype(float)
        x_rise = x * rising
        x_fall = x * falling

        try:
            # Regression: y = α + β₁·x_rise + β₂·x_fall + ε
            X = np.column_stack([np.ones(len(y)), x_rise, x_fall])
            coeffs, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
            results.append(
                {
                    "year": years[i - 1],
                    "beta_rising": coeffs[1],
                    "beta_falling": coeffs[2],
                    "asymmetry_ratio": (
                        coeffs[1] / coeffs[2] if coeffs[2] != 0 else np.nan
                    ),
                }
            )
        except np.linalg.LinAlgError:
            results.append(
                {
                    "year": years[i - 1],
                    "beta_rising": np.nan,
                    "beta_falling": np.nan,
                    "asymmetry_ratio": np.nan,
                }
            )

    return pd.DataFrame(results)


def main():
    print("=" * 70)
    print("P07: Food Price Pass-Through")
    print("=" * 70)

    # ── 1. Build farm price index ────────────────────────────────────────
    print("\n[1/4] Building farm price index from NASS + WB data...")
    farm_idx = build_farm_price_index(NASS_DIR, WB_PATH)
    print(f"  Farm index: {farm_idx.index.min()}-{farm_idx.index.max()} "
          f"({len(farm_idx)} years)")
    print(f"  Mean change: {farm_idx.mean():.2f}%, Std: {farm_idx.std():.2f}%")

    # ── 2. Load ERS food CPI data ────────────────────────────────────────
    print("\n[2/4] Loading ERS food CPI data...")
    ers = load_ers_food_cpi(ERS_PATH)
    print(f"  {len(ers)} observations, {ers['category'].nunique()} categories")
    print(f"  Years: {ers['year'].min()}-{ers['year'].max()}")

    # ── 3. Compute pass-through for each category ────────────────────────
    print("\n[3/4] Computing rolling pass-through coefficients...")
    all_rows = []

    for cat in ERS_CATEGORIES:
        cat_data = ers[ers["category"] == cat].set_index("year")["percent_change"]
        cat_data = cat_data.sort_index()

        if len(cat_data.dropna()) < 10:
            print(f"  {cat}: insufficient data, skipping")
            continue

        # Lag farm price index by 1 year and align
        farm_lagged = farm_idx.shift(1).dropna()
        food_aligned = cat_data.loc[cat_data.index.intersection(farm_lagged.index)]
        farm_aligned = farm_lagged.loc[food_aligned.index]

        # Compute pass-through
        pt = rolling_pass_through(food_aligned, farm_aligned, window=10)

        for year in food_aligned.index:
            if year >= food_aligned.index.min() + 9:  # need 10 obs
                all_rows.append(
                    {
                        "year": year,
                        "category": cat,
                        "farm_price_change": farm_idx.get(year, np.nan),
                        "food_cpi_change": cat_data.get(year, np.nan),
                        "pass_through_beta": pt.get(year, np.nan),
                    }
                )

    panel = pd.DataFrame(all_rows)
    panel = panel.sort_values(["category", "year"]).reset_index(drop=True)

    # ── 4. Write output ──────────────────────────────────────────────────
    print(f"\n[4/4] Writing output to {OUT_PATH}...")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    panel.to_csv(OUT_PATH, index=False, float_format="%.3f")

    # ── Summary statistics ───────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("RESULTS SUMMARY")
    print("=" * 70)
    print(f"Years covered:    {panel['year'].min():.0f} - {panel['year'].max():.0f}")
    print(f"Categories:       {panel['category'].nunique()}")
    print(f"Total rows:       {len(panel)}")

    print("\nAverage pass-through coefficient (beta) by category:")
    avg_pt = panel.groupby("category")["pass_through_beta"].mean().sort_values()
    for cat, val in avg_pt.items():
        marker = " <-- HIGHEST" if val == avg_pt.max() else ""
        print(f"  {cat:<38s} beta = {val:6.3f}{marker}")

    overall_mean = panel['pass_through_beta'].mean()
    print(f"\nOverall mean beta: {overall_mean:.3f}")

    # ── Asymmetry test for key categories ────────────────────────────────
    print("\n" + "=" * 70)
    print("ASYMMETRY TEST (rising vs falling farm prices)")
    print("=" * 70)
    asymmetry_results = {}

    for cat in ["All food", "Food at home", "Meats", "Cereals and bakery products"]:
        cat_data = ers[ers["category"] == cat].set_index("year")["percent_change"]
        farm_lagged = farm_idx.shift(1).dropna()
        food_aligned = cat_data.loc[cat_data.index.intersection(farm_lagged.index)]
        farm_aligned = farm_lagged.loc[food_aligned.index]

        asym = asymmetry_test(food_aligned, farm_aligned, window=10)
        if not asym.empty:
            avg_rise = asym["beta_rising"].mean()
            avg_fall = asym["beta_falling"].mean()
            avg_ratio = (asym["beta_rising"] / asym["beta_falling"]).mean()
            asymmetry_results[cat] = {
                "beta_rising": avg_rise,
                "beta_falling": avg_fall,
                "asymmetry_ratio": avg_ratio,
            }
            direction = (
                "rises FASTER than it falls"
                if avg_rise > avg_fall and avg_fall > 0
                else "no clear asymmetry"
            )
            print(
                f"  {cat:<38s} beta_rise={avg_rise:5.3f}  beta_fall={avg_fall:5.3f}  "
                f"ratio={avg_ratio:5.2f}  [{direction}]"
            )

    print(f"\nOutput written to: {OUT_PATH}")
    print("Done.")


if __name__ == "__main__":
    main()