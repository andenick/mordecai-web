# Mordecai-web — source for agriculture.heterodata.org (agriculture.heterodata.org)

Source for **[agriculture.heterodata.org (agriculture.heterodata.org)](https://agriculture.heterodata.org)** — the agriculture site: five-crop price cycles and long-run commodity series. FastAPI app + Dockerfile + compose; the generated data
package mounts read-only (never ETL on the host). Health endpoint is **count-bearing** — a bare
200 proves nothing; `/healthz` reports mount state + series counts and 503s when the package is
missing.

## Setup

Run everything from the folder you cloned.

1. Install the dependencies: `pip install -r app/requirements.txt`
2. Copy `.env.example` to `.env`. `MORDECAI_DATA_DIR` points at the generated web data package
   (`Mordecai_Web_v1.0.0`, from the site's downloads page); it is needed to run the site and the
   data-facing tests, not for the structure tests.
3. Check the setup: `python scripts/check_setup.py` prints `OK` or `MISSING <name>: <how to fix>` for each
   variable and exits 1 if a required one is missing.

Host-side paths are resolved in one module, `paths.py` (command line, environment variable, `.env`,
`portable_paths.toml`, then a default inside the repository).

## Run locally

```
# data package from the site's downloads page -> ./data/Mordecai_Web_v1.0.0
echo 'MORDECAI_DATA_DIR=$PWD/data/Mordecai_Web_v1.0.0' > .env
docker compose up -d --build
curl localhost:8102/healthz   # expect: package=mounted series=... (counts, not just 200)
```

Tests: `python -m pytest tests/ -q` (no data mount needed for the structure suite).

License: MIT. See LICENSE. Citation: CITATION.cff.

## Anu replication package

The [`anu/`](anu/) directory contains a complete data-replication package:
`series_registry.json` (the canonical data contract), fetch/process/validate scripts,
and Data Provenance Records. See [`anu/README.md`](anu/README.md) to reproduce the data.
