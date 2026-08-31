# DPR_10: IMF Primary Commodity Price System

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: International Monetary Fund (IMF)
**Data Product**: Primary Commodity Prices (PCPS)
**DPR Version**: 1.0
**Loader Script**: L10_imf_commodity.py
**Access Date**: FAILED (DNS resolution error)

---

## 1. Source Overview

**Organization**: International Monetary Fund, Statistics Department
**Data Product**: Primary Commodity Price System (PCPS)
**Public URL**: https://www.imf.org/en/Data/commodity-prices
**Documentation**: https://www.imf.org/en/About/Frequently-Asked-Questions/commodity-portal-faq

**Purpose**: Monthly price indices for 50+ commodities, including agricultural commodities, metals, and energy. The PCPS is a widely cited source for global commodity price analysis.

**Status**: **DNS RESOLUTION FAILED** — Unable to access IMF data API during initial load (2026-07-07). World Bank Pink Sheet (DPR_09) is being used as a substitute per Decision D007.

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Prices**: International price indices (aggregated across markets)
- **Indices**: Base year 2016 = 100

### 2.2 Temporal Coverage
- **Historical Start**: 1980 (most indices), 1992 (individual commodities)
- **Current End**: 2024 (if data were accessible)
- **Frequency**: Monthly
- **Update Schedule**: Monthly (typically end of month)

---

## 3. Methodology

### 3.1 Data Construction
- **Source**: IMF compiles prices from exchanges and government sources
- **Method**: Price indices (2016=100) and nominal USD prices for select commodities
- **Aggregation**: Commodity group indices (food, beverages, agricultural raw materials, energy, metals)

### 3.2 Key Commodity Categories

| Category | Code | Description | Units |
|----------|------|-------------|-------|
| Food Index | PFOOD Index | Food and beverage aggregate | index 2016=100 |
| Beverages Index | PBEVE Index | Coffee, cocoa, tea | index 2016=100 |
| Agriculture Index | PAGRI Index | Agricultural raw materials | index 2016=100 |
| Cereals | PCEREAL | Maize, wheat, rice aggregate | index 2016=100 |
| Food Indices | PFOODTBCU | Food, beverages, tobacco, cotton | index 2016=100 |

---

## 4. Access Method

### 4.1 API Endpoint (NOT CURRENTLY ACCESSIBLE)
**REST API**:
```
http://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/PCPS/{CommodityCode}.{Frequency}?format=sdmx-json
```

**Authentication**: Free registration required for API key

### 4.2 Download URLs (NOT CURRENTLY ACCESSIBLE)
**Bulk Download**:
```
https://www.imf.org/en/Data/commodity-prices
```

### 4.3 DNS Resolution Error
**Error Observed (2026-07-07)**:
```
Failed to resolve hostname: dataservices.imf.org
```

**Impact**: Cannot access IMF commodity prices via API. World Bank Pink Sheet (DPR_09) is being used as substitute.

**Recommendation**: Retry IMF access later; may be transient DNS issue or requires VPN/proxy.

---

## 5. Download and Processing

### 5.1 Expected Raw Cache Location (NOT POPULATED)
```
data/raw/commodity/
└── imf_pcps_{date}.json
```

### 5.2 Processing Steps (NOT EXECUTED)
1. Download JSON data from IMF API
2. Parse price indices for agricultural categories
3. Output to `panel_commodity_prices.csv` (merged with World Bank data)

---

## 6. Series Registered

**Series ID Range**: D850-D899

**Key Series** (REGISTERED BUT NOT POPULATED):
- **D850**: IMF Primary Commodity Price Index — Food
- **D851**: IMF Primary Commodity Price Index — Beverages
- **D852-D899**: Reserved for additional IMF commodity series

**Current Count**: 2 series in registry (all marked `publish: false` due to DNS failure)

**Status**: All IMF series marked with `triage.verdict: "deferred"` and `publish: false`.

---

## 7. Update Frequency and Schedule

**Update Frequency**: Monthly (if data were accessible)
**Typical Release**: End of month

**Current Status**: No updates until DNS issue is resolved.

---

## 8. Contact and Support

**Organization**: IMF Statistics Department
**Website**: https://www.imf.org/en/Data
**Email: statistics@imf.org

---

## 9. Related Documentation

- **Loader Script**: `scripts/L10_imf_commodity.py` (NOT EXECUTED)
- **Decision Log**: D007 (World Bank Pink Sheet as primary, IMF as substitute)
- **Notes**: IMF PCPS remains valuable for cross-validation of World Bank data if access is restored

---

## 10. Next Steps

1. **Retry Access**: Attempt IMF API access again in future sessions (DNS may be transient)
2. **VPN/Proxy**: If persistent, consider accessing via VPN or proxy
3. **Alternative**: Use World Bank Pink Sheet as primary source (already implemented)
4. **Cross-Validation**: Once IMF data is accessible, use for validation of World Bank series

---

*End of DPR_10*
