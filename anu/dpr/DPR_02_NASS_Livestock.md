# DPR_02: NASS Livestock and Animal Products

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: U.S. Department of Agriculture, National Agricultural Statistics Service (NASS)
**Data Product**: QuickStats API — Livestock and Animals Sector
**DPR Version**: 1.0
**Loader Script**: L02_nass_livestock.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: USDA NASS
**Data Product**: QuickStats API — Animals & Products Sector
**Public URL**: https://quickstats.nass.usda.gov/api
**Parent DPR**: DPR_01_NASS_QuickStats.md (same API, different sector)

**Purpose**: This DPR covers NASS livestock and animal product statistics, including cattle inventory, hog inventories, poultry production, and dairy output. These series are critical for cobweb model testing (M02) and livestock cycle analysis.

---

## 2. Data Coverage

### 2.1 Livestock Commodities

| Commodity | Data Start | Statistics Available | Frequency |
|-----------|------------|----------------------|-----------|
| Cattle | 1867 | Inventory, calves born, calf crop | Annual |
| Hogs | 1867 | Inventory, sows farrowing, pig crop | Annual, Quarterly |
| Broilers | 1959 | Production, slaughter, price | Monthly |
| Turkeys | 1929 | Production, slaughter, price | Monthly |
| Milk | 1925 | Production, price | Monthly |
| Eggs | 1909 | Production, price | Monthly |

### 2.2 Temporal Coverage
- **Historical Start**: 1867 (cattle and hogs)
- **Current End**: 2024
- **Frequency**: Annual (inventory), Quarterly (hogs), Monthly (broilers, milk, eggs)

---

## 3. Methodology

### 3.1 Key Variables

| Variable | Description | Units |
|----------|-------------|-------|
| INVENTORY | Total animals on hand as of survey date | head (1,000 head) |
| PRODUCTION | Total meat or egg production | 1,000 lbs or dozen |
| PRICE RECEIVED | Farm-gate price | $/cwt, $/dozen |
| CALF CROP | Calves born per 100 cows | percent |
| SOWS FARROWING | Sows giving birth | head (1,000 head) |

---

## 4. Data Quality

**Reliability**: High — USDA mandatory reporting for operations over $1,000 in sales
**Accuracy**: CV% typically <3% for national-level inventory estimates
**Limitations**:
- Quarterly hog inventory data begins 1970s (annual only before)
- Price series for some commodities may have gaps in early years

---

## 5. Access Method

Same API endpoint and authentication as DPR_01:
```
https://quickstats.nass.usda.gov/api/api_GET/?key=YOUR_KEY&source_desc=SURVEY&sector_desc=ANIMALS%20%26%20PRODUCTS&commodity_desc={COMMODITY}&statisticcat_desc={STATISTIC}&agg_level_desc=NATIONAL&format=JSON
```

---

## 6. Download and Processing

### 6.1 Raw Cache Location
```
data/raw/nass/
└── nass_CATTLE_INVENTORY_NATIONAL_20260707.json
```

### 6.2 Processing Steps
1. Download inventory and production data for cattle and hogs
2. Extract annual inventory totals for cobweb analysis
3. Convert from 1,000 head to absolute head (multiply by 1,000)
4. Output to livestock panel files

---

## 7. Series Registered

**Series ID Range**: D100-D199

**Key Series**:
- **D100**: US Cattle Inventory — National Total (primary series for cobweb model)
- **D101-D199**: Reserved for additional livestock (hogs, broilers, dairy, eggs)

**Current Count**: 1 series in registry (D100)

---

## 8. Update Schedule

Same as DPR_01 — Annual updates typically in March-April following the year-end.

---

*End of DPR_02*
