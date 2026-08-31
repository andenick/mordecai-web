"""
L13_fas_gats.py
Source: USDA ERS Foreign Agricultural Trade (FATUS) — fallback for FAS GATS API
Note: FAS GATS API access is key-gated; this loader uses the key-free ERS FATUS
      bulk downloads instead (US agricultural trade by commodity and partner).
DPR: DPRs/DPR_13_FATUS.md
Cache: data/raw/fas/
"""

import requests
import pandas as pd
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
CACHE_DIR = BASE / "data" / "raw" / "fas"

# ERS FATUS data products — bulk CSVs
# These are US agricultural trade by commodity and country
FATUS_URLS = {
    "exports_value": "https://www.ers.usda.gov/webdocs/DataFiles/53106/FAU_Export_Values.csv",
    "exports_volume": "https://www.ers.usda.gov/webdocs/DataFiles/53106/FAU_Export_Volumes.csv",
    "imports_value": "https://www.ers.usda.gov/webdocs/DataFiles/53106/FAU_Import_Values.csv",
    "imports_volume": "https://www.ers.usda.gov/webdocs/DataFiles/53106/FAU_Import_Volumes.csv",
}


def download_fatus(name, url):
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    csv_path = CACHE_DIR / f"fatus_{name}_{datetime.now():%Y%m%d}.csv"
    csv_path.write_bytes(resp.content)
    try:
        df = pd.read_csv(csv_path, encoding="utf-8")
    except UnicodeDecodeError:
        df = pd.read_csv(csv_path, encoding="latin-1")
    return df, csv_path


def main():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    results = {}
    total = 0
    
    print(f"=== L13: ERS FATUS Agricultural Trade ===\nCache: {CACHE_DIR}\n")
    
    for name, url in FATUS_URLS.items():
        try:
            df, path = download_fatus(name, url)
            results[name] = {"status": "ok", "records": len(df), "columns": list(df.columns)}
            total += len(df)
            print(f"  {name}: {len(df)} records, {len(df.columns)} columns")
        except Exception as e:
            results[name] = {"status": "fail", "error": str(e)}
            print(f"  {name}: FAILED - {e}")
    
    ok = sum(1 for r in results.values() if r["status"] == "ok")
    print(f"\nDone: {ok}/{len(FATUS_URLS)} files, {total} total records")
    
    if ok > 0:
        # Show sample
        for name, info in results.items():
            if info["status"] == "ok":
                print(f"\n{name} columns: {', '.join(info['columns'][:10])}")
                break
    return results


if __name__ == "__main__":
    main()