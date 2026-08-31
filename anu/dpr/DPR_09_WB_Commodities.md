# DPR_09: World Bank Commodity Price Data (Pink Sheet)

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: World Bank
**Data Product**: Commodity Price Data (Pink Sheet)
**DPR Version**: 1.0
**Loader Script**: L09_wb_commodity.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: World Bank, Development Economics Data Group
**Data Product**: Commodity Price Data (The "Pink Sheet")
**Public URL**: https://www.worldbank.org/en/research/commodity-markets
**Documentation**: https://www.worldbank.org/en/research/commodity-markets/commodity-price-data

**Purpose**: Monthly price data for 70+ commodities, including agricultural commodities, metals, and energy. The Pink Sheet is the primary global commodity price source used by researchers and policymakers.

**Access Method**: Excel download (no API required)

**Decision D007**: World Bank Pink Sheet is the PRIMARY commodity price source for Mordecai. IMF PCPS (DPR_10) is secondary/substitute.

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Prices**: International prices (typically US port or major export market)
- **Currencies**: Nominal USD; real indices available (2010=100, 2015=100, 2020=100)

### 2.2 Temporal Coverage
- **Historical Start**: 1960 (most agricultural commodities)
- **Current End**: 2024 (most recent published)
- **Frequency**: Monthly
- **Update Schedule**: Monthly (typically first Friday of each month)

---

## 3. Methodology

### 3.1 Data Sources
- **Agricultural Prices**: USDA, FAO, London Metal Exchange (LME), ICE Futures
- **Method**: World Bank compiles prices from multiple exchanges and publishes a standardized monthly average

### 3.2 Key Agricultural Commodities

| Commodity | Code | Description | Units |
|-----------|------|-------------|-------|
| Maize | PMAIZMT | Corn, No.2 Yellow, US Gulf | $/metric ton |
| Wheat | PWHEAMT | Wheat, No.1 Hard Red Winter, US Gulf | $/metric ton |
| Rice | PRICENPQ | Rice, Thai 5% Broken, Bangkok | $/metric ton |
| Soybeans | PSOYB | Soybeans, No.2 Yellow, Chicago | $/metric ton |
| Soybean Oil | PSOYOIL | Soybean Oil, Crude, Chicago | $/metric ton |
| Sugar | PSUGAUSA | Sugar, World, Free Market | $/kg |
| Coffee | PCOFFOTM | Coffee, Other Mild Arabicas, ICO | $/kg |
| Cocoa | PCOCOUSD | Cocoa, International Cocoa Organization | $/kg |
| Cotton | PCOTTIND | Cotton, Index A, Liverpool | $/kg |
| Banana | PBANANA | Banana, Central America/Europe | $/kg |
| Beef | PBEEF | Beef, Select, Australia, US | $/kg |
| Chicken | PCHICK | Chicken, Broilers, US | $/kg |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: High — compiled from reputable exchanges and government sources
- **Accuracy**: Spot prices reflect market conditions; some commodities have thin markets

### 4.2 Known Limitations
1. **Price Basis**: Prices are for specific locations/grades (e.g., "US Gulf port corn"); may not reflect prices in other regions
2. **Futures vs Physical**: Some prices are futures prices (e.g., Chicago soybeans), not physical spot prices
3. **Unit Conversions**: World Bank uses metric tons, kilograms; conversions from bushels/pounds are standardized

---

## 5. Access Method

### 5.1 Download URLs
**Monthly Data (CSV)**:
```
https://www.worldbank.org/en/research/commodity-markets/commodity-price-data
```

**Direct CSV Link** (monthly updates):
```
https://commodities.worldbank.org/sites/default/files/commodity_prices_monthly.csv
```

**Historical Data (Excel)**:
Download from Pink Sheet page (monthly update with historical series)

### 5.2 No API
No API is required. Direct CSV/Excel download is available.

### 5.3 No Authentication Required
World Bank commodity price data is public; no API key needed.

---

## 6. Download and Processing

### 6.1 Download Date
- **Initial Download**: 2026-07-07
- **Cache Date**: Files stamped `20260707`

### 6.2 Raw Cache Location
```
data/raw/commodity/
└── world_bank_pink_sheet_20260707.csv
```

### 6.3 Processing Steps
1. Download CSV file from World Bank website
2. Parse monthly price series for agricultural commodities
3. Reshape from wide format (months as columns) to long format
4. Separate nominal prices from real indices
5. Output to `panel_commodity_prices.csv`

### 6.4 Processed Outputs
- `panel_commodity_prices.csv` — Monthly agricultural commodity prices 1960-2024

---

## 7. Series Registered

**Series ID Range**: D800-D849

**Key Series**:
- **D800**: World Bank Commodity Price — Maize ($/metric ton)
- **D801**: World Bank Commodity Price — Wheat ($/metric ton)
- **D802**: World Bank Commodity Price — Rice ($/metric ton)
- **D803**: World Bank Commodity Price — Soybeans ($/metric ton)
- **D804**: World Bank Commodity Price — Soybean Oil ($/metric ton)
- **D805**: World Bank Commodity Price — Sugar ($/kg)
- **D806**: World Bank Commodity Price — Coffee ($/kg)
- **D807**: World Bank Commodity Price — Cotton ($/kg)
- **D808**: World Bank Commodity Price — Banana ($/kg)
- **D809**: World Bank Commodity Price — Beef ($/kg)
- **D810-D849**: Reserved for additional commodities (cocoa, rubber, tea, palm oil, etc.)

**Current Count**: 10 series in registry

---

## 8. Update Frequency and Schedule

**Update Frequency**: Monthly
**Typical Release**: First Friday of each month
**Next Expected Update**: First Friday of next month

**Recommended Refresh Schedule**:
- **Automated Check**: Weekly (first week of month)
- **Full Refresh**: When new monthly data is published

---

## 9. Contact and Support

**Organization**: World Bank, Development Economics Data Group
**Website**: https://www.worldbank.org/en/research/commodity-markets
**Email: commodities@worldbank.org

---

## 10. Related Documentation

- **Loader Script**: `scripts/L09_wb_commodity.py`
- **Processor Script**: `scripts/P04_commodity_prices.py`
- **Analysis Modules**: M06 (volatility), M07 (pass-through), M09 (cycles)
- **Decision Log**: D007 (WB Pink Sheet as primary, IMF as secondary)

---

*End of DPR_09*
