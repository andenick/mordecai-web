#!/usr/bin/env python3
"""
L03_fao_faostat.py -- Download global agricultural production data from FAO FAOSTAT.

Fetches crop production (QCL dataset) for priority commodities and countries,
including regional aggregates. Tries three methods in order:
  Option A -- faostat Python package with JWT token (pip install faostat)
  Option B -- Direct JWT Bearer token to FAOSTAT API v1
  Option C -- Bulk ZIP download from fenixservices.fao.org

Element codes:  5312 = Area harvested (ha), 5510 = Production (tonnes),
                5419 = Yield (hg/ha; divide by 10000 for t/ha)

Caches raw responses / extracted CSVs in data/raw/fao/.
Outputs fao_crop_production.csv to data/processed/.

Filepath Safety: pathlib.Path throughout.  Forward slashes.  No backslash strings.
"""

from __future__ import annotations

import io
import json
import struct
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

# ===========================================================================
# Paths (ALL pathlib -- Filepath Safety Rule)
# ===========================================================================
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "fao"
PROCESSED_DIR = ROOT / "data" / "processed"

DATA_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

# ===========================================================================
# Auth / API configuration
# ===========================================================================

# JWT Bearer token (valid ~60 min from issuance; may be expired)
JWT_TOKEN = (
    "eyJraWQiOiJVSFE2dmwrekFTaGRpSGpsOFFSK0d2ZW13RWIzSjZNdytYNTRURXZtNUNJPSIsImFsZyI6IlJTMjU2In0."
    "eyJzdWIiOiI2MmQ1YjQ5NC1mMDIxLTcwMzItYzkxYS1jZThiNzRlOTM3ZWUiLCJpc3MiOiJodHRwczovL2NvZ25pdG8taW"
    "RwLmV1LXdlc3QtMS5hbWF6b25hd3MuY29tL2V1LXdlc3QtMV9iTkVMTk9DMnYiLCJ2ZXJzaW9uIjoyLCJjbGllbnRfaWQi"
    "OiIyY3NsdHNpZ2FvODVpdmhwNm9qcDFhaWM3byIsIm9yaWdpbl9qdGkiOiJiMWUxZjQ5ZC1mM2ZjLTQ0N2UtOTI3Ni01M2"
    "JiMDhjOTI2ZjkiLCJldmVudF9pZCI6ImUwNzk4Yzk5LTg3NTYtNDZkZi1hYjE4LWY0NWRhMzNiMzhiNCIsInRva2VuX3Vz"
    "ZSI6ImFjY2VzcyIsInNjb3BlIjoiYXdzLmNvZ25pdG8uc2lnbmluLnVzZXIuYWRtaW4gcGhvbmUgb3BlbmlkIHByb2ZpbG"
    "UgZW1haWwiLCJhdXRoX3RpbWUiOjE3ODMzOTE0NzcsImV4cCI6MTc4MzM5NTA3NywiaWF0IjoxNzgzMzkxNDc3LCJqdGki"
    "OiJiN2ZlNzk3Ni0wOTRhLTQwYmYtYWU1OS0wZTcwNGIzOWZiZDAiLCJ1c2VybmFtZSI6ImFuZGVuaWNrIn0."
    "RZWW3Ng4YX_OQya1Qdpm2J2N_z9hd__dPwf5oUU3s8Lg2-J7bTwS5iIGkoW8JxRD6WL-anmGRUwYK6JzabZdboh_pzPjE"
    "HeuFKpO23N1tw7fZfMuX9LWgQmksqPgw62oXkey8RGlwj-WLnl9wOsRmDekHAgcP2CglPty8442Lkbabr_uCnB_iE4WLu"
    "6MCJzOWwKkFRrx32R4ScFWsyExD22rqf3RWMRlzxRKl-OUm576uetfj6rGnMazNOoFFkFn9Jk4hpQUTd2kWeI13z74KV"
    "GT5HCmStdLL12RYvyD6dJrYFEbYjCRY_FRmCHlUuExTVOA37AizO0x6qNvUbetvA"
)

