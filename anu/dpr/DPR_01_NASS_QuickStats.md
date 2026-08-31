# DPR_01: USDA NASS QuickStats

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: U.S. Department of Agriculture, National Agricultural Statistics Service (NASS)
**DPR Version**: 1.0
**Loader Script**: L01_nass_crops.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: USDA NASS
**Data Product**: QuickStats API
**Public URL**: https://quickstats.nass.usda.gov/api
**Documentation**: https://quickstats.nass.usda.gov/api/help

**Purpose**: The QuickStats API provides access to USDA NASS agricultural statistics at national, state, and county levels. This is the primary source for US crop production, yields, acreage, and prices.

**API Access**: Requires free API key (obtained from https://quickstats.nass.usda.gov/api/api_KEY/sign-up)

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Level**: National, State (50 states + DC), County (where available)
- **States**: All 50 US states + District of Columbia
- **International**: None (US-only)

### 2.2 Temporal Coverage
- **Historical Start**: 1866 (corn, wheat, cotton)
- **Current End**: 2024 (most recent published data)
- **Frequency**: Annual
- **Update Schedule**: Annual, typically published 6-12 months after harvest

### 2.3 Commodity Coverage

| Commodity | Data Start | Statistics Available |
|-----------|------------|---------------------|
| Corn | 1866 | Yield, production, area planted, area harvested, price |
| Soybeans | 1924 | Yield, production, area planted, area harvested, price |
| Wheat | 1866 | Yield, production, area planted, area harvested, price |
| Cotton | 1867 | Yield, production, area planted, area harvested, price |
| Rice | 1867 | Yield, production, area planted, area harvested, price |
| Hay | 1909 | Yield, production, area harvested, price |

---

## 3. Methodology

### 3.1 Data Collection Method
- **Survey Type**: Annual survey of farm operators
- **Sample Frame**: NASS maintains a master list of all known US farms and ranches
- **Response Rate**: Typically 75-85% for major crops
- **Imputation**: None for published series (values are directly reported)

### 3.2 Key Variables

| Variable | Description | Units (Original) | Units (Canonical) |
|----------|-------------|------------------|-------------------|
| YIELD | Crop yield per harvested acre | bushels/acre or pounds/acre | tonnes/hectare |
| PRODUCTION | Total production | bushels, tons, or pounds | tonnes |
| AREA PLANTED | Acres planted for all purposes | acres | hectares |
| AREA HARVESTED | Acres harvested for grain | acres | hectares |
| PRICE RECEIVED | Season-average price received by farmers | $/bushel, $/cwt, $/lb | $/unit (preserved) |

### 3.3 Unit Conversion Factors

| Conversion | Factor | Source |
|------------|--------|--------|
| Corn: bu/ac → t/ha | ×0.0628 | USDA NASS documentation |
| Soybeans: bu/ac → t/ha | ×0.0673 | USDA NASS documentation |
| Wheat: bu/ac → t/ha | ×0.0673 | USDA NASS documentation |
| Cotton: lb/ac → t/ha | ×0.00112 | USDA NASS documentation |
| Rice: lb/ac → t/ha | ×0.00112 | USDA NASS documentation |
| Hay: tons/ac → t/ha | ×2.2417 | USDA NASS documentation |
| Acres → Hectares | ×0.404686 | Standard conversion |
| Bushels → Tonnes (corn) | ×0.0254 | Standard conversion |
| Bushels → Tonnes (soybeans, wheat) | ×0.0272 | Standard conversion |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: High — official USDA statistics with mandatory reporting for large operations
- **Accuracy**: Coefficient of variation (CV%) typically <5% for national-level estimates
- **Consistency**: Very high — consistent methodology since 1866

### 4.2 Known Limitations
1. **County-level gaps**: Before 1900, state-level only; county data starts 1910-1950 depending on state
2. **Price series**: Price received data begins 1917 for corn/wheat, 1938 for soybeans, 1867 for cotton/rice
3. **Missing years**: No missing years at national level for major series 1866-present
4. **Definition changes**: Some commodity definitions changed over time (e.g., "all wheat" vs specific wheat classes)

### 4.3 Special Notes
- **Cotton units**: Original units are 480lb bales for production; converted to tonnes
- **Rice units**: Original units are cwt (hundredweight); converted to tonnes
- **Hay**: Area harvested only (no "area planted" — hay is perennial in many regions)

---

## 5. Access Method

### 5.1 API Endpoint
```
https://quickstats.nass.usda.gov/api/api_GET/
```

### 5.2 Authentication
- **Method**: API key via `key` parameter
- **Key Source**: environment variable `NASS_API_KEY` (free registration: https://quickstats.nass.usda.gov/api)
- **Key Value**: set via the `NASS_API_KEY` environment variable (no key is bundled with this package)

### 5.3 Rate Limits
- **Limit**: 5,000 calls per day
- **Throttling**: No documented hourly limit; daily limit resets at midnight ET

### 5.4 Query Parameters
| Parameter | Required | Example | Description |
|-----------|----------|---------|-------------|
| key | Yes | `YOUR_KEY` | API key |
| source_desc | Yes | `SURVEY` | Data source (SURVEY, CENSUS) |
| sector_desc | Yes | `CROPS` | Sector (CROPS, ECONOMICS, ANIMALS) |
| commodity_desc | Yes | `CORN` | Commodity |
| statisticcat_desc | Yes | `YIELD` | Statistic category |
| agg_level_desc | Yes | `NATIONAL` | Aggregation level |
| year | No | `2024` | Single year or range (e.g., `2000_2024`) |
| format | Yes | `JSON` | Response format (JSON, CSV) |

### 5.5 Example Query
```bash
https://quickstats.nass.usda.gov/api/api_GET/?key=YOUR_KEY&source_desc=SURVEY&sector_desc=CROPS&commodity_desc=CORN&statisticcat_desc=YIELD&agg_level_desc=NATIONAL&year=2024&format=JSON
```

---

## 6. Download and Processing

### 6.1 Download Date
- **Initial Download**: 2026-07-07
- **Cache Date**: Files stamped `20260707`

### 6.2 Raw Cache Location
```
data/raw/nass/
├── nass_CORN_YIELD_NATIONAL_20260707.json
├── nass_CORN_PRODUCTION_NATIONAL_20260707.json
├── nass_CORN_AREA_PLANTED_NATIONAL_20260707.json
├── nass_CORN_AREA_HARVESTED_NATIONAL_20260707.json
├── nass_CORN_PRICE_RECEIVED_NATIONAL_20260707.json
├── nass_SOYBEANS_*.json
├── nass_WHEAT_*.json
├── nass_COTTON_*.json
├── nass_RICE_*.json
├── nass_HAY_*.json
└── nass_CATTLE_INVENTORY_NATIONAL_20260707.json
```

### 6.3 Processing Steps
1. Download national and state-level JSON files for each commodity × statistic combination
2. Parse JSON response to extract data rows
3. Apply unit conversions (bushels → tonnes, acres → hectares)
4. Aggregate national yields weighted by production for cross-commodity averages
5. Output to `panel_yields_us.csv` and commodity-specific CSVs

### 6.4 Processed Outputs
- `panel_yields_us.csv` — All US crop yields 1866-2024
- `nass_crops_CORN.csv` — Corn-specific data
- `nass_crops_SOYBEANS.csv` — Soybeans-specific data
- `nass_crops_WHEAT.csv` — Wheat-specific data
- `nass_crops_COTTON.csv` — Cotton-specific data
- `nass_crops_RICE.csv` — Rice-specific data
- `nass_crops_HAY.csv` — Hay-specific data
- `nass_crops_summary.csv` — Summary statistics

---

## 7. Series Registered

**Series ID Range**: D001-D099

**Key Series**:
- D001-D005: US Corn (yield, production, acreage, price)
- D006-D010: US Soybeans (yield, production, acreage, price)
- D011-D015: US Wheat (yield, production, acreage, price)
- D016-D020: US Cotton (yield, production, acreage, price)
- D021-D025: US Rice (yield, production, acreage, price)
- D026-D029: US Hay (yield, production, acreage, price)
- D030: All Crops Program Yield
- D100: Cattle Inventory

**Total NASS Series in Registry**: 31

---

## 8. Update Frequency and Schedule

**Update Frequency**: Annual
**Typical Release**: February-April following harvest year
**Next Expected Update**: March 2026 (2025 crop year data)

**Recommended Refresh Schedule**:
- **Automated Check**: Weekly in February-April
- **Full Refresh**: When new annual data is published

---

## 9. Contact and Support

**Agency Contact**: USDA NASS
**Website**: https://www.nass.usda.gov/
**API Support**: https://quickstats.nass.usda.gov/api/help
**Email**: NASS.user.support@usda.gov

---

## 10. Related Documentation

- **Loader Script**: `scripts/L01_nass_crops.py`
- **Processor Script**: `scripts/P01_annual_yields.py`
- **Decision Log**: D001 (metric units), D003 (marketing year mapping)
- **Schema Reference**: `PLAN.md` §3 (Series ID Scheme)

---

*End of DPR_01*
