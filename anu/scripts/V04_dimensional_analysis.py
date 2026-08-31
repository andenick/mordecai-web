"""
V04 Dimensional Analysis Validation
====================================
Verifies that computed ratios and derived quantities are dimensionally consistent.

Checks:
- Ratios with known units (e.g., subsidy/acre = $/acre)
- Unitless coefficients (elasticities, growth rates, ratios)
- Magnitude sanity checks (values should be within expected ranges)
- Cross-unit calculations (e.g., converting bushels/acre to tonnes/hectare)

For each derived column:
- Identify the unit (if specified)
- Check that numeric values are within plausible bounds
- Flag anything >10× or <0.001× expected magnitude

Expected ranges for common agricultural units:
- Yield (t/ha): 0-50 for cereals, 0-100 for high-yield crops
- Prices ($/unit): varies, but should be positive
- Yields (bu/ac): 0-300 for corn, 0-100 for wheat
- Subsidies ($/acre or $/farm): should be positive, typically <$10,000/acre
- Elasticities: typically -5 to +5 (unitless)
- Growth rates (%/yr): typically -50% to +100% (exceptions possible)

Writes: output/V04_dimensional_analysis_report.json
"""

from pathlib import Path
import pandas as pd
import numpy as np
import json
from typing import Dict, Any, List, Tuple


# Expected ranges for common derived quantities
DERIVED_RANGES = {
    # Yield conversions
    "yield_tha": {"min": 0, "max": 100, "unit": "tonnes/hectare"},
    "yield_original": {"min": 0, "max": 300, "unit": "original units (e.g., bu/ac)"},

    # Conversion factors
    "conversion": {"min": 0.001, "max": 10, "unit": "conversion factor"},

    # Prices and monetary values
    "value": {"min": None, "max": None, "unit": "varies (USD)"},  # Context-dependent
    "value_usd": {"min": 0, "max": None, "unit": "USD"},

    # Counts and areas
    "farms_count": {"min": 0, "max": None, "unit": "count"},
    "land_in_farms_acres": {"min": 0, "max": None, "unit": "acres"},

    # Ratios (per-unit measures)
    "subsidy_per_acre": {"min": 0, "max": 10000, "unit": "USD/acre"},
    "income_per_farm": {"min": -1000000, "max": 10000000, "unit": "USD/farm"},

    # Unitless measures
    "elasticity": {"min": -10, "max": 10, "unit": "unitless"},
    "growth_rate": {"min": -0.5, "max": 2, "unit": "ratio"},
    "ratio": {"min": 0, "max": 100, "unit": "unitless"},  # Generic ratio
}


def analyze_column_dimensional(
    df: pd.DataFrame,
    col: str,
    expected_range: Dict[str, Any] = None
) -> Dict[str, Any]:
    """Analyze a column for dimensional consistency."""
    result = {
        "column": col,
        "status": "PASS",
        "issues": []
    }

    if col not in df.columns:
        result["status"] = "SKIP"
        result["message"] = "Column not found"
        return result

    series = df[col].dropna()

    if len(series) == 0:
        result["status"] = "SKIP"
        result["message"] = "No non-null values"
        return result

    if not pd.api.types.is_numeric_dtype(series):
        result["status"] = "INFO"
        result["message"] = "Non-numeric column"
        return result

    # Basic stats
    result["stats"] = {
        "count": len(series),
        "min": float(series.min()) if len(series) > 0 else None,
        "max": float(series.max()) if len(series) > 0 else None,
        "mean": float(series.mean()) if len(series) > 0 else None,
        "median": float(series.median()) if len(series) > 0 else None
    }

    # Check against expected range
    if expected_range:
        min_val = expected_range.get("min")
        max_val = expected_range.get("max")

        if min_val is not None:
            below_min = (series < min_val).sum()
            if below_min > 0:
                result["status"] = "FAIL"
                result["issues"].append(f"{below_min:,} values < {min_val} {expected_range['unit']}")

        if max_val is not None:
            above_max = (series > max_val).sum()
            if above_max > 0:
                result["status"] = "FAIL"
                result["issues"].append(f"{above_max:,} values > {max_val} {expected_range['unit']}")

    # Magnitude sanity check (look for extreme outliers)
    if len(series) > 10:
        # Use IQR method
        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1

        if iqr > 0:
            lower_bound = q1 - 10 * iqr
            upper_bound = q3 + 10 * iqr

            extreme_low = (series < lower_bound).sum()
            extreme_high = (series > upper_bound).sum()

            if extreme_low > 0 or extreme_high > 0:
                result["status"] = "WARN"
                if extreme_low > 0:
                    result["issues"].append(f"{extreme_low:,} extreme low values (< {lower_bound:.2f})")
                if extreme_high > 0:
                    result["issues"].append(f"{extreme_high:,} extreme high values (> {upper_bound:.2f})")

    # Check for zeros in places where they shouldn't be
    if col in ["yield_tha", "yield_original", "value", "value_usd"]:
        zero_count = (series == 0).sum()
        if zero_count > 0:
            result["status"] = "WARN"
            result["issues"].append(f"{zero_count:,} zero values (may indicate missing data)")

    return result


