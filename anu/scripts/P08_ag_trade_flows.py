"""
P08_ag_trade_flows.py
Input:   data/raw/comtrade/comtrade_ag_trade.csv (UN Comtrade, 3.56M rows, 2000-2024)
Outputs: data/processed/panel_trade.csv                -- full tidy panel
         data/processed/panel_trade__country_year.csv  -- country-year totals + balance
         data/processed/panel_trade__bilateral.csv     -- top-15 bilateral matrix
         data/processed/panel_trade__commodity.csv     -- HS-chapter aggregates

DPR Refs: DPR-08

Cleans and aggregates UN Comtrade agricultural trade flows into analysis-ready
panels.  Chunked reading for memory efficiency (155 MB input).  One pass
produces the tidy panel; a second pass (over accumulators) produces aggregate
views: country-year totals, trade balances, bilateral matrices, and HS-chapter
summaries.
"""

import os
import pandas as pd
import numpy as np
from pathlib import Path

# -- Paths ------------------------------------------------------------------
BASE = Path(__file__).resolve().parent.parent
RAW  = BASE / "data" / "raw"   / "comtrade" / "comtrade_ag_trade.csv"
OUT  = BASE / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

CHUNKSIZE = 200_000

# -- Column specs -----------------------------------------------------------
DTYPES = {
    "reporter_code":   "object",
    "reporter_name":   "object",
    "partner_code":    "object",
    "commodity_code":  "object",
    "flow_code":       "object",
    "flow_name":       "object",
    "year":            "int64",
    "trade_value_usd": "float64",
    "net_weight_kg":   "float64",
}
COLS = list(DTYPES.keys())

# -- HS Chapter mapping (2-digit) ------------------------------------------
HS_CHAPTER_NAMES = {
    "01": "Live Animals",           "02": "Meat & Edible Meat Offal",
    "03": "Fish & Crustaceans",     "04": "Dairy, Eggs, Honey",
    "05": "Other Animal Products",  "06": "Live Trees & Plants",
    "07": "Edible Vegetables",      "08": "Edible Fruit & Nuts",
    "09": "Coffee, Tea, Spices",    "10": "Cereals",
    "11": "Milling Products",       "12": "Oil Seeds & Oleaginous Fruits",
    "13": "Lac, Gums, Resins",      "14": "Vegetable Plaiting Materials",
    "15": "Animal/Veg Fats & Oils", "16": "Meat/Fish Preparations",
    "17": "Sugars & Confectionery", "18": "Cocoa & Preparations",
    "19": "Cereal/Milk Preparations","20": "Vegetable/Fruit Preparations",
    "21": "Misc. Edible Preparations","22": "Beverages & Spirits",
    "23": "Food Waste & Animal Feed","24": "Tobacco & Substitutes",
    "41": "Raw Hides & Skins",      "50": "Silk",
    "51": "Wool & Animal Hair",     "52": "Cotton",
    "53": "Other Vegetable Fibres",
}


def hs_chapter(code):
    """Return the 2-digit HS chapter from a commodity code."""
    s = str(code).strip()
    if len(s) == 1:
        s = "0" + s
    return s[:2]


# -- One pass: tidy panel + accumulators for aggregate views ----------------
print("=" * 60)
print("P08_ag_trade_flows: UN Comtrade Agricultural Trade")
print("=" * 60)

# Remove stale outputs
for stale in ["panel_trade.csv"]:
    p = OUT / stale
    if p.exists():
        p.unlink()
        print(f"  Removed stale {stale}")

# Accumulators for groupby (list of DataFrames)
acc_country   = []
acc_bilateral = []
acc_commodity = []
chunks_done = 0
total_rows  = 0

reader = pd.read_csv(RAW, dtype=DTYPES, usecols=COLS, chunksize=CHUNKSIZE)

for chunk in reader:
    chunks_done += 1
    total_rows  += len(chunk)

    # -- Clean --
    chunk["partner_code"]   = chunk["partner_code"].astype(str).str.strip().str.zfill(3)
    chunk["commodity_code"] = chunk["commodity_code"].astype(str).str.strip()
    # Ensure 2-digit HS chapter as object (string), never int
    chunk["hs_chapter"] = chunk["commodity_code"].apply(hs_chapter).astype("object")

    # -- Accumulate pre-aggregated results --
    acc_country.append(
        chunk.groupby(["reporter_name", "year", "flow_code"], observed=True)
             .agg(value_usd=("trade_value_usd", "sum"))
             .reset_index()
    )
    acc_bilateral.append(
        chunk.groupby(["reporter_name", "partner_code", "year", "flow_code"], observed=True)
             .agg(value_usd=("trade_value_usd", "sum"))
             .reset_index()
    )
    acc_commodity.append(
        chunk.groupby(["reporter_name", "hs_chapter", "year", "flow_code"], observed=True)
             .agg(value_usd=("trade_value_usd", "sum"))
             .reset_index()
    )

    if chunks_done % 5 == 0:
        print(f"  ...processed {chunks_done} chunks, {total_rows:,.0f} rows")

print(f"\nDone reading. {chunks_done} chunks, {total_rows:,} rows total.")

# -- Combine accumulators (single groupby per level) ------------------------
country_flow   = (pd.concat(acc_country,   ignore_index=True)
                    .groupby(["reporter_name", "year", "flow_code"], observed=True)
                    .value_usd.sum().reset_index())
bilateral_flow = (pd.concat(acc_bilateral, ignore_index=True)
                    .groupby(["reporter_name", "partner_code", "year", "flow_code"], observed=True)
                    .value_usd.sum().reset_index())
commodity_flow = (pd.concat(acc_commodity, ignore_index=True)
                    .groupby(["reporter_name", "hs_chapter", "year", "flow_code"], observed=True)
                    .value_usd.sum().reset_index())

