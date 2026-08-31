"""
V05 Outlier Detection Validation
=================================
Statistical outlier flagging for time series panels.

Methods:
- IQR method (Interquartile Range): outliers beyond Q1-3×IQR or Q3+3×IQR
- Z-score method: values beyond ±3 standard deviations (for normally distributed data)
- Both methods are run; outliers from either method are reported

For each panel:
- Group by series identifier (commodity/state/country)
- Detect outliers within each series
- Report count of outliers and top N most extreme values
- Show context: year, series identifier, value, z-score/IQR distance

Writes: output/V05_outlier_detection_report.json
"""

from pathlib import Path
import pandas as pd
import numpy as np
import json
from typing import Dict, Any, List, Tuple
from scipy import stats


def _json_default(obj):
    """Handle numpy/pandas types that aren't JSON-serializable."""
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.ndarray,)):
        return obj.tolist()
    return str(obj)


def detect_outliers_iqr(series: pd.Series, multiplier: float = 3.0) -> pd.Series:
    """Detect outliers using IQR method."""
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1

    if iqr == 0:
        return pd.Series([False] * len(series), index=series.index)

    lower_bound = q1 - multiplier * iqr
    upper_bound = q3 + multiplier * iqr

    outliers = (series < lower_bound) | (series > upper_bound)
    return outliers


def detect_outliers_zscore(series: pd.Series, threshold: float = 3.0) -> pd.Series:
    """Detect outliers using z-score method."""
    if series.std() == 0:
        return pd.Series([False] * len(series), index=series.index)

    z_scores = np.abs(stats.zscore(series, nan_policy="omit"))
    # Ensure z_scores is a pandas Series
    if isinstance(z_scores, np.ndarray):
        z_scores = pd.Series(z_scores, index=series.index)
    outliers = z_scores > threshold

    # Align index
    if isinstance(outliers, np.ndarray):
        outliers = pd.Series(outliers, index=series.index)

    return outliers


def analyze_series_outliers(
    df: pd.DataFrame,
    group_cols: List[str],
    value_col: str,
    max_top_outliers: int = 5
) -> Dict[str, Any]:
    """Analyze outliers for all series in a panel."""
    result = {
        "total_series": 0,
        "series_with_outliers": 0,
        "total_outliers": 0,
        "top_outliers": []
    }

    # Group by identifier columns
    grouped = df.groupby(group_cols)

    for group_name, group_df in grouped:
        result["total_series"] += 1

        # Extract value series
        values = group_df[value_col].dropna()

        if len(values) < 4:  # Need minimum data points
            continue

        # Detect outliers using both methods
        iqr_outliers = detect_outliers_iqr(values)
        zscore_outliers = detect_outliers_zscore(values)

        # Combine (union of both methods)
        combined_outliers = iqr_outliers | zscore_outliers

        if combined_outliers.sum() == 0:
            continue

        result["series_with_outliers"] += 1
        outlier_count = combined_outliers.sum()
        result["total_outliers"] += outlier_count

        # Get outlier details for this series
        # combined_outliers is a Series with index from values; reindex to group_df
        if isinstance(combined_outliers, pd.Series):
            outlier_mask = combined_outliers.reindex(group_df.index).fillna(False)
        else:
            # Fallback if it's not a Series
            outlier_mask = pd.Series(False, index=group_df.index)
            if hasattr(combined_outliers, '__iter__'):
                outlier_mask.iloc[:len(combined_outliers)] = combined_outliers
        outlier_rows = group_df[outlier_mask].copy()

        # Calculate z-scores and IQR distances for context
        zscore_values = np.abs(stats.zscore(values, nan_policy="omit"))
        if isinstance(zscore_values, np.ndarray):
            zscore_values = pd.Series(zscore_values, index=values.index)
        outlier_rows["z_score"] = zscore_values.reindex(outlier_rows.index).fillna(0)

        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        iqr = q3 - q1
        outlier_rows["iqr_distance"] = np.maximum(
            (q1 - outlier_rows[value_col]) / iqr if iqr > 0 else 0,
            (outlier_rows[value_col] - q3) / iqr if iqr > 0 else 0
        )

        # Add to top outliers list
        for _, row in outlier_rows.iterrows():
            series_id = ", ".join([f"{k}={row[k]}" for k in group_cols])

            # year column absent in some panels; fall back to the leading 4
            # digits of a date string (fixes int('2003-08-01') ValueError that
            # crashed the commodity-price panel check)
            _yr_raw = row.get("year", row.get("date", "N/A"))
            try:
                _yr = int(_yr_raw)
            except (TypeError, ValueError):
                _s = str(_yr_raw)
                _yr = int(_s[:4]) if _s[:4].isdigit() else _s

            result["top_outliers"].append({
                "series": series_id,
                "year": _yr,
                "value": float(row[value_col]),
                "z_score": round(float(row["z_score"]), 2),
                "iqr_distance": round(float(row["iqr_distance"]), 2)
            })

    # Sort top outliers by z-score (most extreme first)
    result["top_outliers"].sort(key=lambda x: x["z_score"], reverse=True)
    result["top_outliers"] = result["top_outliers"][:max_top_outliers]

    return result


