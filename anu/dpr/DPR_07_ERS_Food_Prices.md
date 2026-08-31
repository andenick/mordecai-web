# DPR_07: USDA ERS Food Price Outlook

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: U.S. Department of Agriculture, Economic Research Service (ERS)
**Data Product**: Food Price Outlook
**DPR Version**: 1.0
**Loader Script**: L07_ers_food_prices.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: USDA Economic Research Service
**Data Product**: Food Price Outlook — Consumer Price Index for Food
**Public URL**: https://www.ers.usda.gov/data-products/food-price-outlook/
**Documentation**: https://www.ers.usda.gov/data-products/food-price-outlook/documentation-and-methods/

**Purpose**: Monthly and annual food CPI series, including historical data, current month values, and forecasts. Used for food price pass-through analysis (M10) and inflation tracking.

**Access Method**: Excel and CSV downloads from ERS website (no API)

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **National**: US CPI for food
- **Regional**: Not available (national only)

### 2.2 Temporal Coverage
- **Historical Start**: 1974 (annual), 1960 (selected series)
- **Current End**: 2024 (historical), 2026 (forecast)
- **Frequency**: Monthly
- **Update Schedule**: Monthly (first Thursday of each month)

---

## 3. Methodology

### 3.1 Data Source
- **Source**: Bureau of Labor Statistics (BLS) Consumer Price Index (CPI)
- **ERS Processing**: ERS aggregates BLS CPI categories and generates forecasts

### 3.2 Key Variables

| Variable | Description | Units | Base Period |
|----------|-------------|-------|------------|
| CPI — All Food | Food CPI, all items | index | 1982-84=100 |
| CPI — Food at Home | Grocery store food (supermarket) | index | 1982-84=100 |
| CPI — Food Away from Home | Restaurant food | index | 1982-84=100 |
| CPI — Cereals and Bakery | Grain-based foods | index | 1982-84=100 |
| CPI — Meats | Meat, poultry, fish | index | 1982-84=100 |
| CPI — Dairy | Dairy products | index | 1982-84=100 |
| CPI — Fruits and Vegetables | Fresh and processed produce | index | 1982-84=100 |
| Annual Change | Year-over-year percent change | percent | — |
| Forecast | Forecast for next 1-2 years | index | — |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: Very High — based on BLS CPI (gold standard)
- **Accuracy**: BLS CPI has sampling error but is highly accurate for national aggregates

### 4.2 Known Limitations
1. **Forecasts Uncertain**: ERS forecasts are probabilistic; actuals may differ
2. **Geographic Scope**: National CPI only; regional food prices vary
3. **Quality Adjustments**: BLS CPI adjusts for quality changes (hedonic regression), which may obscure true inflation

---

## 5. Access Method

### 5.1 Download URLs
**Historical Annual Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/53939/Annual_Food_Price history_and_forecast_1974_2025.xlsx
```

**Current Monthly Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/53939/Monthly_Food_Price_Forecast_Data_2023_2026.xlsx
```

### 5.2 No API
No API is available for ERS food price data. Access is via Excel/CSV downloads only.

---

## 6. Download and Processing

### 6.1 Raw Cache Location
```
data/raw/ers/
├── ers_food_cpi_annual_1974_2025.csv
├── ers_food_cpi_current_2023_2026.csv
└── ers_food_cpi_forecast_history.csv
```

### 6.2 Processing Steps
1. Download Excel files from ERS website
2. Parse monthly CPI series for all food categories
3. Separate historical data from forecasts
4. Output to `food_price_outlook_annual.csv`, `food_price_outlook_current.csv`

### 6.3 Processed Outputs
- `ers_food_cpi_annual_1974_2025.csv` — Historical annual food CPI 1974-present
- `ers_food_cpi_current_2023_2026.csv` — Current monthly CPI plus forecasts
- `ers_food_cpi_forecast_history.csv` — History of ERS forecasts and actuals

---

## 7. Series Registered

**Series ID Range**: D700-D749

**Key Series**:
- **D700**: US Food CPI — All Food
- **D701**: US Food CPI — Food at Home
- **D702**: US Food CPI — Cereals and Bakery Products
- **D703**: US Food CPI — Meats
- **D704**: US Food CPI — Dairy Products
- **D705-D749**: Reserved for additional food price series (fruits/vegetables, beverages, fats/oils)

**Current Count**: 5 series in registry

---

## 8. Update Schedule

**Update Frequency**: Monthly
**Typical Release**: First Thursday of each month
**Next Expected Update**: First Thursday of next month

**Recommended Refresh Schedule**:
- **Automated Check**: Weekly (first week of month)
- **Full Refresh**: When new monthly data is published

---

*End of DPR_07*
