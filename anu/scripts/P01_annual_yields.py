"""
P01_annual_yields.py
Inputs: L01 (NASS crops), L12 (Census of Ag)
Output: data/processed/panel_yields_us.csv
DPR Refs: DPR-01, DPR-12

Compiles US crop yields 1866-present from NASS annual survey and Census of Ag.
Canonical unit: t/ha. Parallel columns preserve original units (bu/ac, lb/ac).
"""

import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "raw" / "nass"
OUT = BASE / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

# --- Unit-aware yield conversion (t/ha) ---
# NASS reports yields in several units; conversion must respect the ACTUAL unit_desc,
# not just the commodity. Mixing units (e.g. CORN grain BU/AC vs silage TONS/AC) is a
# real data-quality bug, so we convert per-row by unit_desc and keep them as separate rows.
#
# Derivation:
#   lb/ac  -> t/ha : 0.453592 kg/lb * 1e-3 t/kg / 0.404686 ha/ac = 0.00112085
#   ton/ac -> t/ha : 0.9071847 t/short-ton / 0.404686 ha/ac = 2.24170
#   cwt/ac -> t/ha : 100 lb * 0.00112085 = 0.112085
#   bu/ac  -> t/ha : (lb_per_bushel[commodity]) * 0.00112085
LB_PER_BUSHEL = {
    "CORN": 56.0, "SOYBEANS": 60.0, "WHEAT": 60.0, "BARLEY": 48.0,
    "OATS": 32.0, "SORGHUM": 56.0, "RICE": 45.0,
}
LB_AC_TO_THA = 0.00112085
TON_AC_TO_THA = 2.24170
CWT_AC_TO_THA = 0.112085


def conversion_for(unit_desc, commodity):
    """Return (factor_to_tha, canonical_unit_label) for a NASS unit_desc."""
    u = str(unit_desc).strip().upper()
    if "TON" in u and "BU" not in u:        # TONS / ACRE (short tons, e.g. HAY, CORN silage)
        return TON_AC_TO_THA, "tons/ac"
    if "CWT" in u:                            # hundredweight / acre
        return CWT_AC_TO_THA, "cwt/ac"
    if "LB" in u:                             # LB / ACRE (e.g. RICE, COTTON)
        return LB_AC_TO_THA, "lb/ac"
    if "BU" in u:                            # BU / ACRE -> needs commodity bushel weight
        lb = LB_PER_BUSHEL.get(str(commodity).upper())
        if lb:
            return lb * LB_AC_TO_THA, "bu/ac"
    return None, None  # unknown unit -> dropped (no silent wrong conversion)


def load_nass_crops():
    """Load merged NASS crop data."""
    csv_path = RAW / "nass_crops_all.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"NASS merged CSV not found at {csv_path}")
    df = pd.read_csv(csv_path, low_memory=False)
    print(f"Loaded NASS: {len(df):,} rows")
    return df


def clean_yields(df):
    """Extract and clean yield data for major crops."""
    # Filter to yield data only
    yields = df[df["statisticcat_desc"] == "YIELD"].copy()
    
    # Filter to major commodities
    commodities = ["CORN", "SOYBEANS", "WHEAT", "COTTON", "HAY", "RICE", "BARLEY", "OATS", "SORGHUM"]
    yields = yields[yields["commodity_desc"].isin(commodities)]
    
    # Parse numeric values
    yields["Value"] = pd.to_numeric(yields["Value"].str.replace(",", ""), errors="coerce")
    yields["year"] = pd.to_numeric(yields["year"], errors="coerce")
    
    # Determine unit
    # Unit-aware conversion: respect the ACTUAL NASS unit_desc per row.
    # Aggregate by year/commodity/state/geo AND unit (so grain bu/ac and silage tons/ac
    # stay as separate rows instead of being averaged into nonsense).
    yields["unit"] = yields["unit_desc"].fillna("").str.strip()
    panel = yields.groupby(
        ["year", "commodity_desc", "state_name", "agg_level_desc", "unit"],
        as_index=False,
    )["Value"].mean()
    panel = panel.rename(columns={
        "commodity_desc": "commodity",
        "state_name": "state",
        "agg_level_desc": "geo_level",
        "Value": "yield_original",
    })

    # Apply unit-aware conversion (drop rows whose unit we cannot convert honestly)
    conv = panel.apply(lambda r: conversion_for(r["unit"], r["commodity"]), axis=1, result_type="expand")
    conv.columns = ["conversion", "unit_original"]
    panel = pd.concat([panel, conv], axis=1)
    dropped = panel["conversion"].isna().sum()
    if dropped:
        print(f"  [P01] dropping {dropped} rows with unconvertible units")
    panel = panel.dropna(subset=["conversion"]).copy()
    panel["conversion"] = panel["conversion"].astype(float)
    panel["yield_tha"] = panel["yield_original"] * panel["conversion"]

    # Sort
    panel = panel.sort_values(["commodity", "geo_level", "state", "year"])
    return panel


def main():
    df = load_nass_crops()
    panel = clean_yields(df)
    
    # Save
    out_path = OUT / "panel_yields_us.csv"
    panel.to_csv(out_path, index=False)
    
    print(f"\n=== P01: US Crop Yields ===")
    print(f"Records: {len(panel):,}")
    print(f"Commodities: {panel['commodity'].nunique()}")
    print(f"Years: {int(panel['year'].min())}-{int(panel['year'].max())}")
    print(f"Geo levels: {panel['geo_level'].unique()}")
    print(f"Saved: {out_path} ({out_path.stat().st_size/1e6:.1f} MB)")
    
    # Quick stats
    for crop in ["CORN", "SOYBEANS", "WHEAT"]:
        nat = panel[(panel["commodity"] == crop) & (panel["geo_level"] == "NATIONAL")]
        if len(nat) > 0:
            latest = nat[nat["year"] == nat["year"].max()]
            print(f"  {crop}: {latest['yield_tha'].values[0]:.1f} t/ha ({latest['yield_original'].values[0]:.1f} {latest['unit_original'].values[0]}) in {int(latest['year'].values[0])}")
    
    return panel


if __name__ == "__main__":
    main()