del acc_country, acc_bilateral, acc_commodity

# -- Verify commodity aggregation worked --
n_chapters = commodity_flow["hs_chapter"].nunique()
print(f"Commodity HS chapters found: {n_chapters}")
if n_chapters <= 1:
    print("  WARNING: hs_chapter aggregation failed -- debug mode")
    print(f"  dtype: {commodity_flow['hs_chapter'].dtype}")
    print(f"  unique: {commodity_flow['hs_chapter'].unique()[:5]}")

# -- Map labels --
commodity_flow["hs_chapter_name"] = commodity_flow["hs_chapter"].map(HS_CHAPTER_NAMES)

# -- Trade balance (country-year) ------------------------------------------
balance = country_flow.pivot_table(
    index=["reporter_name", "year"],
    columns="flow_code",
    values="value_usd",
    aggfunc="sum",
).fillna(0).reset_index()
balance = balance.rename(columns={"X": "exports_usd", "M": "imports_usd"})
for col in ["exports_usd", "imports_usd"]:
    if col not in balance.columns:
        balance[col] = 0.0
balance["trade_balance_usd"] = balance["exports_usd"] - balance["imports_usd"]

country_flow_out = country_flow.copy()
country_flow_out["flow_label"] = country_flow_out["flow_code"].map({"X": "Export", "M": "Import"})

# -- Top traders bilateral matrix ------------------------------------------
total_by_reporter = country_flow.groupby("reporter_name").value_usd.sum().sort_values(ascending=False)
top_reporters = total_by_reporter.head(15).index.tolist()

partner_totals = (
    bilateral_flow[bilateral_flow["partner_code"] != "000"]
    .groupby("partner_code")
    .value_usd.sum()
    .sort_values(ascending=False)
)
top_partners = partner_totals.head(15).index.tolist()

bilateral_top = bilateral_flow[
    (bilateral_flow["reporter_name"].isin(top_reporters))
    & (bilateral_flow["partner_code"].isin(top_partners))
].copy()
bilateral_matrix = (
    bilateral_top.groupby(["reporter_name", "partner_code", "flow_code"], observed=True)
    .value_usd.sum()
    .reset_index()
)

print(f"\nTop 15 reporters ({len(top_reporters)} found): {top_reporters}")
print(f"Top 15 partners:  {top_partners}")
print(f"Bilateral matrix: {len(bilateral_matrix):,} rows")

commodity_out = commodity_flow.copy()
commodity_out["flow_label"] = commodity_out["flow_code"].map({"X": "Export", "M": "Import"})

# -- Write outputs ----------------------------------------------------------
def write_csv(df, name, label):
    path = OUT / name
    df.to_csv(path, index=False)
    size_mb = path.stat().st_size / (1024 * 1024)
    print(f"  {label}: {len(df):,} rows, {size_mb:.1f} MB  ->  {name}")

# 1. Full tidy panel: second pass, written chunked
print("\nWriting tidy panel...")
panel_path = OUT / "panel_trade.csv"
panel_header = True
panel_rows = 0
tidy_reader = pd.read_csv(RAW, dtype=DTYPES, usecols=COLS, chunksize=CHUNKSIZE)
for chunk in tidy_reader:
    chunk["partner_code"]   = chunk["partner_code"].astype(str).str.strip().str.zfill(3)
    chunk["commodity_code"] = chunk["commodity_code"].astype(str).str.strip()
    chunk["flow"]           = chunk["flow_code"].map({"X": "export", "M": "import"})
    tidy = chunk[["reporter_name", "partner_code", "year", "commodity_code",
                  "flow", "trade_value_usd", "net_weight_kg"]].rename(
        columns={"reporter_name":   "reporter",
                 "partner_code":    "partner",
                 "trade_value_usd": "value_usd",
                 "net_weight_kg":   "quantity_kg"}
    )
    tidy.to_csv(panel_path, mode="a", header=panel_header, index=False)
    panel_header = False
    panel_rows += len(tidy)
    if panel_rows % 1_000_000 == 0:
        print(f"  ...{panel_rows:,} rows written")

panel_mb = panel_path.stat().st_size / (1024 * 1024)
print(f"  panel_trade (tidy): {panel_rows:,} rows, {panel_mb:.1f} MB  ->  panel_trade.csv")

# Aggregate views
write_csv(country_flow_out,
          "panel_trade__country_year.csv",
          "Country-year totals")
write_csv(balance,
          "panel_trade__balance.csv",
          "Trade balance")
write_csv(bilateral_matrix,
          "panel_trade__bilateral.csv",
          "Bilateral matrix (top traders)")
write_csv(commodity_out,
          "panel_trade__commodity.csv",
          "HS-chapter aggregates")
write_csv(bilateral_flow,
          "panel_trade__bilateral_full.csv",
          "Bilateral (all pairs)")

# -- Summary ----------------------------------------------------------------
n_reporters = country_flow["reporter_name"].nunique()
years       = sorted(country_flow["year"].unique())
print(f"\n{'=' * 60}")
print("P08_ag_trade_flows -- COMPLETE")
print(f"  Source rows:      {total_rows:,}")
print(f"  Reporters:        {n_reporters:,}")
print(f"  Years:            {years[0]}-{years[-1]} ({len(years)} years)")
print(f"  Country-year:     {len(country_flow_out):,} rows")
print(f"  Balance:          {len(balance):,} rows")
print(f"  Bilateral matrix: {len(bilateral_matrix):,} rows")
print(f"  Commodity:        {len(commodity_out):,} rows, {n_chapters} HS chapters")
print(f"  Tidy panel:       {panel_rows:,} rows")
print(f"{'=' * 60}")