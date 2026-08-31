# DPR_03: FAO FAOSTAT

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: Food and Agriculture Organization of the United Nations (FAO)
**Data Product**: FAOSTAT
**DPR Version**: 1.0
**Loader Script**: L03_fao_faostat.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: Food and Agriculture Organization (FAO) of the United Nations
**Data Product**: FAOSTAT — Production, Trade, and Food Balance datasets
**Public URL**: https://www.fao.org/faostat/en/#data
**Documentation**: https://fenixservices.fao.org/faostat/static/assets/Guidelines.pdf

**Purpose**: FAOSTAT is the world's largest agricultural database, providing time-series data on production, trade, and food supply for 200+ countries.

**Access Method**: Bulk CSV download (zipped files) — API available but rate-limited

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Countries**: 245+ countries and territories
- **Regions**: Aggregates by continent, sub-region, income classification
- **Coverage**: Global — all UN member states

### 2.2 Temporal Coverage
- **Historical Start**: 1961 (most series)
- **Current End**: 2024 (most recent published)
- **Frequency**: Annual
- **Update Schedule**: Annual, typically published in Q4 each year

### 2.3 Dataset Coverage

| Dataset Code | Dataset Name | Variables | Est. Records |
|--------------|--------------|-----------|--------------|
| QCL | Production — Crops Primary | Area harvested, yield, production | ~500K |
| QCL | Production — Livestock Primary | Stocks, slaughtered, milk, eggs | ~300K |
| TCL | Trade — Crops and Livestock | Export/import quantity and value | ~600K |
| FBS | Food Balances | Supply, utilization, per capita | ~200K |
| RFN | Fertilizers by Nutrient | N, P, K consumption | ~100K |
| RL | Land Use | Agricultural land, cropland, pasture | ~150K |
| EPN | Pesticides Use | Active ingredient consumption | ~50K |

---

## 3. Methodology

### 3.1 Data Collection Method
- **Source**: Country-reported data to FAO via questionnaires
- **Validation**: FAO cross-checks against multiple sources (ministries, trade statistics, satellite imagery)
- **Quality Flags**: Data flagged as Official (O), Estimated (E), Imputed (F), or Calculated (C)

### 3.2 Key Variables — Production (QCL)

| Variable | Description | Units (Original) | Units (Canonical) |
|----------|-------------|------------------|-------------------|
| Area | Harvested area | hectares | hectares |
| Yield | Yield per hectare | hectograms/hectare | tonnes/hectare |
| Production | Total production | tonnes | tonnes |
| Yield | Crop yield | hg/ha | t/ha (÷10,000) |

**Unit Conversion**: FAO reports yield in hectograms per hectare (hg/ha). Conversion to tonnes/hectare: `yield_t_per_ha = yield_hg_per_ha / 10,000`

### 3.3 Key Variables — Trade (TCL)

| Variable | Description | Units |
|----------|-------------|-------|
| Export Quantity | Export quantity | tonnes |
| Import Quantity | Import quantity | tonnes |
| Export Value | Export value | $1000 USD |
| Import Value | Import value | $1000 USD |

### 3.4 Key Variables — Food Balance Sheets (FBS)

| Variable | Description | Units |
|----------|-------------|-------|
| Food Supply | Total food available | tonnes/year |
| Per Capita | Per capita food supply | g/day, kcal/day, g/capita/day |
| Production | Domestic production | tonnes |
| Imports | Total imports | tonnes |
| Exports | Total exports | tonnes |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: Variable — depends on country statistical capacity
- **High Quality**: US, EU, Canada, Australia, Brazil (official statistics)
- **Medium Quality**: China, India, Russia (official but delayed/limited detail)
- **Low Quality**: Conflict zones, small island states (estimates, gaps)

### 4.2 Known Limitations
1. **Country Self-Reporting**: Data quality varies by country capacity
2. **Time Lags**: Developing countries report 1-3 years late
3. **Definition Changes**: Commodity classifications changed in FAOSTAT v3.0 (2014)
4. **Gaps**: Some countries have missing data for certain periods (e.g., conflict years)

### 4.3 Special Notes
- **China Data**: Pre-1986 data may not be comparable to post-1986 due to statistical system changes
- **Former Soviet Union**: 1991 break; pre-1991 reported as USSR, post-1991 as individual republics
- **Yugoslavia**: Similar break in 1991-1992

