"""
L09_wb_commodity.py
Source: World Bank Commodity Price Data ("Pink Sheet")
DPR: DPRs/DPR_09_WB_Commodities.md
Cache: data/raw/commodity/
"""

import pandas as pd
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE / "data" / "raw" / "commodity"

# Agricultural commodities to extract from the Pink Sheet
AG_COMMODITIES = [
    # Grains
    "Maize", "Wheat, US HRW", "Rice, Thai 5%", "Barley", "Sorghum",
    # Oils & meals
    "Soybeans", "Soybean oil", "Soybean meal", "Palm oil",
    "Coconut oil", "Groundnut oil",
    # Softs (Banana added 2026-08: registry series D808 ships
    # "Banana, Europe" from the Pink Sheet)
    "Sugar, world", "Sugar, US", "Sugar, EU",
    "Banana",
    "Coffee, Arabica", "Coffee, Robusta", "Cocoa", "Tea, avg 3 auctions",
    # Fibers
    "Cotton, A Index",
    # Livestock & meat
    "Beef", "Chicken", "Lamb", "Shrimp",
    # Fertilizers
    "DAP", "Urea", "Phosphate rock", "Potassium chloride", "TSP",
    # Indices
    "Food index", "Grains index", "Fats and oils index",
    "Other food index", "Beverages index", "Agricultural raw materials index",
    "Fertilizer index",
]


def parse_pink_sheet(xlsx_path):
    """Parse World Bank Pink Sheet monthly Excel file."""
    # Read raw to understand structure
    df_raw = pd.read_excel(xlsx_path, sheet_name="Monthly Prices", header=None)
    
    # Row 4 = commodity names, Row 5 = units, Row 6+ = data
    commodities = df_raw.iloc[4].tolist()
    units = df_raw.iloc[5].tolist()
    data = df_raw.iloc[6:].copy()

    # Normalize header names: the workbook wraps some labels in
    # single quotes (e.g. "'Rice, Thai 5%'"); strip whitespace and
    # quotes so column selection cannot mismatch.
    commodities = [
        str(c).strip().strip("'").strip() if pd.notna(c) else f"col_{i}"
        for i, c in enumerate(commodities)
    ]
    
    # First column is the date (YYYYMmm format)
    data.columns = ["date"] + commodities[1:]
    data = data.reset_index(drop=True)
    
    # Find which columns match our ag commodities
    ag_cols = ["date"]
    ag_meta = {}
    for i, name in enumerate(commodities):
        if i == 0:
            continue
        name_str = str(name).strip().strip("'").strip()
        for ag_name in AG_COMMODITIES:
            if ag_name.lower() in name_str.lower() or name_str.lower() in ag_name.lower():
                col_idx = i
                ag_cols.append(name_str)
                ag_meta[name_str] = {
                    "unit": str(units[i]).strip() if i < len(units) else "unknown",
                    "original_name": name_str,
                }
                break
    
    # Extract only agricultural columns
    df_ag = data[ag_cols].copy()
    df_ag = df_ag[df_ag["date"].notna()]
    
    # Parse dates. The Pink Sheet's first column is "YYYYMmm"
    # (e.g. "1960M01"): year = chars 0-3, month = chars 5-6.
    # FIX (2026-08, found during the web-package build): the old
    # parser read month from s[4:6], which is "M0" for this format --
    # never a digit -- so every month silently collapsed to January.
    def parse_date(d):
        s = str(d).strip()
        if len(s) >= 7 and s[4] == "M" and s[5:7].isdigit():
            return pd.Timestamp(year=int(s[:4]), month=int(s[5:7]), day=1)
        if len(s) >= 6 and s[:4].isdigit() and s[4:6].isdigit():
            # numeric form "196001"
            return pd.Timestamp(year=int(s[:4]), month=int(s[4:6]), day=1)
        return pd.NaT
    
    df_ag["date"] = df_ag["date"].apply(parse_date)
    df_ag = df_ag.dropna(subset=["date"])
    
    # Convert to numeric, handling '…' as NaN
    for col in ag_cols:
        if col == "date":
            continue
        df_ag[col] = pd.to_numeric(df_ag[col].replace("…", None), errors="coerce")
    
    # Melt to tidy format
    df_tidy = df_ag.melt(id_vars="date", var_name="commodity", value_name="price")
    df_tidy["unit"] = df_tidy["commodity"].map(
        lambda c: ag_meta.get(c, {}).get("unit", "unknown")
    )
    df_tidy = df_tidy.dropna(subset=["price"])
    # Defensive dedupe: identical (date, commodity) rows are a known
    # artifact of an earlier double-write of the tidy cache; keep one.
    df_tidy = df_tidy.drop_duplicates(subset=["date", "commodity"], keep="first")
    
    return df_tidy, ag_meta


def main():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    
    # Find the latest monthly file
    monthly_files = sorted(CACHE_DIR.glob("CMO-Historical-Data-Monthly*.xlsx"))
    if not monthly_files:
        print("ERROR: No Pink Sheet monthly file found in cache")
        return
    
    xlsx_path = monthly_files[-1]
    print(f"=== L09: World Bank Pink Sheet ===\nFile: {xlsx_path.name}\n")
    
    df, meta = parse_pink_sheet(xlsx_path)
    
    # Save tidy dataset
    out_path = CACHE_DIR / "wb_commodity_prices_tidy.csv"
    df.to_csv(out_path, index=False)
    
    print(f"Parsed: {len(df)} rows, {df['commodity'].nunique()} commodities")
    print(f"Date range: {df['date'].min().date()} to {df['date'].max().date()}")
    print(f"Commodities found: {sorted(df['commodity'].unique())}")
    print(f"\nSaved: {out_path}")
    
    # Also save metadata
    meta_df = pd.DataFrame([
        {"commodity": k, **v} for k, v in meta.items()
    ])
    meta_df.to_csv(CACHE_DIR / "wb_commodity_metadata.csv", index=False)
    
    return df


if __name__ == "__main__":
    main()