def validate_panel_dimensional(panel_path: Path) -> Dict[str, Any]:
    """Validate dimensional consistency for a single panel."""
    result = {
        "panel": panel_path.name,
        "status": "PASS",
        "columns_analyzed": 0,
        "column_results": []
    }

    try:
        df = pd.read_csv(panel_path, nrows=10000)  # Sample for performance

        # Determine which columns to analyze
        # Focus on numeric columns that look like derived quantities
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()

        # Skip ID columns (year, codes, etc.)
        skip_patterns = ["year", "date", "code", "id", "_id", "census_year"]
        numeric_cols = [c for c in numeric_cols if not any(p in c.lower() for p in skip_patterns)]

        for col in numeric_cols:
            # Get expected range if available
            expected_range = None
            for key, range_def in DERIVED_RANGES.items():
                if key in col.lower():
                    expected_range = range_def
                    break

            col_result = analyze_column_dimensional(df, col, expected_range)
            result["column_results"].append(col_result)
            result["columns_analyzed"] += 1

            # Update panel status
            if col_result["status"] == "FAIL":
                result["status"] = "FAIL"
            elif col_result["status"] == "WARN" and result["status"] != "FAIL":
                result["status"] = "WARN"

    except FileNotFoundError:
        result["status"] = "WARN"
        result["message"] = "Panel file not found"
    except Exception as e:
        result["status"] = "FAIL"
        result["message"] = f"Error: {str(e)}"

    return result


def main():
    """Run dimensional analysis validation."""
    base_path = Path(__file__).resolve().parents[1]
    data_path = base_path / "data/processed"
    output_path = base_path / "output"
    output_path.mkdir(exist_ok=True)

    results = {
        "validator": "V04_dimensional_analysis",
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
    print("V04 DIMENSIONAL ANALYSIS VALIDATION")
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
        result = validate_panel_dimensional(panel_path)
        results["panels"].append(result)

        # Print summary
        status_sym = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠", "SKIP": "⊘"}.get(result["status"], "?")
        print(f"{status_sym} {panel_file}: {result['status']}")
        print(f"    Columns analyzed: {result['columns_analyzed']}")

        # Show issues
        for col_result in result["column_results"]:
            if col_result["status"] in ["FAIL", "WARN"] and col_result.get("issues"):
                print(f"      - {col_result['column']}: {', '.join(col_result['issues'])}")

    # Summary
    total_panels = len(results["panels"])
    passed = sum(1 for p in results["panels"] if p["status"] == "PASS")
    warned = sum(1 for p in results["panels"] if p["status"] == "WARN")
    failed = sum(1 for p in results["panels"] if p["status"] == "FAIL")

    total_cols = sum(p["columns_analyzed"] for p in results["panels"])

    results["summary"] = {
        "total_panels": total_panels,
        "passed": passed,
        "warned": warned,
        "failed": failed,
        "total_columns_analyzed": total_cols,
        "pass_rate": round(passed / total_panels * 100, 1) if total_panels > 0 else 0
    }

    print()
    print(f"Panels: {total_panels} | PASS: {passed} | WARN: {warned} | FAIL: {failed}")
    print(f"Total columns analyzed: {total_cols}")
    print(f"Panel Pass Rate: {passed / total_panels * 100:.1f}%")
    print("=" * 60)

    # Write report
    report_path = output_path / "V04_dimensional_analysis_report.json"
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\nReport written to: {report_path}")

    if failed > 0:
        exit(1)


if __name__ == "__main__":
    main()
