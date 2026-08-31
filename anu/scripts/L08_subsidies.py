"""
L08_subsidies.py
Source: OpenSubsidies.org — aggregated USDA farm subsidy data (2017-2025)
DPR: DPRs/DPR_08_USDA_Subsidies.md
Cache: data/raw/subsidies/

Downloads USDA farm subsidy summary JSON files from OpenSubsidies.org/data/.
Pre-aggregated summaries for H4 (concentration), H8 (program mix), A18 (policy evolution).
"""

import json
import requests
import pandas as pd
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent  # anu/ package root
CACHE_DIR = BASE / "data" / "raw" / "subsidies"

ENDPOINTS = {
    "yearly": "https://www.opensubsidies.org/data/yearly.json",
    "state_yearly": "https://www.opensubsidies.org/data/state-yearly.json",
    "states": "https://www.opensubsidies.org/data/states.json",
    "counties": "https://www.opensubsidies.org/data/counties.json",
    "county_index": "https://www.opensubsidies.org/data/county-index.json",
    "programs": "https://www.opensubsidies.org/data/programs.json",
    "program_yearly": "https://www.opensubsidies.org/data/program-yearly.json",
    "top_recipients": "https://www.opensubsidies.org/data/top-recipients.json",
    "stats": "https://www.opensubsidies.org/data/stats.json",
}


def download_json(name, url):
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    with open(CACHE_DIR / f"{name}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    if isinstance(data, list):
        df = pd.DataFrame(data)
    elif isinstance(data, dict):
        arr_key = next((k for k in ["data", "results", "records"] if k in data), None)
        df = pd.DataFrame(data[arr_key]) if arr_key else pd.DataFrame([data])
    else:
        df = pd.DataFrame()

    if not df.empty:
        df.to_csv(CACHE_DIR / f"{name}.csv", index=False)
    return df, len(df)


def main():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {}
    total = 0

    print(f"=== L08: OpenSubsidies.org ===\nCache: {CACHE_DIR}\n")

    for name, url in ENDPOINTS.items():
        try:
            df, count = download_json(name, url)
            results[name] = {"status": "ok", "records": count}
            total += count
            print(f"  {name}: {count} records")
        except Exception as e:
            results[name] = {"status": "fail", "error": str(e)}
            print(f"  {name}: FAILED - {e}")

    ok = sum(1 for r in results.values() if r["status"] == "ok")
    print(f"\nDone: {ok}/{len(ENDPOINTS)} endpoints, {total} total records")
    pd.DataFrame([{"endpoint": k, **v} for k, v in results.items()]).to_csv(
        CACHE_DIR / f"download_log_{ts}.csv", index=False)
    return results


if __name__ == "__main__":
    main()