FAOSTAT_API = "https://faostatservices.fao.org/api/v1/en/data/QCL"
BULK_ZIP_URL = "https://fenixservices.fao.org/faostat/static/bulkdownloads/FAOSTAT.zip"
BULK_CSV_FILENAME = "Production_Crops_Livestock_E_All_Data_NOFLAG.csv"

# ===========================================================================
# Priority commodities  (FAO item names used in API / bulk CSV)
# ===========================================================================
COMMODITIES = [
    "Maize (corn)",      # FAO item name for corn / maize
    "Wheat",
    "Rice, paddy",
    "Soybeans",
    "Seed cotton",       # primary form in FAOSTAT
    "Barley",
    "Oats",
    "Sorghum",
    "Millet",
    "Potatoes",
    "Cassava, fresh",
    "Sweet potatoes",
    "Sugar cane",
    "Sugar beet",
]

# Alternate names to try if primary name returns empty
ALT_NAMES: dict[str, list[str]] = {
    "Seed cotton": ["Cotton lint", "Cottonseed"],
    "Maize (corn)": ["Maize"],
    "Rice, paddy": ["Rice"],
    "Cassava, fresh": ["Cassava"],
}

# ===========================================================================
# Priority countries + regional aggregates
# ===========================================================================
COUNTRIES: list[str] = [
    # Major producers
    "United States of America",
    "Brazil",
    "China",
    "India",
    "Argentina",
    "Canada",
    "Australia",
    "Russian Federation",
    "Ukraine",
    "France",
    "Germany",
    "Indonesia",
    "Thailand",
    "Viet Nam",
    "Nigeria",
    "Ethiopia",
    "South Africa",
    # Regional aggregates
    "World",
    "Africa",
    "Asia",
    "Europe",
    "Americas",
]

# ===========================================================================
# Element codes
# ===========================================================================
ELEMENTS: dict[str, int] = {
    "area_harvested_ha": 5312,
    "production_tonnes": 5510,
    "yield_hg_ha": 5419,
}


# ======================================================================
# Option A -- faostat Python package with JWT
# ======================================================================

def try_faostat_package() -> tuple[pd.DataFrame | None, str]:
    """Try the faostat Python package (pip install faostat) with JWT auth."""
    print("\n" + "=" * 60)
    print("Option A: faostat Python package")
    print("=" * 60)

    try:
        import faostat
        faostat.set_requests_args(token=JWT_TOKEN)
        print("  [OK] faostat package imported, JWT token set")
    except ImportError:
        print("  [FAIL] faostat NOT installed -- try: pip install faostat")
        return None, "import_failed"

    # PREFLIGHT: single cheap query to verify token is still valid
    print("  Preflight: testing token with QCL/World/Wheat/2023 ...")
    try:
        data = faostat.get_data_df(
            "QCL",
            pars={"area": "5000", "item": "Wheat",
                  "element": "5510", "year": "2023"},
        )
        if data is not None and not data.empty:
            print(f"  [OK] Preflight: {len(data)} rows. Token valid.")
        else:
            print("  [WARN] Preflight returned empty -- token likely expired")
            return None, "jwt_token_expired"
    except Exception as exc:
        err = str(exc)[:200]
        code_check = "401" in err or "403" in err or "Unauthorized" in err \
                     or "Forbidden" in err
        if code_check:
            print(f"  [FAIL] Auth error -- token expired. Skipping to next option.")
            return None, "jwt_token_expired"
        print(f"  [WARN] Preflight error: {err} -- continuing anyway")

    frames: list[pd.DataFrame] = []

    for commodity in COMMODITIES:
        for element_name, element_code in ELEMENTS.items():
            success = False
            names_to_try = [commodity] + ALT_NAMES.get(commodity, [])
            for name in names_to_try:
                try:
                    data = faostat.get_data_df(
                        "QCL",
                        pars={
                            "area": "5000",
                            "item": name,
                            "element": str(element_code),
                            "year": "2023",
                        },
                    )
                    if data is not None and not data.empty:
                        print(f"  [OK] {commodity} / {element_name}"
                              f" -> {len(data)} rows" +
                              (f" (via '{name}')" if name != commodity else ""))
                        data["commodity"] = commodity
                        data["element"] = element_name
                        frames.append(data)
                        success = True
                        break
                except Exception as exc:
                    if "401" in str(exc) or "Unauthorized" in str(exc):
                        print("  [FAIL] 401 mid-run -- token expired")
                        return (pd.concat(frames, ignore_index=True),
                                "faostat_partial")
                    continue

            if not success:
                print(f"  [FAIL] {commodity} / {element_name} -> no data")
            time.sleep(0.3)

    cache_path = DATA_DIR / "faostat_package_result.csv"
    if frames:
        combined = pd.concat(frames, ignore_index=True)
        combined.to_csv(cache_path, index=False)
        print(f"\n  Cached {len(combined)} rows -> {cache_path.name}")
        return combined, "faostat_package"
    print("\n  No data obtained via faostat package")
    return None, "faostat_package_empty"


