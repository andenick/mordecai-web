"""
V03 Temporal Gaps Validation
=============================
Detects missing years and temporal gaps in time series panels.

For each panel:
- Identify year/date columns
- For each series (commodity/state/country combination), check for gaps
- Flag gaps > 3 years (census quinquennial data is intentionally sparse)
- Report series with gaps, gap years, and gap duration

Census years (quinquennial): 1997, 2002, 2007, 2012, 2017, 2022
- These should NOT be flagged as errors

Writes: output/V03_temporal_gaps_report.json
"""

from pathlib import Path
import pandas as pd
import numpy as np
import json
from typing import Dict, Any, List, Tuple


def _json_default(obj):
    """Handle numpy/pandas types that aren't JSON-serializable."""
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.ndarray,)):
        return obj.tolist()
    if isinstance(obj, (pd.isna,)):
        return None
    return str(obj)


def detect_gaps(
    df: pd.DataFrame,
    id_cols: List[str],
    year_col: str = "year",
    max_gap: int = 3,
    census_years: List[int] = None
) -> List[Dict[str, Any]]:
    """Detect temporal gaps for each series in the dataframe."""
    gaps = []

    if census_years is None:
        census_years = [1997, 2002, 2007, 2012, 2017, 2022]

    # Group by identifier columns
    for group_name, group_df in df.groupby(id_cols):
        if isinstance(group_name, str):
            group_name = [group_name]
        elif not isinstance(group_name, tuple):
            group_name = list(group_name)

        years = sorted(group_df[year_col].dropna().unique())

        if len(years) < 2:
            continue  # Not enough data to detect gaps

        # Check for gaps
        for i in range(len(years) - 1):
            gap = years[i + 1] - years[i] - 1

            if gap > 0:
                # Check if this gap spans census years (acceptable)
                gap_years = list(range(years[i] + 1, years[i + 1]))
                census_in_gap = [y for y in gap_years if y in census_years]

                if gap <= max_gap:
                    # Small gap, warn
                    gaps.append({
                        "series": dict(zip(id_cols, group_name)),
                        "start_year": int(years[i]),
                        "end_year": int(years[i + 1]),
                        "gap_years": gap_years,
                        "gap_size": gap,
                        "severity": "WARN",
                        "note": f"Gap of {gap} year(s)"
                    })
                else:
                    # Large gap
                    if len(census_in_gap) == len(gap_years):
                        # All gap years are census years - acceptable
                        gaps.append({
                            "series": dict(zip(id_cols, group_name)),
                            "start_year": int(years[i]),
                            "end_year": int(years[i + 1]),
                            "gap_years": gap_years,
                            "gap_size": gap,
                            "severity": "INFO",
                            "note": "Census quinquennial gap (acceptable)"
                        })
                    else:
                        # Some non-census years missing
                        gaps.append({
                            "series": dict(zip(id_cols, group_name)),
                            "start_year": int(years[i]),
                            "end_year": int(years[i + 1]),
                            "gap_years": gap_years,
                            "gap_size": gap,
                            "severity": "FAIL",
                            "note": f"Large gap of {gap} year(s) with non-census years"
                        })

    return gaps


def validate_panel_temporal(
    panel_path: Path,
    year_col: str = "year",
    id_cols: List[str] = None,
    max_gap: int = 3
) -> Dict[str, Any]:
    """Validate temporal coverage for a single panel."""
    result = {
        "panel": panel_path.name,
        "status": "PASS",
        "series_checked": 0,
        "gaps_found": 0,
        "gaps_by_severity": {"FAIL": 0, "WARN": 0, "INFO": 0},
        "gap_details": []
    }

    try:
        df = pd.read_csv(panel_path)

        # Auto-detect identifier columns if not provided
        if id_cols is None:
            # Common patterns
            if "panel_yields_us" in panel_path.name:
                id_cols = ["commodity", "state"]
            elif "panel_yields_global" in panel_path.name:
                id_cols = ["country", "commodity"]
            elif "panel_farm_income" in panel_path.name:
                id_cols = ["state", "variable"]
            elif "panel_subsidies" in panel_path.name:
                id_cols = ["state", "program", "metric"]
            elif "panel_trade" in panel_path.name:
                id_cols = ["reporter", "partner"]
            elif "panel_cobweb" in panel_path.name:
                id_cols = ["commodity", "variable", "state"]
            else:
                # Default: use all non-year, non-value columns
                exclude_cols = ["year", "date", "value", "unit", "source", "_note", "geo_level"]
                id_cols = [c for c in df.columns if c not in exclude_cols]

        # Filter to only columns that exist
        id_cols = [c for c in id_cols if c in df.columns]

        if year_col not in df.columns:
            result["status"] = "WARN"
            result["message"] = f"Year column '{year_col}' not found"
            return result

        gaps = detect_gaps(df, id_cols, year_col, max_gap)
        result["series_checked"] = df.groupby(id_cols).ngroups
        result["gaps_found"] = len(gaps)

        # Categorize gaps
        for gap in gaps:
            severity = gap["severity"]
            if severity in result["gaps_by_severity"]:
                result["gaps_by_severity"][severity] += 1

            # Only include FAIL and WARN gaps in details (save space)
            if severity in ["FAIL", "WARN"]:
                result["gap_details"].append(gap)

        # Determine overall status
        if result["gaps_by_severity"]["FAIL"] > 0:
            result["status"] = "FAIL"
        elif result["gaps_by_severity"]["WARN"] > 0:
            result["status"] = "WARN"

    except FileNotFoundError:
        result["status"] = "WARN"
        result["message"] = "Panel file not found"
    except Exception as e:
        result["status"] = "FAIL"
        result["message"] = f"Error: {str(e)}"

    return result


