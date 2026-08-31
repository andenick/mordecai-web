# DPR_11: UN Comtrade — Agricultural Trade

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: United Nations Statistics Division
**Data Product: UN Comtrade Database
**DPR Version**: 1.0
**Loader Script**: L11_comtrade_ag.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: United Nations Statistics Division (UNSD)
**Data Product**: UN Comtrade Database
**Public URL**: https://comtrade.un.org/
**Documentation**: https://comtrade.un.org/Data/doc.aspx

**Purpose**: Bilateral trade statistics (reporter × partner) for 200+ countries, classified by Harmonized System (HS) codes. This DPR focuses on agricultural trade (HS chapters 01-24).

**Access Method**: API (free tier limited to 100 requests per day) or bulk download

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **Reporters**: 200+ countries and territories
- **Partners**: All countries, plus regional aggregates (EU-27, Africa, Asia, World)
- **HS Coverage**: HS chapters 01-24 (agricultural products) plus selected agricultural products in other chapters

### 2.2 Temporal Coverage
- **Historical Start**: 2000 (API); 1962 (bulk download)
- **Current End**: 2024
- **Frequency**: Annual
- **Update Schedule**: Annual (typically Q1-Q2 following year-end)

---

## 3. Methodology

### 3.1 Data Source
- **Primary Source**: Country customs administrations (reporter data)
- **Validation**: UN validates against mirror statistics (partner reports)
- **HS Classification**: HS 1996, HS 2002, HS 2007, HS 2012, HS 2017

### 3.2 Key Variables

| Variable | Description | Units |
|----------|-------------|-------|
| Trade Value | Export or import value | USD |
| Net Weight | Physical quantity | kg |
| Quantity | Quantity in commodity-specific units | varies (tonnes, liters, etc.) |
| Trade Flow | Export (X) or Import (M) | — |
| Reporter | Reporting country | ISO-3 code |
| Partner | Partner country | ISO-3 code |
| Commodity Code | HS code (4-digit, 6-digit) | HS |

### 3.3 Agricultural HS Codes (HS 1988/1992)

| HS Chapter | Description | Example Commodities |
|-------------|-------------|-------------------|
| 01 | Live animals | Cattle, hogs, sheep |
| 02 | Meat and edible meat offal | Beef, pork, poultry |
| 04 | Dairy products | Milk, cheese, butter |
| 06 | Live trees and plants | Nursery stock |
| 07 | Edible vegetables | Potatoes, tomatoes, onions |
| 08 | Edible fruit and nuts | Apples, oranges, bananas |
| 09 | Coffee, tea, spices | Coffee beans, tea leaves |
| 10 | Cereals | Wheat, maize, rice |
| 11 | Milling products | Flour, malt, starch |
| 12 | Oil seeds and oleaginous fruits | Soybeans, sunflowers |
| 15 | Animal/vegetable fats and oils | Soybean oil, palm oil |
| 17 | Sugars and sugar confectionery | Sugar, molasses |
| 18 | Cocoa and cocoa preparations | Cocoa powder, chocolate |
| 20 | Vegetable, fruit, nut preparations | Frozen fruit, jams |
| 22 | Beverages, spirits, vinegar | Wine, beer, fruit juices |
| 23 | Food industry residues | Molasses, animal feed |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: Variable — depends on country statistical capacity
- **Mirror Statistics**: Exporter reports and importer reports often differ (10-30% discrepancy common)

### 4.2 Known Limitations
1. **API Rate Limits**: Free tier limited to 100 requests per day
2. **Mirror Discrepancies**: Export value ≠ import value due to:
   - Re-exports and transshipment
   - CIF vs FOB valuation
   - Timing differences
   - Reporting errors
3. **Delayed Reporting**: Some countries report 1-2 years late
4. **HS Classification Changes**: HS revisions affect time-series consistency

---

## 5. Access Method

### 5.1 API Endpoint
**Public API** (free tier):
```
https://comtrade.un.org/api/get?max=500&type=C&freq=A&px=HS&r={reporter}&p={partner}&rg=all&cc={hs_codes}&ps={periods}
```

**Authentication**: API key recommended but not required for free tier

### 5.2 API Parameters

| Parameter | Required | Example | Description |
|-----------|----------|---------|-------------|
| type | Yes | `C` | Commodities |
| freq | Yes | `A` | Annual |
| px | Yes | `HS` | Classification system |
| r | Yes | `842` | Reporter code (ISO-3 numeric or alpha-3) |
| p | Yes | `all` | Partner code |
| rg | Yes | `all` | Trade flow (all, 1=import, 2=export) |
| cc | Yes | `01-24` | Commodity classification (HS codes) |
| ps | Yes | `2000,2001,2002` | Time periods |
| max | No | `500` | Max records per response |

### 5.3 Country Codes
- **United States**: `842` or `USA`
- **China**: `156` or `CHN`
- **Brazil**: `76` or `BRA`
- **European Union**: `EU` (aggregate)

### 5.4 Bulk Download (Alternative to API)
UN Comtrade offers bulk download for public datasets:
```
https://comtrade.un.org/Data/bulk/
```

---

## 6. Download and Processing

### 6.1 Download Date
- **Initial Download**: 2026-07-07
- **Cache Date**: Files stamped `20260707`

### 6.2 Raw Cache Location
```
data/raw/comtrade/
└── un_comtrade_ag_{date}.json
```

### 6.3 Processing Steps
1. Query UN Comtrade API for major agricultural traders (US, Brazil, China, EU, Argentina, etc.)
2. Filter to HS chapters 01-24 (agricultural products)
3. Aggregate to commodity level (e.g., HS 1006 → "Rice")
4. Build reporter × partner × commodity × year matrix
5. Output to `panel_trade.csv`

### 6.4 Processed Outputs
- `panel_trade.csv` — Bilateral agricultural trade flows (reporter, partner, year, HS code, flow, value, quantity)
- `panel_trade__country_year.csv` — Country-year aggregated trade
- `panel_trade__commodity.csv` — Commodity-aggregated trade
- `panel_trade__bilateral.csv` — Full bilateral matrix

---

## 7. Series Registered

**Series ID Range**: D900-D949

**Key Series**:
- **D900**: UN Comtrade Agricultural Trade — US Exports
- **D901**: UN Comtrade Agricultural Trade — US Imports
- **D902**: UN Comtrade Agricultural Trade — China Exports
- **D903**: UN Comtrade Agricultural Trade — Brazil Exports
- **D904**: UN Comtrade Agricultural Trade — EU-27 Exports
- **D905-D949**: Reserved for additional country/region series (India, Russia, Canada, Australia, etc.)

**Current Count**: 5 series in registry

---

## 8. Update Frequency and Schedule

**Update Frequency**: Annual
**Typical Release**: Q1-Q2 (following year-end)
**Next Expected Update**: March-April 2027 (2026 data)

**Recommended Refresh Schedule**:
- **Automated Check**: Quarterly (Q1-Q2)
- **Full Refresh**: When new annual data is published

---

## 9. Contact and Support

**Organization**: UN Statistics Division
**Website**: https://comtrade.un.org/
**Email: comtrade@un.org

---

## 10. Related Documentation

- **Loader Script**: `scripts/L11_comtrade_ag.py`
- **Processor Script**: `scripts/P08_ag_trade_flows.py`
- **Analysis Modules**: M05 (trade geography), M26-M29 (trade analysis)
- **Schema Reference**: `PLAN.md` §3 (Series ID Scheme)

---

*End of DPR_11*
