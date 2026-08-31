"""
V01 Unit Validation
==================
Checks per-panel units and value ranges for all Mordecai panels.

Mandatory per-panel checks:
- panel_yields_us: yield_tha in tonnes/hectare, range 0-50 t/ha (cereals)
- panel_yields_global: yield_tha in tonnes/hectare, range 0-50 t/ha
- panel_commodity_prices: values USD-denominated, non-negative
- panel_farm_income: values USD-denominated or counts, non-negative where appropriate
- panel_subsidies: values USD-denominated, non-negative
- panel_trade: value_usd non-negative, quantity_kg non-negative where present
- panel_cobweb: values should match expected units per variable
- panel_consolidation: counts and areas non-negative

Writes: output/V01_unit_validation_report.json
"""

from pathlib import Path
import pandas as pd
import json
from typing import Dict, Any, List, Tuple

# Unit validation rules
UNIT_RULES = {
    "panel_yields_us.csv": {
        "yield_tha": {"min": 0, "max": 50, "unit": "tonnes/hectare"},
        "yield_original": {"min": 0, "max": None, "unit": "varies"},
        "conversion": {"min": 0, "max": None, "unit": "ratio"}
    },
    "panel_yields_global.csv": {
        "yield_tha": {"min": 0, "max": 50, "unit": "tonnes/hectare"}
    },
    "panel_commodity_prices.csv": {
        "value": {"min": 0, "max": None, "unit": "USD/unit"}
    },
    "panel_farm_income.csv": {
        "value": {"min": None, "max": None, "unit": "varies ($1,000 or counts)"}
    },
    "panel_subsidies.csv": {
        "value": {"min": 0, "max": None, "unit": "USD"}
    },
    "panel_trade.csv": {
        "value_usd": {"min": 0, "max": None, "unit": "USD"},
        "quantity_kg": {"min": 0, "max": None, "unit": "kilograms"}
    },
    "panel_cobweb.csv": {
        "value": {"min": None, "max": None, "unit": "varies"}
    },
    "panel_consolidation.csv": {
        "farms_count": {"min": 0, "max": None, "unit": "count"},
        "land_in_farms_acres": {"min": 0, "max": None, "unit": "acres"}
    }
}


def validate_panel(panel_path: Path, rules: Dict[str, Dict]) -> Dict[str, Any]:
    """Validate a single panel against its unit rules."""
    result = {
        "panel": panel_path.name,
        "status": "PASS",
        "checks": [],
        "row_count": 0
    }

    try:
        df = pd.read_csv(panel_path)
        result["row_count"] = len(df)

        for col, rule in rules.items():
            if col not in df.columns:
                result["checks"].append({
                    "column": col,
                    "status": "WARN",
                    "message": f"Column {col} not found in panel"
                })
                continue

            # Check for null values
            null_count = df[col].isna().sum()
            if null_count > 0:
                result["checks"].append({
                    "column": col,
                    "status": "WARN",
                    "message": f"{null_count:,} null values ({null_count/len(df)*100:.1f}%)",
                    "unit": rule.get("unit", "unknown")
                })

            # Check numeric column for range violations
            if pd.api.types.is_numeric_dtype(df[col]):
                series = df[col].dropna()

                if rule.get("min") is not None:
                    below_min = (series < rule["min"]).sum()
                    if below_min > 0:
                        result["status"] = "FAIL"
                        result["checks"].append({
                            "column": col,
                            "status": "FAIL",
                            "message": f"{below_min:,} values < {rule['min']} {rule['unit']}",
                            "unit": rule["unit"]
                        })

                if rule.get("max") is not None:
                    above_max = (series > rule["max"]).sum()
                    # Silage yields (unit_original 'tons/ac', fresh matter)
                    # legitimately convert to >50 t/ha; cap those rows at 80
                    # instead. Fixes the documented corn-silage false positive
                    # (project log, session 5 next-steps).
                    if col == "yield_tha" and "unit_original" in df.columns:
                        _sil = (
                            df["unit_original"].astype(str).str.strip() == "tons/ac"
                        ).reindex(series.index, fill_value=False)
                        above_max = (
                            ((series > rule["max"]) & ~_sil).sum()
                            + ((series > 80) & _sil).sum()
                        )
                    if above_max > 0:
                        result["status"] = "FAIL"
                        result["checks"].append({
                            "column": col,
                            "status": "FAIL",
                            "message": f"{above_max:,} values > {rule['max']} {rule['unit']}",
                            "unit": rule["unit"]
                        })

                # Range check passed
                if result["status"] == "PASS" and null_count == 0:
                    result["checks"].append({
                        "column": col,
                        "status": "PASS",
                        "message": f"{len(series):,} values in range [{rule.get('min', '-Inf')}, {rule.get('max', 'Inf')}] {rule['unit']}",
                        "unit": rule["unit"]
                    })
            else:
                result["checks"].append({
                    "column": col,
                    "status": "INFO",
                    "message": f"Non-numeric column, skipping range check",
                    "unit": rule.get("unit", "unknown")
                })

        if result["status"] == "PASS" and not result["checks"]:
            result["checks"].append({
                "column": "all",
                "status": "PASS",
                "message": "All checks passed"
            })

    except FileNotFoundError:
        result["status"] = "WARN"
        result["checks"].append({
            "column": "file",
            "status": "WARN",
            "message": "Panel file not found"
        })
    except Exception as e:
        result["status"] = "FAIL"
        result["checks"].append({
            "column": "file",
            "status": "FAIL",
            "message": f"Error reading panel: {str(e)}"
        })

    return result


