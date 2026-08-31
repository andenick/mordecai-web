"""
P06_farm_income_panel.py — Build clean farm income panel from ERS Farm Income data.

Inputs:
  data/raw/ers/
    FarmIncome_WealthStatisticsData_February2026.csv  (104 MB, 460,535 rows)

Output:
  data/processed/panel_farm_income.csv
  Columns: year, state, variable, value, category, unit

Categories:
  income              — net farm income, gross cash income, gross farm income,
                         net cash income, gross value-added, net value-added
  cash_receipts       — cash receipts by commodity (crops, livestock, products)
  government_payments — all government program payments
  expenses            — production expenses, intermediate product expenses,
                         labor, interest, taxes, capital consumption
  assets              — farm assets, real estate, financial assets, inventories
  debt                — farm debt by type and lender
  equity              — farm equity
  ratios              — profitability, solvency, liquidity ratios
  off_farm            — off-farm income (NOT AVAILABLE in ERS FIWS; placeholder)

Notes:
  - Balance sheet variables (assets, debt, equity, ratios) are US-only.
  - Income statement variables (net farm income, expenses, payments, cash
    receipts) are available for all 50 states + US.
  - Off-farm income is NOT in the ERS Farm Income & Wealth Statistics dataset.
    It is reported separately by the Agricultural Resource Management Survey
    (ARMS) and the Census of Agriculture.
  - Units: $1,000 (nominal) for most monetary variables; Ratio or Percent for
    ratios. Processed values are kept in original units; no deflation applied.
  - Data vintage: February 5, 2026 release.
"""

import csv
from pathlib import Path

# --- Configuration ---
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "ers"
RAW_FILE = RAW_DIR / "FarmIncome_WealthStatisticsData_February2026.csv"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"
OUT_FILE = OUT_DIR / "panel_farm_income.csv"

