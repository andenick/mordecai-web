# DPR_13: USDA FAS — Global Agricultural Trade System (GATS)

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: U.S. Department of Agriculture, Foreign Agricultural Service (FAS)
**Data Product**: Global Agricultural Trade System (GATS)
**DPR Version**: 1.0
**Loader Script**: L13_fas_gats.py
**Access Date**: NOT DOWNLOADED (pending FAS API key acquisition)

---

## 1. Source Overview

**Organization**: USDA Foreign Agricultural Service
**Data Product**: Global Agricultural Trade System (GATS)
**Public URL**: https://www.fas.usda.gov/data-and-analysis/global-agricultural-trade-system-gats
**Documentation**: https://www.fas.usda.gov/data-and-analysis/global-agricultural-trade-system-gats/documentation

**Purpose**: US bilateral agricultural trade data (exports and imports) at HS-10 commodity detail, 1989-present. GATS is the official USDA source for US agricultural trade statistics.

**Access Method**: API (requires API key) or web interface

**Status**: **NO DATA DOWNLOADED** — Loader L13 is present but not executed; FAS GATS API access is key-gated and no key was available. The loader falls back to the key-free ERS FATUS bulk downloads, which land in `data/raw/fas/`.

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Reporter**: United States only
- **Partners**: All countries with US agricultural trade
- **Detail**: HS-10 commodity codes (highly detailed)

### 2.2 Temporal Coverage
- **Historical Start**: 1989
- **Current End**: 2024 (most recent published)
- **Frequency**: Monthly and Annual
- **Update Schedule**: Monthly (2-month lag)

---

## 3. Methodology

### 3.1 Data Source
- **Primary Source**: US Census Bureau foreign trade data
- **USDA Processing**: FAS aggregates and classifies data by agricultural commodity
- **HS Coverage**: HS chapters 01-24 (agricultural products) plus additional agricultural HS codes

### 3.2 Key Variables

| Variable | Description | Units |
|----------|-------------|-------|
| Export Value | Value of US exports to partner | USD |
| Import Value | Value of US imports from partner | USD |
| Export Quantity | Quantity exported | kg or commodity-specific units |
| Import Quantity | Quantity imported | kg or commodity-specific units |
| HS Code | Commodity classification (HS-10) | HS-10 |
| Partner Country | Trading partner country | ISO-3 |
| Year/Month | Trade period | year, month |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: Very High — official US trade statistics
- **Accuracy**: Based on US Customs declarations

### 4.2 Known Limitations
1. **US-Only**: GATS covers US trade only; not suitable for multi-country trade analysis
2. **Monthly vs Annual**: Monthly data available but seasonally adjusted; annual data is more commonly used
3. **HS Classification**: HS revisions affect time-series consistency (similar to UN Comtrade)

---

## 5. Access Method

### 5.1 API Endpoint
**REST API**:
```
https://apps.fas.usda.gov/psdonline/api/notices/v1/
```

**Authentication**: API key required

### 5.2 API Key Availability
**Status**: FAS GATS requires an API key (not bundled with this package):
```
(register with USDA FAS; meanwhile L13 uses the key-free ERS FATUS bulk files)
Key: USDA_FAS_API_KEY
```

**Note**: API key exists but has not been used yet. Loader L13 needs to be written and executed.

### 5.3 API Parameters

| Parameter | Required | Example | Description |
|-----------|----------|---------|-------------|
| country_code | Yes | `USA` | Reporter code (always USA) |
| partner_code | Yes | `CHN` | Partner country |
| year | Yes | `2024` | Trade year |
| month | No | `01` | Trade month |
| hs_code | No | `1006` | HS code (optional for all commodities) |

---

## 6. Download and Processing

### 6.1 Expected Raw Cache Location (NOT YET POPULATED)
```
data/raw/fas/
├── gats_exports_{year}.json
├── gats_imports_{year}.json
└── gats_bilateral_{year}.json
```

### 6.2 Processing Steps (NOT YET EXECUTED)
1. Query FAS GATS API for US exports and imports by partner country and year
2. Filter to HS codes 01-24 and other agricultural HS codes
3. Aggregate to commodity level (HS-10 → HS-6 → commodity)
4. Build US × partner × commodity × year matrix
5. Output to trade panel files

### 6.3 Expected Processed Outputs (NOT YET CREATED)
- US bilateral agricultural trade (1989-2024)
- US agricultural exports by partner
- US agricultural imports by partner
- Merged with UN Comtrade data for validation

---

## 7. Series Registered

**Series ID Range**: D950-D999

**Key Series** (REGISTERED BUT NOT POPULATED):
- **D950**: USDA FAS GATS — US Agricultural Exports (All Partners)
- **D951**: USDA FAS GATS — US Agricultural Imports (All Partners)
- **D952-D999**: Reserved for additional FAS series (by commodity, by partner, top commodities, etc.)

**Current Count**: 2 series in registry (all marked `publish: false` due to no data downloaded)

**Status**: All FAS series marked with `triage.verdict: "pending"` and `publish: false`.

**Reason**: "No data downloaded; loader L13 not yet executed (gated by FAS API key availability and loader script development)"

---

## 8. Update Frequency and Schedule

**Update Frequency**: Monthly
**Typical Release**: 2-month lag (e.g., March data published in May)
**Annual Data**: Published in February following year-end

**Recommended Refresh Schedule** (once loader is implemented):
- **Automated Check**: Monthly (after 15th of month)
- **Full Refresh**: When new monthly/annual data is published

---

## 9. Contact and Support

**Organization**: USDA Foreign Agricultural Service
**Website**: https://www.fas.usda.gov/data-and-analysis/global-agricultural-trade-system-gats
**Email: GATS@fas.usda.gov

---

## 10. Related Documentation

- **Loader Script**: `scripts/L13_fas_gats.py` (NOT YET WRITTEN)
- **Processor Script**: `scripts/P08_ag_trade_flows.py` (uses UN Comtrade; could incorporate FAS data)
- **Analysis Modules**: M26-M29 (trade analysis)
- **Schema Reference**: `PLAN.md` §3 (Series ID Scheme)

---

## 11. Next Steps

1. **Write Loader L13**: Implement `scripts/L13_fas_gats.py` using the available FAS API key
2. **Download Data**: Execute loader L13 to fetch 1989-2024 US agricultural trade data
3. **Validate**: Cross-check FAS data with UN Comtrade US trade series (D900-D901)
4. **Update Registry**: Change `publish: false` to `publish: true` once data is loaded
5. **Integrate**: Merge with UN Comtrade panel (`panel_trade.csv`) for comprehensive trade coverage

---

*End of DPR_13*
