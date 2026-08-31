# Anu replication package -- full pipeline.
# Raw fetches are cached under data/raw/ and skipped when present.
PY := python
L := L01_nass_crops L02_nass_livestock L03_fao_faostat L04_fao_trade \
     L05_ers_farm_income L06_ers_productivity L07_ers_food_prices \
     L08_subsidies L09_wb_commodity L10_imf_commodity L11_comtrade_ag \
     L13_fas_gats
P := P01_annual_yields P04_commodity_prices P05_subsidy_distribution \
     P06_farm_income_panel P07_food_price_pass_through P08_ag_trade_flows
V := V01_unit_validation V02_cross_source V03_temporal_gaps \
     V04_dimensional_analysis V05_outlier_detection V06_registry_contract

all: load process validate
load:
	for s in $(L); do $(PY) scripts/$$s.py || exit 1; done
process:
	for s in $(P); do $(PY) scripts/$$s.py || exit 1; done
validate:
	for s in $(V); do $(PY) scripts/$$s.py || exit 1; done

.PHONY: all load process validate