# --- Variable selection: variable_name → category ---
# Only include variables needed for the 7 target panels.
VARIABLE_MAP: dict[str, str] = {
    # === INCOME ===
    "Net farm income": "income",
    "Gross cash income": "income",
    "Gross farm income": "income",
    "Net cash income": "income",
    "Gross value-added": "income",
    "Net value-added": "income",
    "Net returns to operators, excl. operator dwellings": "income",
    "Farm related income, all": "income",
    "Other farm income, total": "income",
    "Gross farm receipts, excl. operator dwellings": "income",

    # === CASH RECEIPTS (major categories only) ===
    "Cash receipts value, all commodities , all": "cash_receipts",
    "Cash receipts value, crops , all": "cash_receipts",
    "Cash receipts value, livestock and products , all": "cash_receipts",
    "Cash receipts value, feed crops , all": "cash_receipts",
    "Cash receipts value, meat animals, all": "cash_receipts",
    "Cash receipts value, cattle and calves , all": "cash_receipts",
    "Cash receipts value, hogs , all": "cash_receipts",
    "Cash receipts value, dairy products, all": "cash_receipts",
    "Cash receipts value, poultry/eggs , all": "cash_receipts",
    "Cash receipts value, fruits/nuts , all": "cash_receipts",
    "Cash receipts value, vegetables , all": "cash_receipts",
    "Cash receipts value, greenhouse/nursery , floriculture": "cash_receipts",
    "Cash receipts value, forest products , all": "cash_receipts",
    "Cash receipts value, all other crops, other": "cash_receipts",
    # Value of production (sector output)
    "Value of production, agricultural sector, all": "cash_receipts",
    "Value of production, crops, all": "cash_receipts",
    "Value of production, livestock and products, all": "cash_receipts",
    "Value of production, services and forestry, all": "cash_receipts",

    # === GOVERNMENT PAYMENTS ===
    "Value of government payments, total": "government_payments",
    "Net government transactions": "government_payments",
    "Value of commodity programs, total": "government_payments",
    "Value of direct program payments, all": "government_payments",
    "Value of counter-cyclical program payments, all": "government_payments",
    "Value of production flexibility contract payments, all": "government_payments",
    "Value of agricultural risk coverage payments, all": "government_payments",
    "Value of price loss coverage payments, all": "government_payments",
    "Value of market facilitation program payments": "government_payments",
    "Value of ad hoc and emergency program payments, all": "government_payments",
    "Value of conservation program payments, all": "government_payments",
    "Value of USDA pandemic assistance to producers, all": "government_payments",
    "Value of loan deficiency payments, all": "government_payments",
    "Value of marketing loan gains , all": "government_payments",
    "Value of certificate exchange gains, all": "government_payments",
    "Value of milk income loss program payments, all": "government_payments",
    "Value of dairy margin protection program payments": "government_payments",
    "Value of cotton program payments, all": "government_payments",
    "Value of feed grains program payments, all": "government_payments",
    "Value of wheat program payments, all": "government_payments",
    "Value of rice program payments, all": "government_payments",
    "Value of energy program payments, all": "government_payments",
    "Value of wool program payments, all": "government_payments",
    "Value of tobacco transition program payments, all": "government_payments",
    "Value of peanut quota buyout program payments, all": "government_payments",
    "Value of average crop revenue election (acre) payments, all": "government_payments",
    "Value of other miscellaneous program payments, all": "government_payments",
    "Value of non-USDA pandemic assistance": "government_payments",
    "Value of all other ad hoc and emergency program payments": "government_payments",
    "Value of cotton program payments, transition assistance": "government_payments",
    "Value of cotton program payments, cotton ginning cost share program": "government_payments",

    # === EXPENSES ===
    "Production expenses, all, excl. operator dwellings": "expenses",
    "Production expenses, all, incl. operator dwellings": "expenses",
    "Production expenses, cash production expenses, excl. operator dwellings": "expenses",
    "Production expenses, operating expenses, excl. operator dwellings": "expenses",
    "Production expenses, operating expenses, incl. operator dwellings": "expenses",
    "Intermediate product expenses, all, excl. operator dwellings": "expenses",
    "Intermediate product expenses, all, incl. operator dwellings": "expenses",
    "Intermediate product expenses, farm origin": "expenses",
    "Intermediate product expenses, feed": "expenses",
    "Intermediate product expenses, livestock purchases": "expenses",
    "Intermediate product expenses, seed": "expenses",
    "Intermediate product expenses, manufactured inputs": "expenses",
    "Intermediate product expenses, fertilizer, lime, & soil conditioner": "expenses",
    "Intermediate product expenses, pesticide": "expenses",
    "Intermediate product expenses, petroleum fuel & oil": "expenses",
    "Intermediate product expenses, electricity": "expenses",
    "Intermediate product expenses, repair & maintenance, excl. operator dwellings": "expenses",
    "Intermediate product expenses, machine hire & custom work": "expenses",
    "Intermediate product expenses, marketing, storage, & transportation": "expenses",
    "Labor expenses, all, cash expenses": "expenses",
    "Labor expenses, hired labor": "expenses",
    "Labor expenses, contract labor": "expenses",
    "Interest expenses, all, excl. operator dwellings": "expenses",
    "Interest expenses, real estate, excl. operator dwellings": "expenses",
    "Interest expenses, nonreal estate, all": "expenses",
    "Property taxes, all, excl. operator dwellings": "expenses",
    "Property taxes, real estate taxes, excl. operator dwellings": "expenses",
    "Capital consumption, all, excl. operator dwellings": "expenses",
    "Capital consumption, all, incl. operator dwellings": "expenses",
    "Capital expenditures, all, excl. operator dwellings": "expenses",
    "Net rent, nonoperator landlords, excl. capital consumption": "expenses",
    "Net rent, operator landlords": "expenses",
    "Factor payments to nonoperators, excl. operator dwellings": "expenses",

    # === ASSETS (US-only) ===
    "Dec. 31 value of farm assets, excl. operator dwellings": "assets",
    "Dec. 31 value of farm assets, all, current, excl. operator dwelling": "assets",
    "Dec. 31 value of farm assets, all, non-current, excl. operator dwelling": "assets",
    "Dec. 31 value of real estate assets, excl. operator dwellings": "assets",
    "Dec. 31 value of financial assets, all, excl. operator dwellings": "assets",
    "Dec. 31 value of financial assets, financial assets and accounts payable": "assets",
    "Dec. 31 value of machinery and motor vehicles,excl. operator dwellings": "assets",
    "value of farm assets, inventories, excl. operator dwellings": "assets",
    "Dec. 31 value of livestock and poultry inventory": "assets",
    "Dec. 31 value of crops inventory": "assets",
    "Dec. 31 value of purchased inputs inventory": "assets",

    # === DEBT (US-only) ===
    "Dec. 31 value of farm debt, all, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, all, current, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, all, non-current, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, all, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, non-real estate, all, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, Farm Credit System, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, Farm Service Agency, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, commercial banks, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, life insurance companies, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, Farmer Mac, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, real estate, individuals and others, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, non-real estate, Farm Credit System, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, non-real estate, Farm Service Agency, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, non-real estate, commerical banks, excl. operator dwelling": "debt",
    "Dec. 31 value of farm debt, non-real estate, individuals and others, excl. operator dwelling": "debt",

    # === EQUITY (US-only) ===
    "Dec. 31 value of farm equity, all, excl. operator dwelling": "equity",

    # === RATIOS (US-only) ===
    "Asset turnover ratio": "ratios",
    "Capital consumption ratio": "ratios",
    "Current ratio": "ratios",
    "Debt service ratio": "ratios",
    "Debt to asset ratio, excl. operator dwellings": "ratios",
    "Debt to equity ratio, excl. operator dwellings": "ratios",
    "Equity to asset ratio, excl. operator dwellings": "ratios",
    "Interest expense ratio": "ratios",
    "Net farm income ratio": "ratios",
    "Operating expense ratio": "ratios",
    "Operating profit margin ratio": "ratios",
    "Rate of return on farm assets, total": "ratios",
    "Rate of return on farm assets, current income": "ratios",
    "Rate of return on farm assets, capital gains": "ratios",
    "Rate of return on farm equity, total": "ratios",
    "Rate of return on farm equity, current income": "ratios",
    "Rate of return on farm equity, capital gains": "ratios",
    "Times interest earned": "ratios",
    "Working capital": "ratios",
    "Working capital to gross revenue": "ratios",
    "Earnings before interest, taxes, and capital consumption": "ratios",
}

