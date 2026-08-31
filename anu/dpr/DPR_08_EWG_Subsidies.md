# DPR_08: EWG Farm Subsidy Database (OpenSubsidies.org)

**Data Provenance Record**

**Created**: 2026-07-12
**Source Organization**: Environmental Working Group (EWG)
**Data Product**: Farm Subsidy Database — OpenSubsidies.org
**DPR Version**: 1.0
**Loader Script**: L08_subsidies.py
**Access Date**: 2026-07-07

---

## 1. Source Overview

**Organization**: Environmental Working Group (non-profit)
**Data Product**: Farm Subsidy Database — OpenSubsidies.org
**Public URL**: https://www.ewg.org/opensubsidies.org/
**Documentation**: https://www.ewg.org/opensubsidies.org/methodology

**Purpose**: USDA farm subsidy payment records at recipient-level, including payment amount, program, commodity, and location. Derived from USDA Farm Service Agency records via FOIA requests.

**Access Method**: JSON API (no authentication required)

**IMPORTANT NOTE**: This DPR covers the OpenSubsidies.org JSON API (2017-2025). The original EWG bulk CSV (1995-2012) is no longer available for download.

---

## 2. Data Coverage

### 2.1 Geographic Coverage
- **National**: All 50 states + DC
- **State-Level**: All states with subsidy recipients
- **County-Level**: All counties with subsidy recipients (where available)

### 2.2 Temporal Coverage
- **Historical Start**: 2017 (OpenSubsidies.org launch)
- **Current End**: 2025 (most recent available)
- **Frequency**: Annual
- **Update Schedule**: Monthly (new payment records added as USDA releases them)

**NOTE**: The original EWG database covered 1995-2012, but that data is no longer accessible via bulk download. OpenSubsidies.org covers 2017-present.

---

## 3. Methodology

### 3.1 Data Source
- **Primary Source**: USDA Farm Service Agency (FSA) payment records
- **Legal Basis**: Freedom of Information Act (FOIA) requests by EWG
- **Coverage**: All federal farm program payments exceeding certain thresholds

### 3.2 Key Variables

| Variable | Description | Units |
|----------|-------------|-------|
| Total Subsidies | Total payments per recipient/year | USD |
| Total Payments | Count of payment transactions | count |
| Program | Farm program (ARC, PLC, crop insurance, conservation) | category |
| Commodity | Crop/commodity associated with payment | category |
| State | Recipient state | state |
| County | Recipient county | county |
| Year | Payment year | year |

### 3.3 Program Categories

| Program Type | Description |
|--------------|-------------|
| Commodity Programs | ARC-CO, PLC, ARC-Individual |
| Crop Insurance | Federal crop insurance premium subsidies |
| Conservation | CRP, CSP, EQIP, and other conservation programs |
| Disaster | Disaster assistance payments |
| Marketing Loans | Marketing loan gains and LDPs |

---

## 4. Data Quality and Limitations

### 4.1 Quality Indicators
- **Reliability**: Very High — administrative payment records (not survey data)
- **Accuracy**: Exact payment amounts (not estimates)

### 4.2 Known Limitations
1. **Coverage Gap**: 2013-2016 missing (transition from old EWG database to OpenSubsidies.org)
2. **1995-2012**: Not accessible via current API; would require separate FOIA request or archival research
3. **Privacy Threshold**: Small payments and some recipient names redacted (<$5,000 or <10 recipients in county)
4. **Time Lag**: Payment records appear 1-2 years after payment (USDA processing delays)

### 4.3 Special Notes
- **Program Mix Evolution**: Direct payments ended 2013; ARC/PLC began 2014; crop insurance share grew significantly since 2008
- **Concentration**: Top 10% of recipients typically receive 70-80% of total payments

---

## 5. Access Method

### 5.1 API Endpoint
OpenSubsidies.org provides a public JSON API:

```
https://opensubsidies.org/api/
```

### 5.2 No Authentication Required
OpenSubsidies.org API is public; no API key needed.

### 5.3 API Examples

**All payments by year**:
```
https://opensubsidies.org/api/program/{year}/
```

**All payments by state**:
```
https://opensubsidies.org/api/program/{state}/
```

**Specific program**:
```
https://opensubsidies.org/api/program/{program_code}/
```

**Bulk Download**:
```
https://opensubsidies.org/data/opensubsidies_full_{year}.json
```

### 5.4 Parameters

| Parameter | Type | Example | Description |
|-----------|------|---------|-------------|
| year | integer | `2024` | Payment year |
| state | string | `IOWA` | State name (all caps) |
| program_code | string | `arc-co` | Program identifier |

---

## 6. Download and Processing

### 6.1 Download Date
- **Initial Download**: 2026-07-07
- **Cache Date**: Files stamped `20260707`

### 6.2 Raw Cache Location
```
data/raw/subsidies/
└── opensubsidies_full_2017_2025.json
```

### 6.3 Processing Steps
1. Download JSON files from OpenSubsidies.org API for each year 2017-2025
2. Parse payment records and aggregate to state and national level
3. Group by program type (commodity, crop insurance, conservation)
4. Calculate recipient counts and payment totals
5. Output to `panel_subsidies.csv`

### 6.4 Processed Outputs
- `panel_subsidies.csv` — Subsidy totals, recipient counts, program breakdown (2017-2025)

---

## 7. Series Registered

**Series ID Range**: D750-D799

**Key Series**:
- **D750**: US Farm Subsidies — Total Payments (2017-2025)
- **D751**: US Farm Subsidies — Count of Recipients (2017-2025)
- **D752**: US Farm Subsidies — Commodity Programs (ARC/PLC) (2017-2025)
- **D753**: US Farm Subsidies — Crop Insurance Premiums (2017-2025)
- **D754**: US Farm Subsidies — Conservation Programs (2017-2025)
- **D755-D799**: Reserved for additional subsidy breakdowns (by commodity, state, program detail)

**Current Count**: 5 series in registry

**IMPORTANT**: Coverage is 2017-present only. 1995-2012 data not currently available.

---

## 8. Update Frequency and Schedule

**Update Frequency**: Monthly
**Typical Schedule**: New payment records added as USDA processes them (1-2 year lag)

**Recommended Refresh Schedule**:
- **Automated Check**: Quarterly
- **Full Refresh**: When new payment year is published

---

## 9. Contact and Support

**Organization**: Environmental Working Group
**Website**: https://www.ewg.org/opensubsidies.org/
**Email**: opensubsidies@ewg.org

---

## 10. Related Documentation

- **Loader Script**: `scripts/L08_subsidies.py`
- **Processor Script**: `scripts/P05_subsidy_distribution.py`
- **Analysis Modules**: M16-M19 (subsidy distribution, concentration, policy evolution, acreage effects)
- **Decision Log**: D004 (total payments as primary series)

---

*End of DPR_08*