def main():
    """Run unit validation on all panels."""
    base_path = Path(__file__).resolve().parents[1]
    data_path = base_path / "data/processed"
    output_path = base_path / "output"
    output_path.mkdir(exist_ok=True)

    results = {
        "validator": "V01_unit_validation",
        "timestamp": pd.Timestamp.now().isoformat(),
        "panels": []
    }

    total_checks = {"PASS": 0, "FAIL": 0, "WARN": 0, "INFO": 0}

    for panel_file, rules in UNIT_RULES.items():
        panel_path = data_path / panel_file
        if not panel_path.exists():
            results["panels"].append({
                "panel": panel_file, "status": "SKIP", "checks": [], "row_count": 0,
                "note": "not produced by this replication package",
            })
            print(f"SKIP {panel_file}: not produced by this replication package")
            continue
        result = validate_panel(panel_path, rules)
        results["panels"].append(result)

        for check in result["checks"]:
            status = check["status"]
            if status in total_checks:
                total_checks[status] += 1

    # Summary
    total = sum(total_checks.values())
    pass_rate = total_checks["PASS"] / total * 100 if total > 0 else 0

    results["summary"] = {
        "total_checks": total,
        "pass": total_checks["PASS"],
        "fail": total_checks["FAIL"],
        "warn": total_checks["WARN"],
        "info": total_checks["INFO"],
        "pass_rate": round(pass_rate, 1)
    }

    # Print summary
    print("=" * 60)
    print("V01 UNIT VALIDATION SUMMARY")
    print("=" * 60)
    for panel in results["panels"]:
        status_sym = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠"}.get(panel["status"], "?")
        print(f"{status_sym} {panel['panel']}: {panel['status']} ({panel['row_count']:,} rows)")
        for check in panel["checks"]:
            if check["status"] in ["FAIL", "WARN"]:
                print(f"  - {check['column']}: {check['message']}")

    print()
    print(f"Total Checks: {total}")
    print(f"PASS: {total_checks['PASS']} | FAIL: {total_checks['FAIL']} | WARN: {total_checks['WARN']}")
    print(f"Pass Rate: {pass_rate:.1f}%")
    print("=" * 60)

    # Write report
    report_path = output_path / "V01_unit_validation_report.json"
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\nReport written to: {report_path}")

    # Exit with error code if any failures
    if total_checks["FAIL"] > 0:
        exit(1)


if __name__ == "__main__":
    main()
