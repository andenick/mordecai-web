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
    
    raw = pd.read_excel(xlsx[-1], sheet_name="Monthly Prices", header=None)
    names = [str(n).strip() for n in raw.iloc[4].tolist()]
    data = raw.iloc[6:].copy()
    data.columns = ["date"] + names[1:]
    
    ag_cols = [c for c in data.columns if c != "date" and c not in
               ["Aluminum","Iron ore, cfr spot","Copper","Lead","Tin","Nickel","Zinc","Gold","Platinum","Silver"]]
    df = data[["date"] + ag_cols].copy()
    # "YYYYMmm" parse (year=s[:4], month=s[5:7]) -- see the L09 fix note.
    _d = df["date"].astype(str).str.strip()
    _yr = pd.to_numeric(_d.str[:4], errors="coerce")
    _mo = pd.to_numeric(_d.str[5:7], errors="coerce")
    df["date"] = pd.to_datetime(
        dict(year=_yr, month=_mo.fillna(1).astype(int), day=1), errors="coerce"
    )
    df = df.dropna(subset=["date"])
    
    tidy = df.melt(id_vars="date", var_name="commodity", value_name="price")
    tidy["price"] = pd.to_numeric(tidy["price"].replace("…", None), errors="coerce")
    tidy = tidy.dropna(subset=["price"])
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
    
    prices["Value"] = pd.to_numeric(prices["Value"].str.replace(",", ""), errors="coerce")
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
    if wb is not None:
        wb = wb.rename(columns={"date": "date", "commodity": "series", "price": "value"})
        wb["frequency"] = "monthly"
        frames.append(wb[["date", "series", "value", "source", "frequency"]])
    
    if nass is not None:
        nass = nass.rename(columns={"date": "date", "commodity": "series", "price": "value"})
        frames.append(nass[["date", "series", "value", "source", "frequency"]])
    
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