def main():
    """Run temporal gaps validation."""
    base_path = Path(__file__).resolve().parents[1]
    data_path = base_path / "data/processed"
    output_path = base_path / "output"
    output_path.mkdir(exist_ok=True)

    results = {
        "validator": "V03_temporal_gaps",
        "timestamp": pd.Timestamp.now().isoformat(),
        "panels": []
    }

    # Panels to validate (time-series panels only)
    time_series_panels = [
        "panel_yields_us.csv",
        "panel_yields_global.csv",
        "panel_farm_income.csv",
        "panel_subsidies.csv",
        "panel_trade.csv",
        "panel_cobweb.csv"
    ]

    print("=" * 60)
    print("V03 TEMPORAL GAPS VALIDATION")
    print("=" * 60)

    for panel_file in time_series_panels:
        panel_path = data_path / panel_file
        if not panel_path.exists():
            results["panels"].append({
                "panel": panel_file, "status": "SKIP",
                "note": "not produced by this replication package",
                "series_checked": 0, "gaps_found": 0,
                "gaps_by_severity": {"FAIL": 0, "WARN": 0, "INFO": 0},
                "gap_details": [], "columns_analyzed": 0,
                "column_results": [],
            })
            print(f"SKIP {panel_file}: not produced by this replication package")
            continue
        result = validate_panel_temporal(panel_path)
        results["panels"].append(result)

        # Print summary
        status_sym = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠", "SKIP": "⊘"}.get(result["status"], "?")
        print(f"{status_sym} {panel_file}: {result['status']}")
        print(f"    Series: {result['series_checked']}, Gaps: {result['gaps_found']}")
        print(f"    (FAIL: {result['gaps_by_severity']['FAIL']}, WARN: {result['gaps_by_severity']['WARN']}, INFO: {result['gaps_by_severity']['INFO']})")

        # Show top gaps
        if result["gap_details"]:
            for gap in result["gap_details"][:3]:  # First 3 only
                series_str = ", ".join([f"{k}={v}" for k, v in gap["series"].items()])
                print(f"      - {series_str}: {gap['start_year']}→{gap['end_year']} ({gap['gap_size']} years)")

    # Summary
    total_panels = len(results["panels"])
    passed = sum(1 for p in results["panels"] if p["status"] == "PASS")
    warned = sum(1 for p in results["panels"] if p["status"] == "WARN")
    failed = sum(1 for p in results["panels"] if p["status"] == "FAIL")

    total_gaps = sum(p["gaps_found"] for p in results["panels"])
    total_fail_gaps = sum(p["gaps_by_severity"]["FAIL"] for p in results["panels"])
    total_warn_gaps = sum(p["gaps_by_severity"]["WARN"] for p in results["panels"])

    results["summary"] = {
        "total_panels": total_panels,
        "passed": passed,
        "warned": warned,
        "failed": failed,
        "total_gaps": total_gaps,
        "fail_gaps": total_fail_gaps,
        "warn_gaps": total_warn_gaps,
        "pass_rate": round(passed / total_panels * 100, 1) if total_panels > 0 else 0
    }

    print()
    print(f"Panels: {total_panels} | PASS: {passed} | WARN: {warned} | FAIL: {failed}")
    print(f"Total Gaps: {total_gaps} (FAIL: {total_fail_gaps}, WARN: {total_warn_gaps})")
    print(f"Panel Pass Rate: {passed / total_panels * 100:.1f}%")
    print("=" * 60)

    # Write report
    report_path = output_path / "V03_temporal_gaps_report.json"
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2, default=_json_default)

    print(f"\nReport written to: {report_path}")

    if failed > 0:
        exit(1)


if __name__ == "__main__":
    main()
