# DPR_04: FAO Trade — Crops and Livestock Products

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: Food and Agriculture Organization of the United Nations (FAO)
**Data Product**: FAOSTAT Trade Dataset (TCL)
**DPR Version**: 1.0
**Loader Script**: L04_fao_trade.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: FAO Statistics Division
**Data Product**: Trade — Crops and Livestock Products (TCL)
**Parent DPR**: DPR_03_FAO_FAOSTAT.md (same source, different dataset)
**Purpose**: Bilateral agricultural trade flows (export/import quantities and values) for 200+ countries

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Reporters**: 245+ countries and territories
- **Partners**: All countries, plus regional aggregates (EU-27, Africa, Asia)
- **HS Coverage**: HS chapters 01-24 (agricultural products) plus selected agricultural products in chapters 41, 43, 50-53

### 2.2 Temporal Coverage
- **Historical Start**: 1961
- **Current End**: 2024
- **Frequency**: Annual

---

## 3. Methodology

### 3.1 Data Sources
- **Primary Source**: UN Comtrade (via FAO processing)
- **Supplemental**: Eurostat, national statistics offices
- **Validation**: FAO cross-checks exporter and reporter reports

### 3.2 Key Variables

| Variable | Description | Units |
|----------|-------------|-------|
| Export Quantity | Quantity exported | tonnes |
| Import Quantity | Quantity imported | tonnes |
| Export Value | FOB value of exports | $1000 USD |
| Import Value | CIF value of imports | $1000 USD |

---

## 4. Data Quality and Limitations

**Reliability**: Variable — depends on country trade statistics capacity
**Known Limitations**:
- **Mirror Statistics**: Exporter reports and importer reports often differ (transshipment, re-exports, timing)
- **Delayed Reporting**: Some countries report 1-2 years late
- **HS Classification Changes**: HS revisions in 1996, 2002, 2007, 2012, 2017

---

## 5. Access Method

**Bulk Download**:
```
https://fenixservices.fao.org/faostat/static/bulkdownloads/Trade_CropsLivestock_E_All_Data_NOFLAG.csv
```

Same access method as DPR_03 — no authentication required.

---

## 6. Download and Processing

### 6.1 Raw Cache Location
```
data/raw/fao/
├── Trade_CropsLivestock_E_All_Data_(Normalized).zip
└── Trade_CropsLivestock_E_All_Data_NOFLAG.csv
```

### 6.2 Processing Steps
1. Extract bilateral trade flows from FAO trade dataset
2. Filter to agricultural HS codes (chapters 01-24)
3. Aggregate to commodity level (e.g., "10 — Cereals" → "wheat, maize, rice")
4. Build reporter × partner × commodity matrix
5. Output to `panel_trade.csv`, `fao_ag_trade.csv`

### 6.3 Processed Outputs
- `fao_ag_trade.csv` — Bilateral agricultural trade (reporter, partner, year, value, quantity)
- `panel_trade.csv` — Consolidated trade panel for analysis

---

## 7. Series Registered

**Series ID Range**: D409-D410

**Key Series**:
- **D409**: Global Agricultural Trade — Exports
- **D410**: Global Agricultural Trade — Imports

**Current Count**: 2 series in registry

---

## 8. Update Schedule

Same as DPR_03 — Annual updates in October-November.

---

*End of DPR_04*