def validate_panel_outliers(panel_path: Path, max_top_outliers: int = 5) -> Dict[str, Any]:
    """Validate outliers for a single panel."""
    result = {
        "panel": panel_path.name,
        "status": "PASS",
        "value_col": None,
        "group_cols": None,
        "analysis": None
    }

    try:
        df = pd.read_csv(panel_path, nrows=50000)  # Sample for performance

        # Determine value column and grouping columns
        value_col = None
        group_cols = None

        # Auto-detect based on panel name
        if "panel_yields_us" in panel_path.name:
            value_col = "yield_tha"
            group_cols = ["commodity", "state"]
        elif "panel_yields_global" in panel_path.name:
            value_col = "yield_tha"
            group_cols = ["country", "commodity"]
        elif "panel_commodity_prices" in panel_path.name:
            value_col = "value"
            group_cols = ["series"]
        elif "panel_farm_income" in panel_path.name:
            value_col = "value"
            group_cols = ["state", "variable"]
        elif "panel_subsidies" in panel_path.name:
            value_col = "value"
            group_cols = ["state", "metric"]
        elif "panel_trade" in panel_path.name:
            value_col = "value_usd"
            group_cols = ["reporter", "partner"]
        elif "panel_cobweb" in panel_path.name:
            value_col = "value"
            group_cols = ["commodity", "variable"]
        elif "panel_consolidation" in panel_path.name:
            value_col = "land_in_farms_acres"
            group_cols = ["state", "size_class"]
        else:
            # Generic: try to find a "value" column
            if "value" in df.columns:
                value_col = "value"
                group_cols = [c for c in df.columns if c not in ["value", "year", "date", "unit", "source", "_note"]][:2]

        if value_col is None or value_col not in df.columns:
            result["status"] = "SKIP"
            result["message"] = f"Cannot determine value column"
            return result

        # Filter to only existing group columns
        if group_cols:
            group_cols = [c for c in group_cols if c in df.columns]

        if not group_cols:
            result["status"] = "SKIP"
            result["message"] = "Cannot determine grouping columns"
            return result

        result["value_col"] = value_col
        result["group_cols"] = group_cols

        # Analyze outliers
        analysis = analyze_series_outliers(df, group_cols, value_col, max_top_outliers)
        result["analysis"] = analysis

        # Determine status (WARN if >5% of values are outliers)
        total_values = len(df[value_col].dropna())
        outlier_pct = analysis["total_outliers"] / total_values * 100 if total_values > 0 else 0

        if outlier_pct > 5:
            result["status"] = "WARN"
            result["message"] = f"{outlier_pct:.1f}% of values are outliers (high)"
            result["outlier_percentage"] = round(outlier_pct, 1)

        result["total_values"] = total_values

    except FileNotFoundError:
        result["status"] = "WARN"
        result["message"] = "Panel file not found"
    except Exception as e:
        result["status"] = "FAIL"
        result["message"] = f"Error: {str(e)}"

    return result


def main():
    """Run outlier detection validation."""
    base_path = Path(__file__).resolve().parents[1]
    data_path = base_path / "data/processed"
    output_path = base_path / "output"
    output_path.mkdir(exist_ok=True)

    results = {
        "validator": "V05_outlier_detection",
        "timestamp": pd.Timestamp.now().isoformat(),
        "panels": []
    }

    # Panels to validate
    panels = [
        "panel_yields_us.csv",
        "panel_yields_global.csv",
        "panel_commodity_prices.csv",
        "panel_farm_income.csv",
        "panel_subsidies.csv",
        "panel_trade.csv",
        "panel_cobweb.csv",
        "panel_consolidation.csv"
    ]

    print("=" * 60)
    print("V05 OUTLIER DETECTION VALIDATION")
    print("=" * 60)

    for panel_file in panels:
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
        result = validate_panel_outliers(panel_path, max_top_outliers=3)
        results["panels"].append(result)

        # Print summary
        status_sym = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠", "SKIP": "⊘"}.get(result["status"], "?")
        print(f"{status_sym} {panel_file}: {result['status']}")

        if result.get("analysis"):
            analysis = result["analysis"]
            print(f"    Series: {analysis['total_series']}, Outliers: {analysis['total_outliers']}")
            print(f"    Series with outliers: {analysis['series_with_outliers']}")

            # Show top outliers
            for outlier in analysis["top_outliers"]:
                print(f"      - {outlier['series']}, {outlier['year']}: {outlier['value']:.2f} (z={outlier['z_score']})")
        elif result.get("message"):
            print(f"    {result['message']}")

    # Summary
    total_panels = len(results["panels"])
    passed = sum(1 for p in results["panels"] if p["status"] == "PASS")
    warned = sum(1 for p in results["panels"] if p["status"] == "WARN")
    failed = sum(1 for p in results["panels"] if p["status"] == "FAIL")
    skipped = sum(1 for p in results["panels"] if p["status"] == "SKIP")

    total_outliers = sum((p.get("analysis") or {}).get("total_outliers", 0) for p in results["panels"])

    results["summary"] = {
        "total_panels": total_panels,
        "passed": passed,
        "warned": warned,
        "failed": failed,
        "skipped": skipped,
        "total_outliers": total_outliers,
        "pass_rate": round(passed / total_panels * 100, 1) if total_panels > 0 else 0
    }

    print()
    print(f"Panels: {total_panels} | PASS: {passed} | WARN: {warned} | FAIL: {failed} | SKIP: {skipped}")
    print(f"Total outliers detected: {total_outliers}")
    print(f"Panel Pass Rate: {passed / total_panels * 100:.1f}%")
    print("=" * 60)

    # Write report
    report_path = output_path / "V05_outlier_detection_report.json"
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2, default=_json_default)

    print(f"\nReport written to: {report_path}")

    if failed > 0:
        exit(1)


if __name__ == "__main__":
    main()
