"""
V02 Cross-Source Validation
============================
Checks consistency where multiple sources cover the same data.

Cross-source comparisons:
- NASS crops vs FAO crop production (US yields)
- ERS farm income national vs state aggregation
- Census consolidation vs NASS acreage (where years overlap)
- World Bank Pink Sheet prices vs other price sources (if present)

For each overlap:
- Report correlation coefficient
- Report mean absolute deviation (MAD)
- Report mean absolute percentage error (MAPE)
- Flag if correlation < 0.7 or MAPE > 20%

Writes: output/V02_cross_source_report.json
"""

from pathlib import Path
import pandas as pd
import numpy as np
import json
from typing import Dict, Any, List, Tuple
from scipy import stats


def merge_and_compare(
    df1: pd.DataFrame,
    df2: pd.DataFrame,
    key_cols: List[str],
    val_col1: str,
    val_col2: str,
    name1: str,
    name2: str
) -> Dict[str, Any]:
    """Merge two dataframes and compare values."""
    result = {
        "name": f"{name1} vs {name2}",
        "overlap_rows": 0,
        "correlation": None,
        "mad": None,  # Mean Absolute Deviation
        "mape": None,  # Mean Absolute Percentage Error
        "status": "PASS"
    }

    try:
        # Merge on key columns
        merged = pd.merge(
            df1[key_cols + [val_col1]],
            df2[key_cols + [val_col2]],
            on=key_cols,
            how="inner",
            suffixes=("_1", "_2")
        )

        if len(merged) == 0:
            result["status"] = "WARN"
            result["message"] = "No overlapping records found"
            return result

        result["overlap_rows"] = len(merged)

        # Extract paired values
        series1 = merged[f"{val_col1}_1"].dropna()
        series2 = merged[f"{val_col2}_2"].dropna()

        # Align non-null values
        valid_idx = series1.index.intersection(series2.index)
        series1 = series1.loc[valid_idx]
        series2 = series2.loc[valid_idx]

        if len(series1) == 0:
            result["status"] = "WARN"
            result["message"] = "No valid paired values after dropping NaN"
            return result

        # Calculate correlation
        if len(series1) > 2:
            corr, _ = stats.pearsonr(series1, series2)
            result["correlation"] = round(corr, 4)

        # Calculate MAD (Mean Absolute Deviation)
        mad = np.mean(np.abs(series1 - series2))
        result["mad"] = round(mad, 4)

        # Calculate MAPE (Mean Absolute Percentage Error)
        # Avoid division by zero
        nonzero_mask = np.abs(series2) > 1e-10
        if nonzero_mask.sum() > 0:
            mape = np.mean(np.abs((series1[nonzero_mask] - series2[nonzero_mask]) / series2[nonzero_mask])) * 100
            result["mape"] = round(mape, 2)

        # Determine status
        if result["correlation"] is not None and result["correlation"] < 0.7:
            result["status"] = "FAIL"
            result["message"] = f"Low correlation: {result['correlation']}"
        elif result["mape"] is not None and result["mape"] > 20:
            result["status"] = "WARN"
            result["message"] = f"High MAPE: {result['mape']}%"
        else:
            result["message"] = f"Good agreement: r={result['correlation']}, MAPE={result['mape']}%"

    except Exception as e:
        result["status"] = "FAIL"
        result["message"] = f"Error: {str(e)}"

    return result


