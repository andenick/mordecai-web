"""
P04_commodity_prices.py
Inputs: L09 (WB Pink Sheet), L01 (NASS farm prices)
Output: data/processed/panel_commodity_prices.csv

Cleans and combines commodity price series (global + US farm prices).
"""

import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW_COMM = BASE / "data" / "raw" / "commodity"
RAW_NASS = BASE / "data" / "raw" / "nass"
OUT = BASE / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)


def load_wb_prices():
    """Load World Bank Pink Sheet tidy data."""
    csv = RAW_COMM / "wb_commodity_prices_tidy.csv"
    if csv.exists():
        df = pd.read_csv(csv, parse_dates=["date"])
        df["source"] = "World Bank Pink Sheet"
        print(f"Loaded WB: {len(df):,} rows, {df['commodity'].nunique()} commodities")
        return df
    
    # Fallback: parse from raw Excel
    xlsx = sorted(RAW_COMM.glob("CMO-Historical-Data-Monthly*.xlsx"))
    if not xlsx:
        print("No WB Pink Sheet data found")
        return None
    
    # Use L09's agricultural selection, dates and units on a cold cache too.
    from L09_wb_commodity import parse_pink_sheet
    tidy, _ = parse_pink_sheet(xlsx[-1])
    tidy["source"] = "World Bank Pink Sheet"
    print(f"Parsed WB: {len(tidy):,} rows")
    return tidy


def load_nass_prices():
    """Load US farm-gate prices from NASS."""
    csv = RAW_NASS / "nass_crops_all.csv"
    if not csv.exists():
        return None
    
    df = pd.read_csv(csv, low_memory=False)
    prices = df[df["statisticcat_desc"] == "PRICE RECEIVED"].copy()
    if len(prices) == 0:
        return None
    
    prices["Value"] = pd.to_numeric(prices["Value"].astype("string").str.replace(",", "", regex=False), errors="coerce")
    prices["year"] = pd.to_numeric(prices["year"], errors="coerce")
    
    out = prices[["year", "commodity_desc", "state_name", "agg_level_desc", "Value", "unit_desc"]].copy()
    out.columns = ["year", "commodity", "state", "geo_level", "price", "unit"]
    out["date"] = pd.to_datetime(out["year"].astype(int).astype(str) + "-01-01")
    out["source"] = "USDA NASS"
    out["frequency"] = "annual"
    print(f"NASS prices: {len(out):,} rows")
    return out


def combine(wb, nass):
    """Combine global and US prices into one panel."""
    frames = []
    columns = ["date", "series", "value", "source", "frequency", "unit", "state", "geo_level"]
    if wb is not None:
        wb = wb.rename(columns={"date": "date", "commodity": "series", "price": "value"})
        wb["frequency"] = "monthly"
        wb["state"] = pd.NA
        wb["geo_level"] = "GLOBAL"
        frames.append(wb[columns])
    
    if nass is not None:
        nass = nass.rename(columns={"date": "date", "commodity": "series", "price": "value"})
        frames.append(nass[columns])
    
    if not frames:
        raise FileNotFoundError("Run the L09 or L01 price loader first")
    panel = pd.concat(frames, ignore_index=True)
    panel = panel.sort_values(["series", "date"])
    return panel


def main():
    wb = load_wb_prices()
    nass = load_nass_prices()
    panel = combine(wb, nass)
    
    out_path = OUT / "panel_commodity_prices.csv"
    panel.to_csv(out_path, index=False)
    
    print(f"\n=== P04: Commodity Prices ===")
    print(f"Total: {len(panel):,} rows")
    print(f"Series: {panel['series'].nunique()}")
    print(f"Sources: {panel['source'].unique()}")
    print(f"Dates: {panel['date'].min().date()} to {panel['date'].max().date()}")
    print(f"Saved: {out_path} ({out_path.stat().st_size/1e6:.1f} MB)")
    return panel


if __name__ == "__main__":
    main()