# Unit normalizer: strip non-breaking spaces, standardize
UNIT_MAP = {
    "$\x001,000\xa0\xa0\xa0\xa0\xa0": "thousand_usd",
    "$1,000 per farm": "thousand_usd_per_farm",
    "1,000 acres \xa0\xa0\xa0\xa0\xa0": "thousand_acres",
    "Percent\xa0\xa0\xa0\xa0": "percent",
    "Ratio\xa0\xa0\xa0": "ratio",
}


def clean_unit(raw: str) -> str:
    """Normalize unit strings by stripping non-breaking spaces and mapping."""
    cleaned = raw.replace("\xa0", "").strip()
    for key, val in UNIT_MAP.items():
        if key.replace("\xa0", "").strip() == cleaned:
            return val
    return cleaned.lower()


def build_panel() -> None:
    """Read the raw ERS CSV line-by-line and build the panel output."""
    raw_file = RAW_FILE
    out_file = OUT_FILE
    out_dir = OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    total_rows = 0
    matched_rows = 0
    states_seen: set[str] = set()
    years_seen: set[int] = set()
    categories_seen: dict[str, int] = {}

    # Collect matched rows in memory — 460K rows is small enough.
    records: list[dict[str, str]] = []

    print(f"Reading: {raw_file}")
    print(f"Target variables defined: {len(VARIABLE_MAP)}")

    with open(raw_file, "r", encoding="latin-1") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            var_name = row["VariableDescriptionTotal"].strip()
            category = VARIABLE_MAP.get(var_name)
            if category is not None:
                year_str = row["Year"].strip()
                state = row["State"].strip()
                amount_str = row["Amount"].strip()
                unit_raw = row["unit_desc"]

                try:
                    year = int(year_str)
                    value = float(amount_str)
                except (ValueError, TypeError):
                    continue

                unit = clean_unit(unit_raw)

                records.append({
                    "year": str(year),
                    "state": state,
                    "variable": var_name,
                    "value": str(value),
                    "category": category,
                    "unit": unit,
                })

                matched_rows += 1
                states_seen.add(state)
                years_seen.add(year)
                categories_seen[category] = categories_seen.get(category, 0) + 1

                if total_rows % 100000 == 0:
                    print(f"  ... processed {total_rows:,} rows, matched {matched_rows:,}")

    print(f"\nTotal rows read: {total_rows:,}")
    print(f"Matched rows:    {matched_rows:,}")

    # Cross-tab: variables per category
    varcount_by_cat: dict[str, set[str]] = {}
    for r in records:
        varcount_by_cat.setdefault(r["category"], set()).add(r["variable"])

    selected_variables_count = sum(len(vs) for vs in varcount_by_cat.values())

    # Write output
    fieldnames = ["year", "state", "variable", "value", "category", "unit"]
    with open(out_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    print(f"\n=== OUTPUT ===")
    print(f"File:      {out_file}")
    print(f"Rows:      {len(records):,}")
    print(f"Variables: {selected_variables_count}")
    print(f"States:    {len(states_seen)} — {sorted(states_seen)}")
    print(f"Years:     {min(years_seen)}–{max(years_seen)} ({len(years_seen)} distinct)")
    print(f"\nCategory breakdown:")
    for cat, count in sorted(categories_seen.items()):
        print(f"  {cat:25s}: {count:>10,} rows")

    print(f"\nVariables per category:")
    for cat, varset in sorted(varcount_by_cat.items()):
        print(f"  {cat:25s}: {len(varset):>3} variables")

    # Note about off-farm income
    print(f"\n=== NOTES ===")
    print("Off-farm income: NOT AVAILABLE in ERS FIWS dataset.")
    print("  Source needed: USDA ARMS (Agricultural Resource Management Survey)")
    print("  or BEA personal income by farm/nonfarm residence.")
    print("  Marked as placeholder category; no off_farm rows were produced.")


if __name__ == "__main__":
    build_panel()