# ======================================================================
# Option B -- Direct JWT Bearer token
# ======================================================================

def try_jwt_api() -> tuple[pd.DataFrame | None, str]:
    """Try direct FAOSTAT API v1 calls with JWT Bearer token."""
    print("\n" + "=" * 60)
    print("Option B: Direct JWT Bearer token")
    print("=" * 60)

    headers = {"Authorization": f"Bearer {JWT_TOKEN}"}
    frames: list[pd.DataFrame] = []
    all_raw: list[dict] = []

    for commodity in COMMODITIES:
        for element_name, element_code in ELEMENTS.items():
            # Try primary name, then alternates
            names_to_try = [commodity] + ALT_NAMES.get(commodity, [])
            success = False

            for name in names_to_try:
                params = {
                    "area_cs": "FAO",
                    "item": name,
                    "element": element_code,
                    "year": 2023,
                }
                try:
                    resp = requests.get(
                        FAOSTAT_API, params=params, headers=headers, timeout=60,
                    )
                    if resp.status_code == 401:
                        print(f"  [FAIL] {commodity} / {element_name}"
                              f" -> 401 Unauthorized (token expired),"
                              f" abandoning Option B")
                        if frames:
                            combined = pd.concat(frames, ignore_index=True)
                            return combined, "jwt_partial"
                        return None, "jwt_token_expired"

                    resp.raise_for_status()
                    data = resp.json()
                    all_raw.append({
                        "commodity": commodity, "element": element_name,
                        "item_requested": name, "response": data,
                    })

                    records = data.get("data", [])
                    if records:
                        df = pd.DataFrame(records)
                        df["commodity"] = commodity
                        df["element"] = element_name
                        frames.append(df)
                        print(f"  [OK] {commodity} / {element_name}"
                              f" -> {len(records)} records"
                              + (f" (via '{name}')" if name != commodity else ""))
                        success = True
                        break
                except requests.exceptions.HTTPError as exc:
                    # Non-401 error -- try next name
                    if resp.status_code != 401:
                        continue
                except requests.exceptions.RequestException:
                    continue

            if not success:
                print(f"  [FAIL] {commodity} / {element_name} -> no data")
            time.sleep(0.3)

    # Cache raw API responses
    raw_path = DATA_DIR / "faostat_jwt_raw.json"
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(all_raw, f, ensure_ascii=False, indent=2)
    print(f"  Cached raw responses -> {raw_path.name}")

    if frames:
        combined = pd.concat(frames, ignore_index=True)
        cache_path = DATA_DIR / "faostat_jwt_result.csv"
        combined.to_csv(cache_path, index=False)
        print(f"  Cached {len(combined)} rows -> {cache_path.name}")
        return combined, "jwt_api"

    print("  No data obtained via JWT API")
    return None, "jwt_empty"


# ======================================================================
# Option C -- Bulk ZIP download
# ======================================================================