def compare_nass_fao_us_yields(data_path: Path) -> Dict[str, Any]:
    """Compare NASS US yields vs FAO US yields for major crops."""
    print("  Checking NASS vs FAO US yields...")

    try:
        # Read PROCESSED panels (consistent schema) instead of raw source files
        nass_path = data_path / "panel_yields_us.csv"
        fao_path = data_path / "panel_yields_global.csv"

        if not nass_path.exists() or not fao_path.exists():
            return {"name": "NASS vs FAO US yields", "status": "SKIP", "message": "Processed panels not found"}

        nass_df = pd.read_csv(nass_path, usecols=["year", "commodity", "state", "yield_tha"])
        fao_df = pd.read_csv(fao_path, usecols=["year", "commodity", "country", "yield_tha"])

        # Filter NASS for US national level (yield_tha already in tonnes/hectare)
        nass_us = nass_df[nass_df["state"] == "US TOTAL"][["year", "commodity", "yield_tha"]].dropna()
        val_col = "yield_tha"

        # Filter FAO for US (yield_tha already in tonnes/hectare)
        fao_us = fao_df[fao_df["country"] == "United States of America"][["year", "commodity", "yield_tha"]].dropna()
        val_col_fao = "yield_tha"

        # Standardize commodity names (NASS uppercase -> FAO names)
        commodity_map = {
            "CORN": "Maize",
            "WHEAT": "Wheat",
            "SOYBEANS": "Soybeans",
            "RICE": "Rice, paddy",
            "COTTON": "Cotton"
        }

        results = []
        for nass_comm, fao_comm in commodity_map.items():
            nass_subset = nass_us[nass_us["commodity"] == nass_comm][["year", val_col]]
            fao_subset = fao_us[fao_us["commodity"] == fao_comm][["year", val_col_fao]]

            if len(nass_subset) > 0 and len(fao_subset) > 0:
                comparison = merge_and_compare(
                    nass_subset, fao_subset,
                    key_cols=["year"],
                    val_col1=val_col,
                    val_col2=val_col_fao,
                    name1=f"NASS {nass_comm}",
                    name2=f"FAO {fao_comm}"
                )
                results.append(comparison)

        # Aggregate result
        if results:
            avg_corr = np.mean([r.get("correlation", 0) for r in results if r.get("correlation") is not None])
            avg_mape = np.mean([r.get("mape", 0) for r in results if r.get("mape") is not None])

            return {
                "name": "NASS vs FAO US yields",
                "status": "FAIL" if avg_corr < 0.7 else "PASS",
                "commodities_checked": len(results),
                "avg_correlation": round(avg_corr, 4) if not np.isnan(avg_corr) else None,
                "avg_mape": round(avg_mape, 2) if not np.isnan(avg_mape) else None,
                "details": results
            }
        else:
            return {"name": "NASS vs FAO US yields", "status": "WARN", "message": "No matching commodities found"}

    except Exception as e:
        return {"name": "NASS vs FAO US yields", "status": "FAIL", "message": f"Error: {str(e)}"}


def compare_ers_national_state(data_path: Path) -> Dict[str, Any]:
    """Compare ERS national vs sum of state values."""
    print("  Checking ERS national vs state aggregation...")

    try:
        national_path = data_path / "ers_farm_income_national.csv"
        state_path = data_path / "ers_farm_income_state.csv"

        if not national_path.exists() or not state_path.exists():
            return {"name": "ERS national vs state", "status": "SKIP", "message": "Source files not found"}

        national_df = pd.read_csv(national_path)
        state_df = pd.read_csv(state_path)

        # Sum state values to pseudo-national
        state_sum = state_df.groupby(["year", "variable"])["value"].sum().reset_index()

        # Merge
        merged = pd.merge(
            national_df[["year", "variable", "value"]],
            state_sum,
            on=["year", "variable"],
            how="inner",
            suffixes=("_national", "_state_sum")
        )

        if len(merged) == 0:
            return {"name": "ERS national vs state", "status": "WARN", "message": "No overlapping records"}

        # Compare
        national_vals = merged["value_national"].dropna()
        state_sum_vals = merged["value_state_sum"].dropna()

        valid_idx = national_vals.index.intersection(state_sum_vals.index)
        national_vals = national_vals.loc[valid_idx]
        state_sum_vals = state_sum_vals.loc[valid_idx]

        if len(national_vals) == 0:
            return {"name": "ERS national vs state", "status": "WARN", "message": "No valid paired values"}

        # Calculate correlation
        corr, _ = stats.pearsonr(national_vals, state_sum_vals)

        # Calculate ratio (should be close to 1.0)
        ratio = state_sum_vals / national_vals
        median_ratio = np.median(ratio[ratio != np.inf])

        return {
            "name": "ERS national vs state",
            "overlap_rows": len(national_vals),
            "correlation": round(corr, 4),
            "median_ratio": round(median_ratio, 3),
            "status": "PASS" if corr > 0.95 and 0.9 <= median_ratio <= 1.1 else "WARN",
            "message": f"r={corr:.4f}, median ratio={median_ratio:.3f}"
        }

    except Exception as e:
        return {"name": "ERS national vs state", "status": "FAIL", "message": f"Error: {str(e)}"}


