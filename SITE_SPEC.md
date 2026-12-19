# SITE_SPEC — Mordecai (agriculture.heterodata.org)

**Version:** v1.0 — 2026-08-24 — Part of Anu Framework v12.2 / the site estate
**Project of record**: the Mordecai agriculture project (commodities & food systems; named for
Mordecai Ezekiel, USDA economist, cobweb-theorem pioneer)
**Status**: spec-first, pre-build (SITE_BUILD_ORCHESTRATION: "no spec, no build")
**Accent**: `#78350f` (soil brown; verified unused across the 16 ecosystem entries — distinct
from the accents already used by sibling sites)

## Mission
Mordecai measures US and world agriculture as an economic system — crop yields, commodity price
cycles, farm income, subsidies, and agricultural trade — from named public statistical sources.
It exists to let a reader see the cobweb dynamics Ezekiel formalized: supply responses that lag
prices, and the price instability that follows.

## Audience
Agricultural-economics students, commodity analysts, and food-system researchers who want
harmonized NASS/FAOSTAT/ERS series with downloadable data and honest provenance — not a market
advisory.

## North-star artifact
`/explore` with the **commodity price-cycle explorer**: World Bank Pink Sheet monthly commodity
prices from 1960-01 onward for the major crops (corn, wheat, soybeans, cotton, rice), charted so
the post-shock boom-bust cycles Ezekiel described are visible at a glance.

## In scope
The `publish: true` series of `the Anu build tree` (80 registered,
76 publish:true as measured 2026-08-24; the package re-measures and the manifest is the shipped
count), grouped by registry category:

- **US crop production & yields** (nass_crops, ~30 series; NASS QuickStats: corn, cotton, hay,
  rice, soybeans, wheat — acreage, production, yield)
- **US livestock** (nass_livestock)
- **World agricultural production** (fao_production; FAOSTAT crop-production extract, 40,623 rows
  measured; land use, fertilizers, pesticides, food supply)
- **Agricultural trade** (fao_trade + comtrade_agricultural; FAO/UN Comtrade; chopped trade panel
  3,565,057 rows)
- **US farm income** (ers_farm_income; national 19,782 + state 440,753 rows measured; ERS)
- **Farm productivity** (ers_productivity; ERS)
- **Food prices** (ers_food_prices; ERS Food Price Outlook)
- **Farm subsidies** (ewg_subsidies; EWG Farm Subsidy Database)
- **Commodity prices** (wb_commodities; World Bank Pink Sheet monthly 1960-01→; chopped
  commodity_prices panel 2,510,773 rows)

## Out of scope
- Blocked/incomplete sources are known gaps, not site content: IMF Primary Commodity Prices
  (endpoint DNS failure — 2 imf_commodities series), FAS GATS (loader never run — 2 fas_gats
  series), AQUASTAT, FAO food-loss, Land Matrix, RMA. Series that cannot be built from working
  sources land in the manifest `known_gaps` block; none are fabricated.
- Downstream food-industry data (restaurant, grocery, CPG) — that is Foodberg (foodberg.org);
  the farm-gate→retail markup analysis (Mordecai A31) is pending and is NOT served until built.
- Market advice, price forecasts, and our own modeling. The site presents observed series only.
- Server-side refresh (static publish package, sibling-site pattern).
- Subsidy recipient-level PII analysis beyond the published EWG aggregates.

## Data sources + KB pointers
- USDA NASS QuickStats — original source: USDA National Agricultural Statistics Service API
- FAOSTAT — Food and Agriculture Organization of the UN (bulk + API)
- USDA ERS — farm income (national/state), productivity, Food Price Outlook
- EWG Farm Subsidy Database — Environmental Working Group
- World Bank Pink Sheet — monthly commodity prices
- UN Comtrade — agricultural trade flows

KB pointers: `the Anu build tree` is the registry of record; every
series carries `dpr_reference` (DPRs live in the AnuData tree). Literature anchors (Ezekiel 1938
cobweb theorem; Patel 2007; McMichael 2009) are background for `/methodology`, not data sources.

## Page inventory
| Route | Purpose | In-scope item it serves | Data-backed? |
|-------|---------|-------------------------|--------------|
| `/` | Landing + domain directory | all categories | yes (counts) |
| `/explore` | Series explorer incl. north-star commodity price-cycle explorer | wb_commodities + all chartable | yes |
| `/domain/<category>` × 9 | One page per registry category (crops, livestock, fao production, trade, farm income, productivity, food prices, subsidies, commodity prices) | each In-scope bullet | yes |
| `/data` | Downloads: per-series CSV/parquet/XLSX + bundles | all | yes |
| `/code` | Code bundle (MIT) | all | yes |
| `/methodology` | Pipeline, proxy flags, known gaps, cobweb framing | all | yes |
| `/about` | What Mordecai is; Ezekiel note; trio cross-links (population, climate) | mission | no |
| `/healthz` | Count-bearing health (503 on missing package) | ops | yes |
| `/llms.txt` | Machine-readable site index | all | yes |
| `/__track` | Telemetry beacon | ops | no |

## Disclaimer block
The data on this site is reconstructed for research transparency and education. It may lag
official revisions or contain reconstruction error, and it is not a substitute for the original
source. For authoritative figures, defer to the named original source for each dataset.

Per-site original-source registry (defer-to list): **USDA NASS, USDA ERS, FAO (FAOSTAT), World
Bank (Pink Sheet), UN Comtrade, Environmental Working Group** — per-series authorities are named
in the package PROVENANCE.csv and data dictionary.

## Acceptance checklist
- [ ] Every page traces to an In-scope item; no page serves an Out-of-scope item; blocked-source
      gaps appear only in `known_gaps`, never as empty series pages.
- [ ] Every data-backed page consumes the web publish package (`Mordecai_Web_v1.0.0`) — no raw
      AnuData trees are served.
- [ ] Every domain page meets STUDY_PAGE_STANDARD.md, carries the canonical disclaimer naming
      that category's original sources, and displays units verbatim; proxy-flagged series (e.g.
      D014 fertilizer proxy) display their proxy status inline.
- [ ] `/healthz` returns count-bearing JSON string-equal to WEB_MANIFEST counts and 503s on a
      missing data mount; verification anywhere uses counts, never bare HTTP 200.
- [ ] Site footer carries the canonical disclaimer (kit); no browser-permission requests;
      `Permissions-Policy` deny header shipped.
- [ ] No workspace paths or workspace-internal references appear anywhere in served content
      (P10/P11).
- [ ] D1–D13 build gate PASS with 0 FAIL before deploy (D13 via check_cdf.py).