def try_bulk_zip() -> tuple[pd.DataFrame | None, str]:
    """Download FAOSTAT bulk ZIP and extract crop production CSV.

    The FAOSTAT bulk download is a concatenated ZIP: an outer ZIP containing
    per-dataset inner ZIPs.  We extract the Production_Crops_Livestock inner
    ZIP and then the NOFLAG CSV inside it.
    """
    print("\n" + "=" * 60)
    print("Option C: Bulk ZIP download")
    print("=" * 60)

    outer_zip_path = DATA_DIR / "FAOSTAT.zip"

    # --- Download outer ZIP if not cached or incomplete ---
    if outer_zip_path.exists():
        size_mb = outer_zip_path.stat().st_size / (1024 ** 2)
        print(f"  Found cached ZIP: {size_mb:.1f} MB")
    else:
        print(f"  Downloading {BULK_ZIP_URL} ...")
        try:
            resp = requests.get(BULK_ZIP_URL, timeout=300, stream=True)
            resp.raise_for_status()
        except requests.exceptions.RequestException as exc:
            print(f"  [FAIL] Download failed: {exc}")
            return None, "bulk_download_failed"

        total_size = int(resp.headers.get("content-length", 0))
        with open(outer_zip_path, "wb") as f:
            downloaded = 0
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                f.write(chunk)
                downloaded += len(chunk)
                if total_size:
                    pct = downloaded / total_size * 100
                    mb_done = downloaded / (1024 ** 2)
                    mb_total = total_size / (1024 ** 2)
                    print(f"\r  Progress: {mb_done:.1f} MB / {mb_total:.1f} MB"
                          f" ({pct:.0f}%)", end="", flush=True)
        size_mb = outer_zip_path.stat().st_size / (1024 ** 2)
        print(f"\n  [OK] Downloaded {size_mb:.1f} MB")

    # --- Read outer ZIP (find valid EOCD — handle concatenated / corrupt ZIPs) ---
    print("  Reading outer ZIP ...")
    try:
        with open(outer_zip_path, "rb") as f:
            f.seek(0, 2)
            file_size = f.tell()
            # Scan last 2 MB for EOCD records; validate CD signature
            scan_size = min(2 * 1024 * 1024, file_size)
            f.seek(file_size - scan_size)
            tail = f.read(scan_size)

            found_valid = False
            for i in range(len(tail) - 22, -1, -1):
                if tail[i:i + 4] != b"PK\x05\x06":
                    continue
                eocd = tail[i:i + 22]
                _, _, _, _, _, cd_size, cd_offset, comment_len = \
                    struct.unpack("<4sHHHHIIH", eocd)
                # Verify CD signature at reported offset
                if cd_offset + 4 <= file_size:
                    f.seek(cd_offset)
                    cd_sig = f.read(4)
                    if cd_sig == b"PK\x01\x02":
                        eocd_offset = file_size - scan_size + i
                        first_zip_end = eocd_offset + 22 + comment_len
                        f.seek(0)
                        first_zip_data = f.read(first_zip_end)
                        found_valid = True
                        print(f"  Found valid EOCD at {eocd_offset:,}"
                              f" ({len(first_zip_data):,} bytes)")
                        break

            if not found_valid:
                print("  [WARN] No valid EOCD found -- trying whole file")
                f.seek(0)
                first_zip_data = f.read()
    except Exception as exc:
        print(f"  [FAIL] Read error: {exc}")
        return None, "bulk_read_failed"

    # --- Extract inner ZIP ---
    try:
        z_outer = zipfile.ZipFile(io.BytesIO(first_zip_data))
    except zipfile.BadZipFile:
        # Fallback: try reading whole file
        print("  [WARN] Concatenated ZIP detection failed — trying whole file")
        try:
            z_outer = zipfile.ZipFile(outer_zip_path)
        except zipfile.BadZipFile as exc:
            print(f"  [FAIL] Corrupted ZIP: {exc}")
            return None, "bulk_zip_corrupt"

    inner_zip_name = "Production_Crops_Livestock_E_All_Data_(Normalized).zip"
    if inner_zip_name not in z_outer.namelist():
        print(f"  [FAIL] Inner ZIP '{inner_zip_name}' not found in archive")
        print(f"  Available: {z_outer.namelist()[:5]} ...")
        return None, "bulk_inner_zip_missing"

    print(f"  Extracting inner ZIP: {inner_zip_name}")
    inner_data = z_outer.read(inner_zip_name)
    inner_cache = DATA_DIR / inner_zip_name
    with open(inner_cache, "wb") as f:
        f.write(inner_data)
    print(f"  [OK] Cached inner ZIP -> {inner_cache.name} ({len(inner_data):,} bytes)")

    # --- Extract CSV from inner ZIP ---
    z_inner = zipfile.ZipFile(io.BytesIO(inner_data))
    csv_name = "Production_Crops_Livestock_E_All_Data_(Normalized).csv"
    if csv_name not in z_inner.namelist():
        print(f"  [FAIL] CSV '{csv_name}' not found. Names: {z_inner.namelist()}")
        return None, "bulk_csv_not_found"

    print(f"  Loading CSV: {csv_name} ...")
    with z_inner.open(csv_name) as f:
        raw_csv = f.read()
    csv_cache = DATA_DIR / "Production_Crops_Livestock_E_All_Data_NOFLAG.csv"
    with open(csv_cache, "wb") as f:
        f.write(raw_csv)
    print(f"  [OK] Cached CSV -> {csv_cache.name} ({len(raw_csv):,} bytes)")

    # --- Load and filter ---
    print(f"  Loading DataFrame ({len(raw_csv) / (1024**2):.0f} MB)...")
    df = pd.read_csv(io.BytesIO(raw_csv), encoding="latin-1", low_memory=False)
    print(f"  Full CSV: {len(df):,} rows x {len(df.columns)} cols")

    df_filt = _filter_bulk_csv(df)
    return df_filt, "bulk_zip"


