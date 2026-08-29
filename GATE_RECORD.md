# Mordecai — D1–D13 Pre-Deploy Gate Record

**Gated**: 2026-08-24 (item MS4, TRIO_SITES plan) · **Mode**: local tree render + live boot
**Verdict**: **PASS — 13/13 dimensions, 0 FAIL** (D7 conditional, see below; D13 7/7 checks)

| Dim | Verdict | Evidence (method: what was opened, by what check) |
|---|---|---|
| **D1 Data authenticity** HARD | **PASS** | Spot-check across domains: D001 (nass_crops) 160 rows == manifest, source `panel_yields_us.csv` present; D800 (wb_commodities) 798 rows == manifest, source `panel_commodity_prices.csv` present (the L09-corrected Pink Sheet panel — per-year value-multiset validated against the registered panel at build). Package-level: 65 parquets re-measured = 434,140 = manifest = per-series sum; registry coverage asserted both ways (65 shipped + 15 known_gaps = 80 registered); no silent drops; proxy absence explicitly recorded. Method: pandas reads of chopped CSV vs `the Anu build treedata/processed/`. |
| D2 Completeness | PASS | 15 routes rendered 200 via `tools/render_static.py` (TestClient walk incl. 9 domain pages + unknown-category 404s tested); 99 pytest green. |
| D3 Offline | PASS | Only external `href`s are ecosystem anchors; all assets vendored under `static/_shared/`. |
| D4 Identity | PASS | Kit header/footer partials with Arcanum Research mark; nav vocabulary from scaffold. |
| D5 UX | PASS | Landing what+why + entry cards; north-star commodity price-cycle explorer featured on `/explore` (5 crops, dual-axis for cotton's verbatim usd_per_kg); empty/error states tested. |
| D6 Ops | PASS | `/healthz` exact on live boot: `ok package=mounted series=65 csv=65 parquet=65 xlsx=65 chartable=65`, 503 degraded on missing mount; telemetry `mordecai`/`mordecai-synthetic`; no host ports; `restart: unless-stopped` (compose:43). |
| D7 Docs | **PASS (conditional)** | SITE_SPEC.md + README in tree. `domains_registry.json` entry + `site_docs/mordecai.md` land at TRIO1/TRIO2 post-route. |
| D8 Depth parity | PASS | Blueprint complete: Explore/Data/Code/Methodology/About + 9 domain pages; known-gaps table (15) on /methodology — partials honestly labeled, never faked as empty series. |
| **D9 Branding + dual-anchor** HARD | PASS | Single accent `#78350f`; ASK tokens/chrome; switcher serves vendored ecosystem.json (mordecai entry, canonical `agriculture.heterodata.org`); footer dual anchors via kit partial. Hub reciprocity completes at TRIO1. |
| D10 Theme | PASS | `--ark-*` tokens in theme.css; kit light/dark toggle. |
| D11 Charts | PASS | Server-side Plotly via kit template; grouped-mode traces capped at 12 with on-chart note (honest rendering of many-entity series). |
| D12 Rendering | PASS | No literal markdown in 15 rendered pages (grep = 0); telemetry beacon present. |
| **D13 CDF** HARD | **PASS 7/7** | `check_cdf.py --mode tree` over `_render_d13/`: a triad PASS, b offset 0.192, c 15/15 action-footer, d llms.txt present, e bundle label == TOTAL (13,792,221 B — post-scrub rebuilt zip, manifest reconciled), f no JSON offerings, g advisory INFO only. |

**Post-gate fixes applied during MS4** (tree changes after MS3, all re-verified): ported
`tools/render_static.py` (fixed `categories()` dict handling); package text-artifact internal-path
scrub (`Technical/AnuData/*` → basenames) across WEB_MANIFEST/llms/PROVENANCE/series_registry copy
+ builder defaults; data+code zips rebuilt (13,792,221 / 21,106 B); manifest bytes + 3 sha256
checksums recomputed; serve-boundary sanitizer retained as defense-in-depth; both site suites
re-passed after the fix (95/99).

**Carry-forward**: D7 conditional closes at TRIO2; D9 reciprocity + D13 urls-mode re-run at TRIO1
post-route. Package-builder upstream note: llms/known-gap reasons should emit basename paths
natively (patched post-hoc here; MS2 builder patched on disk for future runs).
