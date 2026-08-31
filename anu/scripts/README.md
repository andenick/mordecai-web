# Reproducing Mordecai Data

## Prerequisites
- Python 3.10+
- `pip install -r ../requirements.txt`
- Internet access; a free NASS API key; a free Comtrade key for the trade lane

## Script inventory (23 pipeline scripts + 1 contract validator)

| Script | What it does | Key | Output |
|--------|--------------|-----|--------|
| `L01_nass_crops.py` | US crop yield/production/acreage/prices, 1866-present (6 commodities) | `NASS_API_KEY` | `data/raw/nass/*.json`, `data/processed/nass_crops_*.csv` |
| `L02_nass_livestock.py` | US cattle inventory, 1867-present | `NASS_API_KEY` | `data/raw/nass/*.json` |
| `L03_fao_faostat.py` | Global crop production/yield/area (FAO bulk) | no | `data/processed/fao_crop_production.csv` |
| `L04_fao_trade.py` | Global ag trade quantities/values (FAO bulk) | no | `data/processed/fao_ag_trade.csv`, `data/processed/fao_food_supply.csv` |
| `L05_ers_farm_income.py` | US farm income & wealth statistics, 1910-present | no | `data/processed/ers_farm_income_national.csv` (+state, variable index) |
| `L06_ers_productivity.py` | US TFP + input/output indices, 1948-present | no | `data/raw/ers/ers_productivity_national.csv` (+state, international) |
| `L07_ers_food_prices.py` | ERS Food Price Outlook extracts | no | `data/raw/ers/ers_food_cpi_*.csv` |
| `L08_subsidies.py` | Farm subsidy summaries 2017-2025 (OpenSubsidies.org) | no | `data/raw/subsidies/*` |
| `L09_wb_commodity.py` | World Bank Pink Sheet monthly prices, 1960-present | no | `data/raw/commodity/wb_commodity_prices_tidy.csv` |
| `L10_imf_commodity.py` | IMF PCPS prices (documented blocker — see DPR_10) | no | `data/raw/commodity/imf_commodity_prices.csv` |
| `L11_comtrade_ag.py` | UN Comtrade ag trade, 2000-2024 | `COMTRADE_PRIMARY_KEY` | `data/raw/comtrade/comtrade_ag_trade.csv` |
| `L13_fas_gats.py` | FAS trade via key-free ERS FATUS bulk (documented blocker — DPR_13) | no | `data/raw/fas/fatus_*.csv` |
| `P01_annual_yields.py` | National yield panel (tonnes/ha) | — | `data/processed/panel_yields_us.csv` |
| `P04_commodity_prices.py` | WB + NASS price panel | — | `data/processed/panel_commodity_prices.csv` |
| `P05_subsidy_distribution.py` | Subsidy totals/concentration panel | — | `data/processed/panel_subsidies.csv` |
| `P06_farm_income_panel.py` | Farm income panel (national/state) | — | `data/processed/panel_farm_income.csv` |
| `P07_food_price_pass_through.py` | Food-CPI pass-through panel | — | `data/processed/panel_pass_through.csv` |
| `P08_ag_trade_flows.py` | Comtrade trade-flow panels | — | `data/processed/panel_trade*.csv` |
| `V01`–`V05` | unit / cross-source / temporal-gap / dimensional / outlier validators | — | `data/../output/V0x_*.json` |
| `V06_registry_contract.py` | registry-vs-output contract check (this package) | — | exit code |

## Run order

```bash
# 1. raw fetches (independent; cached under data/raw/)
python scripts/L01_nass_crops.py       # NASS_API_KEY
python scripts/L02_nass_livestock.py   # NASS_API_KEY
python scripts/L03_fao_faostat.py
python scripts/L04_fao_trade.py
python scripts/L05_ers_farm_income.py
python scripts/L06_ers_productivity.py
python scripts/L07_ers_food_prices.py
python scripts/L08_subsidies.py
python scripts/L09_wb_commodity.py
python scripts/L10_imf_commodity.py    # documented blocker; honest failure OK
python scripts/L11_comtrade_ag.py      # COMTRADE_PRIMARY_KEY
python scripts/L13_fas_gats.py

# 2. panels (after their loaders)
python scripts/P01_annual_yields.py
python scripts/P04_commodity_prices.py
python scripts/P05_subsidy_distribution.py
python scripts/P06_farm_income_panel.py
python scripts/P07_food_price_pass_through.py
python scripts/P08_ag_trade_flows.py

# 3. validation
python scripts/V01_unit_validation.py
python scripts/V02_cross_source.py
python scripts/V03_temporal_gaps.py
python scripts/V04_dimensional_analysis.py
python scripts/V05_outlier_detection.py
python scripts/V06_registry_contract.py   # exit 0 = contract holds
```

Validators skip (do not fail) panels this package does not produce. `V06`
asserts the registry counts (80 = 65 verified + 15 known_issues), file
presence for verified series, per-series coverage windows, value sanity, and
the Pink-Sheet month-spread regression guard.

## What you get

`data/raw/` + `data/processed/` reproduce the panels the registry points at
(`file_path` per series). The 15 `known_issues` series produce no data by
design — their `quality.notes` explain each blocker.

## API keys

| Key | Where | Cost |
|-----|-------|------|
| `NASS_API_KEY` | https://quickstats.nass.usda.gov/api | free |
| `COMTRADE_PRIMARY_KEY` | https://comtradedeveloper.un.org/ | free tier |

No keys are bundled with this package. FAO bulk, ERS, World Bank Pink Sheet,
OpenSubsidies and ERS FATUS lanes are key-free.

## Known validator findings (pre-existing, identical to the internal tree)

Two validators exit non-zero on findings that pre-date this package and were
confirmed identical when the same validators ran over the internal build tree
(control run, 2026-08-31):

- `V03` flags temporal gaps in `panel_yields_us.csv` (14 FAIL, state-level
  series with genuine multi-year holes, e.g. wartime suspensions) and
  `panel_farm_income.csv` (83 FAIL; the ERS state panel has staggered state
  coverage). These are data-truth findings, not pipeline errors.
- `V05` cannot compute outliers for `panel_subsidies.csv` (its value-column
  auto-detection picks a string column for this panel's schema). The panel
  itself passes `V01` unit checks.

## Known gaps (honest inventory)

15 registered series ship no data; none is silently dropped or fabricated:

- **D030** no all-crops national yield exists in the NASS extract
- **D651/D652** ERS productivity file has no labor/capital productivity attribute
- **D653** state TFP units (`AL 1996 = 1`) mismatch the registry base (1998=100)
- **D700–D704** ERS food-CPI extract is percent-change only, no index levels
- **D753** no crop-insurance programs in the OpenSubsidies extract
- **D904** EU-27 reporter absent from the Comtrade panel
- **D850/D851** IMF PCPS unreachable at load time (WB Pink Sheet substitutes)
- **D950/D951** FAS GATS loader key-gated, not executed

See the matching DPRs and `quality.notes` in `series_registry.json`.
