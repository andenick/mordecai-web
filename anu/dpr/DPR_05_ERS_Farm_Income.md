# DPR_05: USDA ERS Farm Income and Wealth Statistics

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: U.S. Department of Agriculture, Economic Research Service (ERS)
**Data Product**: Farm Income and Wealth Statistics
**DPR Version**: 1.0
**Loader Script**: L05_ers_farm_income.py
**Access Date**: 2026-02-05 (February 2026 release)

---

## 1. Source Overview

**Organization**: USDA Economic Research Service
**Data Product**: Farm Income and Wealth Statistics
**Public URL**: https://www.ers.usda.gov/data-products/farm-income-and-wealth-statistics/
**Documentation**: https://www.ers.usda.gov/data-products/farm-income-and-wealth-statistics/documentation/

**Purpose**: Comprehensive US farm income accounts at national and state levels, including cash receipts, expenses, government payments, and net farm income.

**Access Method**: Excel and CSV downloads from ERS website (no API)

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **National**: Aggregate US farm sector
- **State**: All 50 states + DC (state-level data from 1910 for some variables, 1960 for others)

### 2.2 Temporal Coverage
- **Historical Start**: 1910 (national), 1910-1960 depending on variable (state)
- **Current End**: 2024 (most recent published)
- **Frequency**: Annual
- **Update Schedule**: February each year (previous year's preliminary data)

---

## 3. Methodology

### 3.1 Data Construction
- **Source**: NASS survey data, USDA Farm Service Agency records, Census of Agriculture
- **Method**: USDA farm income accounts following System of National Accounts (SNA) principles
- **Validation**: Cross-checked against NASS cash receipts, FSA payment records

### 3.2 Key Variables — National (Table 1)

| Variable | Description | Units |
|----------|-------------|-------|
| Gross Cash Income | Cash receipts + government payments | $1,000 |
| Cash Receipts | Crop and livestock cash receipts | $1,000 |
| Government Payments | All federal farm program payments | $1,000 |
| Total Expenses | Production expenses | $1,000 |
| Net Cash Farm Income | Cash receipts - expenses | $1,000 |
| Net Farm Income | Net cash farm income + inventory adjustments | $1,000 |
| Farm Debt | Total farm sector debt | $1,000 |
| Farm Assets | Total farm sector assets | $1,000 |

### 3.3 Key Variables — State (Table 2)

| Variable | Description | Units |
|----------|-------------|-------|
| Cash Receipts — Crops | Crop cash receipts by state | $1,000 |
| Cash Receipts — Livestock | Livestock cash receipts by state | $1,000 |
| Government Payments | Federal payments by state | $1,000 |
| Production Expenses | Total expenses by state | $1,000 |
| Net Cash Farm Income | Net cash income by state | $1,000 |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: Very High — official USDA accounts
- **Accuracy**: National-level data is highly accurate; state-level estimates have sampling error
- **Revisions**: Preliminary data released in February, revised in August and September

### 4.2 Known Limitations
1. **State-level gaps**: Some variables not available for all states in early years
2. **Definitional Changes**: Government payments definition expanded over time
3. **Revisions**: Preliminary data subject to revision (typically 2-5%)

### 4.3 Special Notes
- **Inventory Adjustments**: Net Farm Income includes changes in crop inventories; Net Cash Farm Income does not
- **Government Payments**: Includes direct payments, countercyclical payments, ARC/PLC, crop insurance subsidies, conservation payments, disaster payments

---

## 5. Access Method

### 5.1 Download URLs
**National Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/48747/FarmIncome_WealthStatisticsData_February2026.xlsx
```

**State Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/48747/StateFarmIncome.xlsx
```

**Historical National Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/48747/Table1.xls
```

### 5.2 No API
No API is available for ERS farm income data. Access is via Excel/CSV downloads only.

### 5.3 No Authentication Required
ERS data downloads are public; no API key needed.

---

## 6. Download and Processing

### 6.1 Download Date
- **Initial Download**: 2026-07-07
- **Cache Date**: Files stamped `20260707`
- **Source Release**: February 2026 (ERS Farm Income and Wealth Statistics)

### 6.2 Raw Cache Location
```
data/raw/ers/
├── FarmIncome_WealthStatisticsData_February2026.csv
├── raw_national_table1.csv
├── raw_national_table1a.csv
└── raw_state_table2.csv
```

### 6.3 Processing Steps
1. Download Excel files from ERS website
2. Parse national (Table 1) and state (Table 2) sheets
3. Extract key variables: cash receipts, government payments, expenses, net income
4. Clean variable names and convert from Excel format to long-format CSV
5. Output to `panel_farm_income.csv`, `ers_farm_income_national.csv`, `ers_farm_income_state.csv`

### 6.4 Processed Outputs
- `ers_farm_income_national.csv` — National farm income 1910-2024
- `ers_farm_income_state.csv` — State-level farm income 1910-2024 (where available)
- `ers_farm_income_variable_index.csv` — Index of variables
- `panel_farm_income.csv` — Consolidated panel for analysis

---

## 7. Series Registered

**Series ID Range**: D600-D649

**Key Series**:
- **D600**: US Farm Income — Cash Receipts (Crops & Livestock)
- **D601**: US Farm Income — Net Cash Farm Income
- **D602**: US Farm Income — Net Farm Income
- **D603**: US Farm Income — Total Expenses
- **D604**: US Farm Income — Government Payments
- **D605-D649**: Reserved for additional farm income variables (debt, assets, off-farm income)

**Current Count**: 5 series in registry

---

## 8. Update Frequency and Schedule

**Update Frequency**: Annual
**Typical Release**: February (preliminary), August and September (revised)
**Next Expected Update**: February 2027 (2026 preliminary data)

**Recommended Refresh Schedule**:
- **Automated Check**: Monthly in January-February
- **Full Refresh**: When new annual data is published

---

## 9. Contact and Support

**Agency Contact**: USDA ERS
**Website**: https://www.ers.usda.gov/data-products/farm-income-and-wealth-statistics/
**Email**: FarmIncome@ers.usda.gov

---

## 10. Related Documentation

- **Loader Script**: `scripts/L05_ers_farm_income.py`
- **Processor Script**: `scripts/P06_farm_income_panel.py`
- **Analysis Modules**: M03 (consolidation), M15 (off-farm income)
- **Schema Reference**: `PLAN.md` §3 (Series ID Scheme)

---

*End of DPR_05*
