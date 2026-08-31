"""
P05_subsidy_distribution.py — Build subsidy panel from OpenSubsidies cache.

Reads cached CSV exports from data/raw/subsidies/
and produces a panel CSV with:
  1. Yearly total subsidies           (yearly.csv)
  2. Program-level shares by year     (program_yearly.csv → parsed JSON)
  3. State-level intensity metrics    (state_yearly.csv + states.csv)
  4. Top-recipient concentration      (top_recipients.csv → cumulative shares)

Output: data/processed/panel_subsidies.csv
Schema: year, program, state, metric, value
"""

import csv
import json
import os
import sys
from pathlib import Path

# Windows console encoding workaround
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ── Paths ────────────────────────────────────────────────────────────────────
SRC_DIR     = Path(__file__).resolve().parents[1] / "data" / "raw" / "subsidies"
OUT_DIR     = Path(__file__).resolve().parents[1] / "data" / "processed" / "panel_subsidies.csv"
PANEL_FIELDS = ["year", "program", "state", "metric", "value"]

# ── Helpers ──────────────────────────────────────────────────────────────────

def read_csv(filepath: Path) -> list[dict]:
    """Read a CSV file into a list of dicts."""
    with open(filepath, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_program_yearly(raw: str) -> list[dict]:
    """Parse the JSON-encoded yearly list from program_yearly.csv."""
    # The CSV stores the JSON in a cell with single-quote→double-quote format
    # Use json.loads after replacing single quotes (safe — no embedded quotes in values)
    cleaned = raw.replace("'", '"')
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Fallback: try ast.literal_eval for Python-literal lists
        import ast
        return ast.literal_eval(raw)


def write_panel(rows: list[dict], outpath: Path) -> None:
    """Write the panel CSV with fixed fields."""
    outpath.parent.mkdir(parents=True, exist_ok=True)
    with open(outpath, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=PANEL_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def make_row(year, program, state, metric, value) -> dict:
    """Construct a conformant panel row."""
    return {"year": str(year), "program": str(program), "state": str(state),
            "metric": str(metric), "value": value}


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    rows: list[dict] = []

    # ── 1. Yearly Totals ─────────────────────────────────────────────────
    yearly_data = read_csv(SRC_DIR / "yearly.csv")
    yearly_totals: dict[int, float] = {}
    yearly_payments: dict[int, int] = {}
    for r in yearly_data:
        yr = int(r["year"])
        amt = float(r["amount"])
        n = int(r["payments"])
        yearly_totals[yr] = amt
        yearly_payments[yr] = n
        rows.append(make_row(yr, "", "", "total_subsidies", amt))
        rows.append(make_row(yr, "", "", "total_payments", n))

    years_sorted = sorted(yearly_totals.keys())
    grand_total = sum(yearly_totals.values())
    print(f"  Yearly totals: {len(yearly_data)} years, ${grand_total:,.0f} grand total")

    # ── 2. Program Mix ───────────────────────────────────────────────────
    prog_data = read_csv(SRC_DIR / "program_yearly.csv")
    program_totals: dict[str, float] = {}  # all-time total per program
    programs_seen: set[str] = set()
    prog_rows = 0

    for row in prog_data:
        program = row["program"].strip()
        yearly_list = parse_program_yearly(row["yearly"])
        programs_seen.add(program)
        prog_total = 0.0
        for entry in yearly_list:
            yr = entry["year"]
            amt = entry["amount"]
            pay = entry["payments"]
            prog_total += amt
            rows.append(make_row(yr, program, "", "program_amount", amt))
            rows.append(make_row(yr, program, "", "program_payments", pay))
            prog_rows += 2

            # Program share of that year's total
            if yr in yearly_totals and yearly_totals[yr] > 0:
                share = amt / yearly_totals[yr]
                rows.append(make_row(yr, program, "", "program_share", round(share, 10)))
                prog_rows += 1

        program_totals[program] = prog_total

    # All-time program shares
    for prog, total in program_totals.items():
        if grand_total > 0:
            rows.append(make_row("all", prog, "", "program_share_all", round(total / grand_total, 10)))

    print(f"  Program mix: {len(programs_seen)} programs, {prog_rows} panel rows")

    # ── 3. State-Level Intensity ─────────────────────────────────────────
    state_yearly_data = read_csv(SRC_DIR / "state_yearly.csv")
    state_totals: dict[str, float] = {}
    state_payments_total: dict[str, int] = {}
    state_yearly_map: dict[tuple[str, int], tuple[int, float]] = {}  # (state, year) → (payments, amount)

    for row in state_yearly_data:
        st = row["state"]
        yr = int(row["year"])
        pay = int(row["payments"])
        amt = float(row["amount"])
        state_yearly_map[(st, yr)] = (pay, amt)
        state_totals[st] = state_totals.get(st, 0.0) + amt
        state_payments_total[st] = state_payments_total.get(st, 0) + pay

    state_rows = 0
    for (st, yr), (pay, amt) in state_yearly_map.items():
        rows.append(make_row(yr, "", st, "state_amount", amt))
        rows.append(make_row(yr, "", st, "state_payments", pay))
        state_rows += 2

        # Average per payment (intensity)
        if pay > 0:
            avg = amt / pay
            rows.append(make_row(yr, "", st, "state_avg_per_payment", round(avg, 2)))
            state_rows += 1

        # State share of national total for this year
        if yr in yearly_totals and yearly_totals[yr] > 0:
            natl_share = amt / yearly_totals[yr]
            rows.append(make_row(yr, "", st, "state_share_of_national", round(natl_share, 10)))
            state_rows += 1

    # All-time state totals
    for st in state_totals:
        rows.append(make_row("all", "", st, "state_amount_all_time", state_totals[st]))
        rows.append(make_row("all", "", st, "state_payments_all_time", state_payments_total.get(st, 0)))
        if grand_total > 0:
            rows.append(make_row("all", "", st, "state_share_all_time",
                                 round(state_totals[st] / grand_total, 10)))

    print(f"  State intensity: {len(state_totals)} states, {state_rows} panel rows")

    # ── 4. Top Recipient Concentration ───────────────────────────────────
    top_recipients = read_csv(SRC_DIR / "top_recipients.csv")
    # Sort by amount descending
    top_recipients.sort(key=lambda r: float(r["amount"]), reverse=True)
    amounts = [float(r["amount"]) for r in top_recipients]
    cumsum = 0.0
    top_N = len(amounts)

    # Cumulative share at various ranks
    milestones = {}
    target_pcts = [0.01, 0.05, 0.10, 0.20]  # 1%, 5%, 10%, 20%

    for i, amt in enumerate(amounts):
        cumsum += amt
        pct = cumsum / grand_total if grand_total > 0 else 0
        n_recipients = i + 1

        # Record when we cross each target
        for tp in target_pcts:
            if tp not in milestones and pct >= tp:
                milestones[tp] = (n_recipients, pct, cumsum)

    conc_rows = 0
    for tp in target_pcts:
        if tp in milestones:
            n, pct, cum = milestones[tp]
            rows.append(make_row("all", "", "", f"concentration_top_{int(tp*100)}pct_share", round(pct, 10)))
            rows.append(make_row("all", "", "", f"concentration_top_{int(tp*100)}pct_recipients", n))
            conc_rows += 2

    # Also record the full top-1000 share
    full_pct = cumsum / grand_total if grand_total > 0 else 0
    rows.append(make_row("all", "", "", "concentration_top_1000_share", round(full_pct, 10)))
    rows.append(make_row("all", "", "", "concentration_top_1000_dollars", round(cumsum, 2)))
    conc_rows += 2

    # Share at fixed ranks: top 10, top 50, top 100, top 500
    for rank in [10, 50, 100, 500, 1000]:
        if rank <= top_N:
            sub = sum(amounts[:rank])
            pct = sub / grand_total if grand_total > 0 else 0
            rows.append(make_row("all", "", "", f"concentration_top_{rank}_share", round(pct, 10)))
            rows.append(make_row("all", "", "", f"concentration_top_{rank}_dollars", round(sub, 2)))
            conc_rows += 2

    # Gini-style stat: share of top 1% of recipients (top 10 of 1000)
    # We only have 1000 top recipients, so top-1% of that list is top 10
    rows.append(make_row("all", "", "", "concentration_top_recipients_count", top_N))
    conc_rows += 1

    print(f"  Concentration: {top_N} top recipients analyzed, {conc_rows} panel rows")

    # ── 5. Cross-Reference Stats ─────────────────────────────────────────
    # Record grand totals and overall stats for cross-referencing with ERS farm income
    rows.append(make_row("all", "", "", "grand_total_subsidies", grand_total))
    rows.append(make_row("all", "", "", "grand_total_payments", sum(yearly_payments.values())))
    rows.append(make_row("all", "", "", "years_covered", f"{years_sorted[0]}-{years_sorted[-1]}"))
    rows.append(make_row("all", "", "", "num_states", len(state_totals)))
    rows.append(make_row("all", "", "", "num_programs", len(programs_seen)))

    # ── Write Output ─────────────────────────────────────────────────────
    write_panel(rows, OUT_DIR)
    print(f"\n[OK] Panel written: {OUT_DIR}")
    total_rows = len(rows)
    print(f"  Total rows: {total_rows}")
    print(f"  Fields: {PANEL_FIELDS}")

    # ── Summary Report ───────────────────────────────────────────────────
    print("\n── Metric Summary ──")
    print(f"  Grand total subsidies (all years): ${grand_total:,.0f}")
    print(f"  Years covered: {years_sorted[0]}–{years_sorted[-1]} ({len(years_sorted)} years)")
    print(f"  Programs tracked: {len(programs_seen)}")
    print(f"  States tracked: {len(state_totals)}")
    print(f"  Top recipients in file: {top_N}")

    # Top 5 programs all-time
    top5 = sorted(program_totals.items(), key=lambda x: x[1], reverse=True)[:5]
    print("\n  Top 5 programs (all-time):")
    for i, (prog, amt) in enumerate(top5, 1):
        pct = amt / grand_total * 100 if grand_total > 0 else 0
        print(f"    {i}. {prog}: ${amt:,.0f} ({pct:.1f}%)")

    # Concentration report
    print("\n  Top recipient concentration:")
    for tp in target_pcts:
        if tp in milestones:
            n, pct, _ = milestones[tp]
            print(f"    Top {int(tp*100):2d}%: {n:4d} recipients hold {pct*100:.1f}% of all subsidies")

    # Top 5 states
    top_states = sorted(state_totals.items(), key=lambda x: x[1], reverse=True)[:5]
    print("\n  Top 5 states (all-time):")
    for i, (st, amt) in enumerate(top_states, 1):
        pct = amt / grand_total * 100 if grand_total > 0 else 0
        print(f"    {i}. {st}: ${amt:,.0f} ({pct:.1f}%)")

    # Year with highest subsidies
    peak_yr = max(yearly_totals, key=yearly_totals.get)
    print(f"\n  Peak year: {peak_yr} (${yearly_totals[peak_yr]:,.0f})")


if __name__ == "__main__":
    main()