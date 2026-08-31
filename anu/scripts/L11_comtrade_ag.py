#!/usr/bin/env python3
"""
L11 — UN Comtrade Agricultural Bilateral Trade

Source:     UN Comtrade (comtradeapi.un.org)
API:        data/v1/get/C/A/HS (new API, subscription-key auth)
Legacy:     comtrade.un.org/api/get — DEPRECATED (returns 403 as of 2026-07)

Fetches bilateral agricultural trade for 13 major agricultural traders,
2000-2024, annual frequency.

Commodity:  HS chapters 01-24 (agricultural products).
            NOTE: 'AG2' in the NEW API does NOT mean agricultural products —
            it returns all HS chapters (01-99). The correct approach is to
            list individual HS chapter codes: 01,02,...,24.

Free-tier limits (500 calls/day, 100K records/call):
  → 2-year batches: 13 reporters × 13 batches = 169 calls ✅
  → Each batch ≈ 10-12K records, well under 100K limit

Key:        From .env or hardcoded task-spec keys
Cache:      data/raw/comtrade/comtrade_raw_{reporter}_{yearStart}_{yearEnd}.json
Output:     data/raw/comtrade/comtrade_ag_trade.csv
DPR:        DPRs/DPR_11_comtrade_ag.md  (to be written by anu-ingestion)
SID Range:  D900-D949

Required packages: requests, pandas
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# API keys — try .env first, fall back to task-spec keys
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    if _env_path.exists():
        load_dotenv(_env_path)
except Exception:
    pass

import os
COMTRADE_PRIMARY_KEY = os.getenv("COMTRADE_PRIMARY_KEY", "")
COMTRADE_SECONDARY_KEY = os.getenv("COMTRADE_SECONDARY_KEY", "")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NEW_API_BASE = "https://comtradeapi.un.org/data/v1/get/C/A/HS"

# Agricultural HS chapters: 01-24 (animals, plants, foodstuffs)
HS_AG_CHAPTERS = [f"{i:02d}" for i in range(1, 25)]
COMMODITY_CODES = ",".join(HS_AG_CHAPTERS)  # "01,02,03,...,24"
FLOW_CODES = "M,X"  # Imports + Exports

# Major agricultural reporters (UN M49 codes → ISO3)
REPORTERS: dict[str, str] = {
    "842": "USA",
    "076": "Brazil",
    "156": "China",
    "699": "India",
    "032": "Argentina",
    "124": "Canada",
    "036": "Australia",
    "643": "Russia",
    "251": "France",
    "276": "Germany",
    "360": "Indonesia",
    "764": "Thailand",
    "704": "Vietnam",
}

# Years: 2000-2024 in 2-year batches for efficiency
YEAR_BATCHES: list[tuple[int, int]] = [
    (2000, 2001), (2002, 2003), (2004, 2005), (2006, 2007),
    (2008, 2009), (2010, 2011), (2012, 2013), (2014, 2015),
    (2016, 2017), (2018, 2019), (2020, 2021), (2022, 2023),
    (2024, 2024),  # final batch is a single year
]

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent  # anu/ package root
CACHE_DIR = PROJECT_ROOT / "data" / "raw" / "comtrade"
OUTPUT_CSV = CACHE_DIR / "comtrade_ag_trade.csv"

REQUEST_TIMEOUT = 90   # seconds
RETRY_DELAY = 2
CALL_DELAY = 0.5       # be polite to API


# ---------------------------------------------------------------------------
# API call
# ---------------------------------------------------------------------------

def _fetch_batch(
    session: requests.Session,
    reporter_code: str,
    year_start: int,
    year_end: int,
    api_key: str,
) -> dict | None:
    """
    Fetch agricultural trade for one reporter in a year range, both M and X flows.

    Returns parsed JSON dict, or None on failure.
    """
    if year_start == year_end:
        years_str = str(year_start)
    else:
        years_str = f"{year_start},{year_end}"

    url = (
        f"{NEW_API_BASE}"
        f"?reporterCode={reporter_code}"
        f"&period={years_str}"
        f"&cmdCode={COMMODITY_CODES}"
        f"&flowCode={FLOW_CODES}"
        f"&subscription-key={api_key}"
    )
    try:
        r = session.get(url, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        data = r.json()

        # Check for non-empty error message (empty string "error":"" is normal)
        if isinstance(data, dict) and data.get("error"):
            msg = data["error"]
            print(f"    [API ERROR] {msg}")
            return None

        return data
    except requests.exceptions.HTTPError as exc:
        print(f"    [HTTP {exc.response.status_code}] {exc.response.text[:300]}")
        return None
    except requests.exceptions.RequestException as exc:
        print(f"    [NETWORK] {exc}")
        return None
    except json.JSONDecodeError:
        print(f"    [JSON] Invalid response body")
        return None


# ---------------------------------------------------------------------------
# Parse
# ---------------------------------------------------------------------------

def _parse_response(
    raw: dict,
    reporter_code: str,
    reporter_name: str,
) -> pd.DataFrame | None:
    """
    Parse a new-API JSON response into a tidy DataFrame.

    Fields: reporterCode, partnerCode, cmdCode, flowCode, period,
            primaryValue (USD), netWgt (kg)

    NOTE: Free-tier API does not include descriptions (reporterDesc, etc.
    are null). We use our own reporter name mapping.
    """
    records = raw.get("data", [])
    if not records:
        return None

    rows = []
    for rec in records:
        try:
            flow = str(rec.get("flowCode", ""))
            rows.append({
                "reporter_code": reporter_code,
                "reporter_name": reporter_name,
                "partner_code": str(rec.get("partnerCode", "")),
                "commodity_code": str(rec.get("cmdCode", "")),
                "flow_code": flow,
                "flow_name": "Import" if flow == "M" else ("Export" if flow == "X" else flow),
                "year": int(str(rec.get("period", "0"))),
                "trade_value_usd": _safe_float(rec.get("primaryValue")),
                "net_weight_kg": _safe_float(rec.get("netWgt")),
            })
        except (ValueError, TypeError):
            continue

    if not rows:
        return None
    return pd.DataFrame(rows)


def _safe_float(value) -> float | None:
    """Convert a value to float, returning None on failure."""
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 60)
    print("L11 — UN Comtrade Agricultural Trade (HS 01-24)")
    print(f"Run:    {datetime.now().isoformat()}")
    print(f"Cache:  {CACHE_DIR}")
    print(f"Output: {OUTPUT_CSV}")
    print(f"Scope:  {len(REPORTERS)} reporters × {len(YEAR_BATCHES)} batches")
    print(f"        = {len(REPORTERS) * len(YEAR_BATCHES)} API calls (free tier: 500/day)")
    print(f"        Years: 2000-2024  |  HS: {', '.join(HS_AG_CHAPTERS[:4])}...{HS_AG_CHAPTERS[-1]}")
    print(f"        Flows: M (imports) + X (exports)")
    print("=" * 60)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mordecai-AnuData/1.0 (academic research)",
        "Accept": "application/json",
    })

    # -------------------------------------------------------------------
    # Step 1 — Probe: verify API key works
    # -------------------------------------------------------------------
    print("\n[PROBE] Testing API key with USA/2024/HS01-24...")
    probe = _fetch_batch(session, "842", 2024, 2024, COMTRADE_PRIMARY_KEY)

    api_key = COMTRADE_PRIMARY_KEY
    if probe is not None and "data" in probe:
        n = len(probe.get("data", []))
        print(f"  [OK]  {n} records returned. Key valid.")
    else:
        print("  [FAIL] Primary key failed. Trying secondary key...")
        probe2 = _fetch_batch(session, "842", 2024, 2024, COMTRADE_SECONDARY_KEY)
        if probe2 is not None and "data" in probe2:
            n = len(probe2.get("data", []))
            print(f"  [OK]  {n} records with secondary key.")
            api_key = COMTRADE_SECONDARY_KEY
        else:
            print("\n[FATAL] No working Comtrade API key.")
            print("  Set COMTRADE_PRIMARY_KEY (free registration): https://comtradedeveloper.un.org/")
            print("  Confirm network access to: comtradeapi.un.org")
            return 1

    # -------------------------------------------------------------------
    # Step 2 — Fetch all reporter × batch combinations
    # -------------------------------------------------------------------
    total_calls = len(REPORTERS) * len(YEAR_BATCHES)
    call_count = 0
    all_data: list[pd.DataFrame] = []
    success_batches = 0
    fail_batches = 0

    print(f"\n[FETCH] {len(REPORTERS)} reporters × {len(YEAR_BATCHES)} batches = {total_calls} calls")
    print(f"        HS chapters: {len(HS_AG_CHAPTERS)} (01-24)  |  Flows: {FLOW_CODES}\n")

    for rcode, rname in REPORTERS.items():
        reporter_data: list[pd.DataFrame] = []
        reporter_failures = 0

        for ys, ye in YEAR_BATCHES:
            call_count += 1

            raw = _fetch_batch(session, rcode, ys, ye, api_key)

            # Retry once on failure
            if raw is None:
                time.sleep(RETRY_DELAY)
                raw = _fetch_batch(session, rcode, ys, ye, api_key)

            if raw is None or "data" not in raw:
                reporter_failures += 1
                fail_batches += 1
                continue

            # Cache raw response
            cache_path = CACHE_DIR / f"comtrade_raw_{rcode}_{ys}_{ye}.json"
            cache_path.write_text(
                json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8"
            )

            # Parse
            df = _parse_response(raw, rcode, rname)
            if df is not None and not df.empty:
                reporter_data.append(df)
                success_batches += 1
            else:
                reporter_failures += 1
                fail_batches += 1

            # Progress every 25 calls
            if call_count % 25 == 0:
                pct = call_count / total_calls * 100
                print(f"  ... {call_count}/{total_calls} ({pct:.0f}%)  "
                      f"[{datetime.now().strftime('%H:%M:%S')}]")

            time.sleep(CALL_DELAY)

        # Summarize reporter
        if reporter_data:
            df_r = pd.concat(reporter_data, ignore_index=True)
            n = len(df_r)
            yrs_min, yrs_max = df_r["year"].min(), df_r["year"].max()
            flows = ",".join(sorted(df_r["flow_code"].unique()))
            print(f"  {rcode} {rname:15s}: {n:>8,} records, {yrs_min}-{yrs_max}, flows={flows}"
                  + (f"  [{reporter_failures} batches failed]" if reporter_failures else ""))
            all_data.append(df_r)
        else:
            print(f"  {rcode} {rname:15s}: 0 records — ALL {len(YEAR_BATCHES)} BATCHES FAILED")

    # -------------------------------------------------------------------
    # Step 3 — Assemble and write output
    # -------------------------------------------------------------------
    print(f"\n[ASSEMBLE]")
    print(f"  API calls:       {call_count}")
    print(f"  Success batches: {success_batches}")
    print(f"  Failed batches:  {fail_batches}")

    if not all_data:
        print("\n[ERROR] No data retrieved. Check API key and network.")
        return 1

    combined = pd.concat(all_data, ignore_index=True)
    combined = combined.sort_values(
        ["reporter_code", "year", "flow_code", "partner_code"]
    ).reset_index(drop=True)

    combined.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    print(f"\n  Output:          {OUTPUT_CSV}")
    print(f"  Total records:   {len(combined):,}")
    print(f"  Reporters:       {combined['reporter_code'].nunique()}")
    print(f"  Partners:        {combined['partner_code'].nunique()}")
    print(f"  Commodities:     {combined['commodity_code'].nunique()}")
    print(f"  Year range:      {combined['year'].min()} — {combined['year'].max()}")
    print(f"  Flows:           {sorted(combined['flow_code'].unique())}")

    # Per-reporter summary
    print("\n[SUMMARY] Per-reporter record counts:")
    for name, grp in combined.groupby("reporter_name"):
        imports = len(grp[grp["flow_code"] == "M"])
        exports = len(grp[grp["flow_code"] == "X"])
        total_val = grp["trade_value_usd"].sum()
        print(f"  {name:20s} {len(grp):>8,}  (M:{imports:>7,}  X:{exports:>7,})  "
              f"${total_val:>15,.0f}  {grp['year'].min()}-{grp['year'].max()}")

    # Per-year summary
    print("\n[SUMMARY] Per-year record counts (first 3 + last 3):")
    for yr in sorted(combined["year"].unique()):
        if yr <= 2002 or yr >= 2022:
            n = len(combined[combined["year"] == yr])
            reps = combined[combined["year"] == yr]["reporter_code"].nunique()
            total_v = combined[combined["year"] == yr]["trade_value_usd"].sum()
            print(f"  {yr}: {n:>8,} records  ({reps} reporters)  ${total_v:>15,.0f}")

    print(f"\n[DONE] L11 complete — {len(combined):,} records written to comtrade_ag_trade.csv.")
    return 0


if __name__ == "__main__":
    sys.exit(main())