def _filter_bulk_csv(df: pd.DataFrame) -> pd.DataFrame:
    """Filter the full FAOSTAT bulk CSV to priority commodities and countries."""
    # Exact item names in the FAOSTAT bulk CSV
    TARGET_ITEMS = [
        "Maize", "Wheat", "Rice, paddy", "Soybeans",
        "Cotton lint", "Cottonseed",
        "Barley", "Oats", "Sorghum", "Millet",
        "Potatoes", "Cassava", "Sweet potatoes",
        "Sugar cane", "Sugar beet",
    ]
    # Exact area names in the FAOSTAT bulk CSV
    TARGET_AREAS = [
        "United States of America", "Brazil", "China", "India", "Argentina",
        "Canada", "Australia", "Russian Federation", "Ukraine", "France",
        "Germany", "Indonesia", "Thailand", "Viet Nam", "Nigeria",
        "Ethiopia", "South Africa",
        "World", "Africa", "Asia", "Europe", "Americas",
    ]
    TARGET_ELEMENTS = ["Area harvested", "Yield", "Production"]

    area_col = "Area" if "Area" in df.columns else None
    item_col = "Item" if "Item" in df.columns else None
    element_col = "Element" if "Element" in df.columns else None

    if area_col is None or item_col is None:
        print(f"  [FAIL] Missing key columns: {list(df.columns)}")
        return pd.DataFrame()

    mask = (
        df[item_col].isin(TARGET_ITEMS)
        & df[area_col].isin(TARGET_AREAS)
        & df[element_col].isin(TARGET_ELEMENTS)
    )
    df_filt = df[mask].copy()
    print(f"  Filtered: {len(df_filt):,} rows (from {len(df):,})")

    # Standardize columns
    df_out = df_filt[["Area", "Item", "Element", "Year", "Unit", "Value"]].copy()
    df_out.columns = ["country", "item", "element", "year", "unit", "value"]
    df_out["value"] = pd.to_numeric(df_out["value"], errors="coerce")
    df_out["year"] = pd.to_numeric(df_out["year"], errors="coerce")

    # Normalize element names
    elem_map = {
        "Area harvested": "area_harvested_ha",
        "Yield": "yield_hg_ha",
        "Production": "production_tonnes",
    }
    df_out["element"] = df_out["element"].map(elem_map)

    return df_out


# ======================================================================
# Main
# ======================================================================

