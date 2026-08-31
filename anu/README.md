# Mordecai — Anu Replication Package

Self-contained replication layer for the data behind the Mordecai agricultural
commodity site: US crop yields and prices, global commodity price series, farm
income, subsidies, and agricultural trade — all from public sources (USDA NASS
QuickStats, FAO FAOSTAT, USDA ERS, World Bank Pink Sheet, IMF PCPS, UN
Comtrade, OpenSubsidies.org).

## Layout

```
anu/
  series_registry.json   the data contract: 80 registered series
                         (65 shipped / verified + 15 documented known gaps)
  scripts/               12 loaders (L##), 6 processors (P##), 6 validators (V##)
  dpr/                   12 Data Provenance Records (per source)
  data/                  produced by the scripts (gitignored)
    raw/                 raw public-source downloads / API caches
    processed/           constructed panels
    final/               reserved for validated final output
  requirements.txt       minimal Python dependencies
  Makefile               `make all` runs load -> process -> validate
```

## Series coverage

`series_registry.json` registers all 80 series with per-series source, units,
coverage, construction chain, and a `quality` block:

- **65 verified** — measured from source files; shipped on the site
  (corn/soybeans/wheat/cotton/rice/hay yields since 1866, NASS production and
  prices, FAO global production and trade since 1961, ERS farm income since
  1910 and TFP since 1948, World Bank commodity prices since 1960, EWG subsidy
  totals 2017-2025, UN Comtrade ag trade 2000-2024)
- **15 known_issues** — documented blockers, never filled with substitutes:
  11 `publish:true` measured blockers (e.g. no all-crops national yield in the
  NASS extract; ERS food-CPI extract carries percent changes only; EU-27
  reporter absent from the Comtrade panel) and 4 `publish:false` (IMF PCPS
  unreachable at load time; FAS GATS loader key-gated and not run). Every gap
  carries its reason in `quality.notes`.

## Reproduce

See `scripts/README.md` for the full run order and API-key notes. Quick start:

```bash
pip install -r anu/requirements.txt
export NASS_API_KEY=...        # free: https://quickstats.nass.usda.gov/api
make -C anu all                # load -> process -> validate
```

Key-free lanes: FAO bulk, ERS direct media links, World Bank Pink Sheet,
OpenSubsidies, ERS FATUS. Key-gated lanes: USDA NASS (`NASS_API_KEY`), UN
Comtrade (`COMTRADE_PRIMARY_KEY`), FAS GATS.

## Provenance

Every source has a DPR under `dpr/` (access dates, URLs, transformations,
known issues). The site-facing per-series provenance (including the per-series
value transforms applied at packaging time) is published with the site data
package as `PROVENANCE.csv`.

## Notable fix

The World Bank Pink Sheet loader (`L09_wb_commodity.py`) originally parsed the
monthly column `"1960M01"` with `month = int(s[4:6])` — `"M0"`, never a digit —
so every month silently collapsed to January. Found and worked around during
the web-package build; this package ships the corrected parser
(year = `s[:4]`, month = `s[5:7]`), and `V06` asserts the monthly panel spans
more than one distinct month per year so the defect cannot regress.

*Package generated 2026-08-31.*