---

## 5. Access Method

### 5.1 Bulk Download Method
**Preferred Method**: Direct download from FAOSTAT website

**URL Pattern**:
```
https://fenixservices.fao.org/faostat/static/bulkdownloads/{Filename}.zip
```

**Key Files**:
- `Production_Crops_Livestock_E_All_Data_NOFLAG.csv`
- `Trade_CropsLivestock_E_All_Data_NOFLAG.csv`
- `FoodBalanceSheets_E_All_Data_NOFLAG.csv`
- `Fertilizers_use_Nutrient_E_All_Data.csv`
- `LandUse_E_All_Data.csv`
- `Pesticides_use_E_All_Data.csv`

### 5.2 API Access (Not Recommended for Bulk Download)
**Endpoint**: http://fenixservices.fao.org/faostat/api/v1/en/{datasetcode}
**Rate Limits**: 100 calls per minute (severely rate-limited)
**Recommendation**: Use bulk download for initial load; API for targeted updates only

### 5.3 No Authentication Required
FAOSTAT bulk downloads are public; no API key needed.

---

## 6. Download and Processing

### 6.1 Download Date
- **Initial Download**: 2026-07-07
- **Cache Date**: Files stamped `20260707`

### 6.2 Raw Cache Location
```
data/raw/fao/
├── fao_crop_production_bulk_zip.csv
├── FAOSTAT.zip
├── FoodBalanceSheets_E_All_Data_(Normalized).zip
├── FoodBalanceSheets_E_All_Data_NOFLAG.csv
├── Production_Crops_Livestock_E_All_Data_(Normalized).zip
├── Production_Crops_Livestock_E_All_Data_NOFLAG.csv
├── Trade_CropsLivestock_E_All_Data_(Normalized).zip
└── Trade_CropsLivestock_E_All_Data_NOFLAG.csv
```

### 6.3 Processing Steps
1. Download zipped CSV files from FAOSTAT bulk download
2. Extract and parse NOFLAG versions (remove quality flags for simplified processing)
3. Filter to agricultural commodities of interest:
   - Crops: Maize, Wheat, Rice, Soybeans, Barley, Cotton
   - Livestock: Cattle, Hogs, Chickens, Milk, Eggs
4. Convert units: hg/ha → t/ha (divide by 10,000)
5. Extract country-level and global aggregates
6. Output to `panel_yields_global.csv`, `fao_crop_production.csv`, `fao_ag_trade.csv`, `fao_food_supply.csv`

### 6.4 Processed Outputs
- `panel_yields_global.csv` — Global yields for maize, wheat, rice, soybeans, barley
- `fao_crop_production.csv` — Full FAO production dataset (filtered to crops of interest)
- `fao_ag_trade.csv` — Agricultural trade flows (export/import quantities and values)
- `fao_food_supply.csv` — Food balance sheet data

---

## 7. Series Registered

**Series ID Range**: D400-D599

**Key Series**:
- D400-D408: Global crop yields and production (maize, wheat, rice, soybeans, barley)
- D409-D410: Global agricultural trade (export/import quantities)
- D411-D499: Reserved for additional FAO series (food balance, land use, fertilizers)

**Total FAO Series in Registry**: 11

---

## 8. Update Frequency and Schedule

**Update Frequency**: Annual
**Typical Release**: October-November (previous year data)
**Next Expected Update**: November 2026 (2025 data)

**Recommended Refresh Schedule**:
- **Automated Check**: Monthly in Q4
- **Full Refresh**: When new annual data is published

---

## 9. Contact and Support

**Agency Contact**: FAO Statistics Division
**Website**: https://www.fao.org/faostat/en/
**Email**: faostat@fao.org
**Documentation**: https://fenixservices.fao.org/faostat/static/assets/Guidelines.pdf

---

## 10. Related Documentation

- **Loader Script**: `scripts/L03_fao_faostat.py`
- **Processor Script**: `scripts/P02_global_yield_comparison.py`
- **Decision Log**: D005 (bulk download over API)
- **Schema Reference**: `PLAN.md` §3 (Series ID Scheme)

---

*End of DPR_03*