def main() -> int:
    print("=" * 70)
    print("L03_fao_faostat -- FAO FAOSTAT Crop Production Data Download")
    print(f"Start: {datetime.now().isoformat()}")
    print(f"Commodities: {len(COMMODITIES)}  |  Countries: {len(COUNTRIES)}")
    print(f"Elements: {len(ELEMENTS)}  |  Cache: {DATA_DIR}")
    print("=" * 70)

    result: pd.DataFrame | None = None
    method: str = "none"

    # --- Option A: faostat package ---
    result, method = try_faostat_package()
    if result is not None and not result.empty:
        print("\n[OK] Option A succeeded -- using faostat package result")
        return _finalize(result, method)

    # --- Option B: JWT Bearer token ---
    if method == "jwt_token_expired":
        print("\nOption A: JWT token expired -- skipping Option B,"
              " going to Option C ...")
    else:
        print("\nOption A failed or empty -- falling back to Option B ...")
        result, method = try_jwt_api()
        if result is not None and not result.empty:
            print("\n[OK] Option B succeeded -- using JWT API result")
            return _finalize(result, method)

    # --- Option C: Bulk ZIP ---
    if method == "jwt_token_expired":
        print("\nJWT token expired -- falling back to Option C (bulk ZIP) ...")
    else:
        print("\nOption B failed -- falling back to Option C (bulk ZIP) ...")

    result, method = try_bulk_zip()
    if result is not None and not result.empty:
        print("\n[OK] Option C succeeded -- using bulk ZIP result")
        return _finalize(result, method)

    # --- All failed ---
    print("\n" + "=" * 60)
    print("ALL AUTH METHODS FAILED")
    print("=" * 60)
    print("  Option A: faostat package -- not installed, auth failed, or empty")
    print("  Option B: JWT token -- expired or returned no data")
    print("  Option C: Bulk ZIP -- download/extraction failed or empty")
    print("\nNext steps:")
    print("  1. Refresh JWT token at https://www.fao.org/faostat/en/#data/QCL")
    print(f"  2. Manually download {BULK_ZIP_URL}")
    return 1


def _finalize(df: pd.DataFrame, method: str) -> int:
    """Write final output and print summary."""
    # Cache intermediate
    cache_path = DATA_DIR / f"fao_crop_production_{method}.csv"
    df.to_csv(cache_path, index=False)

    # Final output
    output_path = PROCESSED_DIR / "fao_crop_production.csv"
    df.to_csv(output_path, index=False)

    # Summary
    print("\n" + "=" * 70)
    print("DOWNLOAD COMPLETE")
    print("=" * 70)
    print(f"  Auth method:    {method}")
    print(f"  Record count:   {len(df):,}")

    n_countries = df["country"].nunique() if "country" in df.columns else 0
    n_items = df["item"].nunique() if "item" in df.columns else 0
    n_elements = df["element"].nunique() if "element" in df.columns else 0

    print(f"  Countries:      {n_countries}")
    print(f"  Commodities:    {n_items}")
    print(f"  Elements:       {n_elements}")

    if "country" in df.columns:
        countries = sorted(df["country"].dropna().unique())
        print(f"  Country list:   {', '.join(countries[:10])}" +
              (f" ... ({len(countries)} total)" if len(countries) > 10 else ""))

    if "item" in df.columns:
        items = sorted(df["item"].dropna().unique())
        print(f"  Item list:      {', '.join(items[:10])}" +
              (f" ... ({len(items)} total)" if len(items) > 10 else ""))

    if "element" in df.columns:
        elements = sorted(df["element"].dropna().unique())
        print(f"  Element list:   {', '.join(elements[:5])}" +
              (f" ... ({len(elements)} total)" if len(elements) > 5 else ""))

    if "year" in df.columns:
        yr = df["year"].dropna()
        if not yr.empty:
            print(f"  Year range:     {int(yr.min())} - {int(yr.max())}")

    size_mb = output_path.stat().st_size / (1024 ** 2)
    print(f"  Output:         {output_path}")
    print(f"  Size:           {size_mb:.2f} MB")
    print(f"\nEnd: {datetime.now().isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())