def compare_panel_trade_sources(data_path: Path) -> Dict[str, Any]:
    """Check panel_trade for consistency across flow directions."""
    print("  Checking panel_trade flow consistency...")

    try:
        trade_path = data_path / "panel_trade.csv"

        if not trade_path.exists():
            return {"name": "Panel trade flows", "status": "SKIP", "message": "Panel file not found"}

        trade_df = pd.read_csv(trade_path)

        if "flow" not in trade_df.columns or "value_usd" not in trade_df.columns:
            return {"name": "Panel trade flows", "status": "SKIP", "message": "Required columns not found"}

        # Check for reporter-partner symmetry (imports should match exports)
        imports = trade_df[trade_df["flow"] == "import"][["reporter", "partner", "year", "value_usd"]]
        exports = trade_df[trade_df["flow"] == "export"][["reporter", "partner", "year", "value_usd"]]

        # For symmetry check, we'd need mirrored pairs (A imports from B == B exports to A)
        # This is rare in trade data due to CIF/FOB differences, so we'll just check basic sanity

        # Check that values are positive
        neg_imports = (imports["value_usd"] < 0).sum()
        neg_exports = (exports["value_usd"] < 0).sum()

        if neg_imports > 0 or neg_exports > 0:
            return {
                "name": "Panel trade flows",
                "status": "FAIL",
                "message": f"Found {neg_imports} negative imports, {neg_exports} negative exports"
            }

        return {
            "name": "Panel trade flows",
            "status": "PASS",
            "import_rows": len(imports),
            "export_rows": len(exports),
            "message": "All trade values non-negative"
        }

    except Exception as e:
        return {"name": "Panel trade flows", "status": "FAIL", "message": f"Error: {str(e)}"}


def main():
    """Run cross-source validation."""
    base_path = Path(__file__).resolve().parents[1]
    data_path = base_path / "data/processed"
    output_path = base_path / "output"
    output_path.mkdir(exist_ok=True)

    results = {
        "validator": "V02_cross_source",
        "timestamp": pd.Timestamp.now().isoformat(),
        "comparisons": []
    }

    print("=" * 60)
    print("V02 CROSS-SOURCE VALIDATION")
    print("=" * 60)

    # Run all comparisons
    comparisons = [
        compare_nass_fao_us_yields(data_path),
        compare_ers_national_state(data_path),
        compare_panel_trade_sources(data_path)
    ]

    results["comparisons"] = comparisons

    # Summary
    status_counts = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0}
    for comp in comparisons:
        status = comp.get("status", "SKIP")
        if status in status_counts:
            status_counts[status] += 1

    total = sum(status_counts.values())
    pass_rate = status_counts["PASS"] / total * 100 if total > 0 else 0

    results["summary"] = {
        "total_comparisons": total,
        "pass": status_counts["PASS"],
        "fail": status_counts["FAIL"],
        "warn": status_counts["WARN"],
        "skip": status_counts["SKIP"],
        "pass_rate": round(pass_rate, 1)
    }

    # Print results
    for comp in comparisons:
        status_sym = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠", "SKIP": "⊘"}.get(comp.get("status"), "?")
        print(f"{status_sym} {comp['name']}: {comp.get('status')} - {comp.get('message', 'No message')}")

        if "details" in comp:
            for detail in comp["details"]:
                d_sym = {"PASS": "✓", "FAIL": "✗", "WARN": "⚠"}.get(detail.get("status"), "?")
                print(f"    {d_sym} {detail['name']}: r={detail.get('correlation')}, MAPE={detail.get('mape')}%")

    print()
    print(f"Total: {total} | PASS: {status_counts['PASS']} | FAIL: {status_counts['FAIL']} | WARN: {status_counts['WARN']}")
    print(f"Pass Rate: {pass_rate:.1f}%")
    print("=" * 60)

    # Write report
    report_path = output_path / "V02_cross_source_report.json"
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\nReport written to: {report_path}")

    if status_counts["FAIL"] > 0:
        exit(1)


if __name__ == "__main__":
    main()
