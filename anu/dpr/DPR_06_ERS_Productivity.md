# DPR_06: USDA ERS Agricultural Productivity

**Data Provenance Record**

**Created**: 2026-07-12
**Source Agency**: U.S. Department of Agriculture, Economic Research Service (ERS)
**Data Product: Agricultural Productivity in the U.S.
**DPR Version**: 1.0
**Loader Script**: L06_ers_productivity.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: USDA Economic Research Service
**Data Product**: Agricultural Productivity in the U.S.
**Public URL**: https://www.ers.usda.gov/data-products/agricultural-productivity-in-the-us/
**Documentation**: https://www.ers.usda.gov/data-products/agricultural-productivity-in-the-us/documentation/

**Purpose**: Measures of total factor productivity (TFP), labor productivity, and capital productivity in US agriculture, allowing analysis of technological change and efficiency over time.

**Access Method**: Excel and CSV downloads from ERS website (no API)

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **National**: Aggregate US agricultural sector
- **State**: All 48 contiguous states (state TFP from 1960; Alaska and Hawaii included in national only)

### 2.2 Temporal Coverage
- **Historical Start**: 1948 (national), 1960 (state)
- **Current End**: 2024
- **Frequency**: Annual
- **Update Schedule**: Annual (typically August-September)

---

## 3. Methodology

### 3.1 Measurement Approach
- **Method**: Growth accounting — TFP = output growth / input growth
- **Output Index**: Aggregate agricultural output (crops + livestock) adjusted for quality
- **Input Index**: Weighted aggregate of capital, labor, land, and intermediate inputs
- **Base Year**: 1948 = 100 (national), 1998 = 100 (state)

### 3.2 Key Variables — National

| Variable | Description | Units | Base Year |
|----------|-------------|-------|-----------|
| TFP Index | Total factor productivity | index | 1948=100 |
| Labor Productivity | Output per hour worked | index | 1948=100 |
| Capital Productivity | Output per unit of capital services | index | 1948=100 |
| Land Productivity | Output per acre | index | 1948=100 |
| Output Quantity Index | Aggregate output | index | 1948=100 |
| Input Quantity Index | Aggregate inputs | index | 1948=100 |

### 3.3 Key Variables — State

| Variable | Description | Units | Base Year |
|----------|-------------|-------|-----------|
| TFP Index | State-level total factor productivity | index | 1998=100 |
| Output Growth | Annual output growth rate | percent | — |
| Input Growth | Annual input growth rate | percent | — |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: High — constructed from NASS and Census data using established growth accounting methods
- **Accuracy**: State-level estimates have wider confidence intervals than national

### 4.2 Known Limitations
1. **State coverage**: Alaska and Hawaii only in national series
2. **Measurement lags**: State data typically lags national by 1 year
3. **Definitional changes**: Input categories refined over time (e.g., precision agriculture equipment)

### 4.3 Special Notes
- **TFP vs Yield**: TFP measures output per unit of *all* inputs, not just land (yield). Yield gains from increased fertilizer use are captured in inputs, not TFP.
- **Benchmarking**: State indices use 1998 = 100 as base, not 1948

---

## 5. Access Method

### 5.1 Download URLs
**National Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/53173/AGPROD_National.xlsx
```

**State Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/53173/AGPROD_State.xlsx
```

**International Data**:
```
https://www.ers.usda.gov/webdocs/DataFiles/53173/AGPROD_International.xlsx
```

### 5.2 No API
No API is available for ERS productivity data. Access is via Excel/CSV downloads only.

---

## 6. Download and Processing

### 6.1 Raw Cache Location
```
data/raw/ers/
├── ers_productivity_national.csv
├── ers_productivity_state.csv
└── ers_productivity_international.csv
```

### 6.2 Processing Steps
1. Download Excel files from ERS website
2. Parse national and state sheets
3. Extract TFP, labor productivity, capital productivity indices
4. Output to `ers_productivity_national.csv`, `ers_productivity_state.csv`

### 6.3 Processed Outputs
- `ers_productivity_national.csv` — National TFP and productivity indices 1948-2024
- `ers_productivity_state.csv` — State TFP indices 1960-2024
- `ers_productivity_international.csv` — International comparisons (US vs other countries)

---

## 7. Series Registered

**Series ID Range**: D650-D699

**Key Series**:
- **D650**: US Agricultural Total Factor Productivity — National Index
- **D651**: US Agricultural Labor Productivity — National Index
- **D652**: US Agricultural Capital Productivity — National Index
- **D653**: US Agricultural Total Factor Productivity — State-Level
- **D654-D699**: Reserved for additional productivity series (land productivity, input indices)

**Current Count**: 4 series in registry

---

## 8. Update Schedule

**Update Frequency**: Annual
**Typical Release**: August-September
**Next Expected Update**: September 2026 (2025 data)

---

*End of DPR_06*
