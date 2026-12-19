"""app/data_api.py — read-only series API over the Mordecai Anu web package.

Endpoints
    GET /api/series-list          the catalogue, grouped by registry category
    GET /api/series/{sid}         chart-ready traces for one series
    GET /api/northstar            the commodity price-cycle explorer data
    GET /api/counts               the manifest's counts block, verbatim

NO FABRICATION. Every response is assembled from files in the mounted package:
``WEB_MANIFEST.json`` for metadata, the per-series CSV under ``chopped/`` for
values. A series that is not chartable returns an explicit, labelled "no chart"
payload — never an empty chart that looks like a flat line.

The data root is resolved in ``app/package.py`` and NOWHERE ELSE (see that
module's header: an earlier sibling-site defect shipped a site that returned 200 on every
route while serving nothing, because two modules disagreed about the path).

MORDECAI-SPECIFIC MECHANICS (vs the rachel scaffold this was adapted from)
------------------------------------------------------------------------
* X AXIS. Mordecai series key on ``date`` (monthly Pink Sheet strings like
  ``1960-01``, which sort chronologically as strings) or ``year`` (annual
  NASS/ERS/FAO series). The resolver picks the first present column of
  ``X_CANDIDATES`` and derives the axis label from the SAME column.
* CHART MODE is the manifest's own ``single`` | ``grouped``. Grouped series
  (country panels, Comtrade partner panels) chart the largest contributors and
  SAY SO in ``capped_note``; nothing is aggregated into an invented total.
* UNITS are the manifest's own strings, verbatim. The package bans
  ``mixed_*`` unit strings at build time, so one unit string per series holds.
* NORTH STAR. The SITE_SPEC flagship is the commodity price-cycle explorer:
  the Pink Sheet monthly series for the major crops, charted together. Their
  units are NOT all the same (grains in ``usd_per_metric_ton``, cotton in
  ``usd_per_kg``), so the frame uses two axes and labels each with its own
  verbatim unit — no series is converted, rescaled or spliced to force one
  axis (UNITS_VALIDATION_STANDARD.md; a conversion would change the values).
"""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app import package

router = APIRouter(prefix="/api", tags=["data"])

#: A 200-partner Comtrade panel or a 190-country FAO panel cannot be drawn as
#: 200 lines. We chart the largest contributors and SAY SO in `capped_note`;
#: we never silently drop entities and never aggregate them into an invented
#: total.
MAX_TRACES = 12

#: Ordered x-axis candidates. First present in the file wins; the label map
#: below keys off the SAME column, so the axis title always matches the data.
X_CANDIDATES = ["date", "year"]
X_LABELS = {
    "date": "Month",
    "year": "Year",
}

#: Why a non-chartable kind has no chart. Honest per-kind reasons, in the
#: manifest's own vocabulary (all 65 shipped series are chartable at this
#: build; the branch stays for a future package where one is not).
NO_CHART_REASONS = {
    "cross_section": "This series is a cross-section: one vintage with no time "
                     "axis, so there is nothing to chart over time. Download "
                     "it to work with it.",
    "document_index": "This entry is a document index, not an observation "
                      "series — it has no numeric measure to chart.",
    "empty": "This series is registered and published but its file contains "
             "0 data rows. Nothing is charted because there is nothing to "
             "chart.",
}

#: The north-star flagship (SITE_SPEC): the World Bank Pink Sheet monthly
#: series for the major crops, charted together so the boom-bust price cycles
#: Ezekiel's cobweb theorem formalized are visible at a glance. Matched
#: against the manifest by ``commodity`` within ``wb_commodities`` — a crop
#: absent from the package is reported missing, never substituted.
NORTHSTAR_COMMODITIES = ("maize", "wheat", "rice", "soybeans", "cotton")
NORTHSTAR_CATEGORY = "wb_commodities"


@router.get("/counts")
def counts():
    m = package.meta()
    return JSONResponse({
        "available": m.get("available", False),
        "counts": m.get("counts", {}),
        "by_category": m.get("by_category", {}),
        "coverage": m.get("coverage", {}),
    })


@router.get("/series-list")
def series_list():
    m = package.meta()
    if not m.get("available"):
        # Same SHAPE as the success path. An unmounted package must be
        # distinguishable from an empty one by the caller, not guessed at.
        return JSONResponse({"count": 0, "by_category": {}, "available": False,
                             "error": "data package not mounted"}, status_code=503)
    out = []
    for s in m["series"]:
        out.append({
            "sid": s["series_id"],
            "title": s["display_name"],
            "category": s["category"],
            "commodity": s.get("commodity"),
            "geography": s.get("geography"),
            "units": s["units"],
            "source": s["source"],
            "kind": s["kind"],
            "frequency": s["frequency"],
            "chartable": s["chartable"],
            "rows": s["rows_data"],
            "start": s["first_observation"],
            "end": s["last_real_observation"],
        })
    by_category: dict[str, list] = {}
    for s in out:
        by_category.setdefault(s["category"], []).append(s)
    return JSONResponse({"count": len(out), "available": True,
                         "by_category": by_category})


def _series_csv(sid: str) -> pd.DataFrame:
    """Read the per-series chopped CSV via the manifest's own relpath."""
    rec = package.series_index().get(sid)
    if rec is None:
        raise HTTPException(404, f"unknown series {sid}")
    rel = rec.get("csv_relpath") or f"chopped/{sid}/{sid}.csv"
    src = package.PKG / rel
    if not src.is_file():
        raise HTTPException(404, f"no chopped CSV on disk for {sid}")
    return pd.read_csv(src)


def _x_column(df: pd.DataFrame, sid: str) -> str:
    for cand in X_CANDIDATES:
        if cand in df.columns:
            return cand
    raise HTTPException(
        500, f"no time-axis column resolvable for {sid} "
             f"(looked for {', '.join(X_CANDIDATES)})")


def _x_values(sub: pd.DataFrame, xcol: str) -> list:
    """x values, numeric where the column is numeric, string otherwise."""
    if pd.api.types.is_numeric_dtype(sub[xcol]):
        return [None if pd.isna(v) else float(v) for v in sub[xcol]]
    return [None if pd.isna(v) else str(v) for v in sub[xcol]]


def _numeric(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce")


def _y_values(sub: pd.DataFrame, col: str) -> list:
    return [None if pd.isna(v) else float(v) for v in _numeric(sub, col)]


@router.get("/series/{sid}")
def series_data(sid: str, measure: str | None = Query(default=None)):
    idx = package.series_index()
    rec = idx.get(sid)
    if rec is None:
        raise HTTPException(404, f"unknown series {sid}")

    base = {
        "sid": sid, "title": rec["display_name"], "unit": rec["units"],
        "category": rec["category"], "commodity": rec.get("commodity"),
        "geography": rec.get("geography"),
        "source": rec["source"], "kind": rec["kind"],
        "frequency": rec["frequency"], "chart_mode": rec["chart_mode"],
        "start": rec["first_observation"], "end": rec["last_real_observation"],
        "n_rows": rec["rows_data"],
        "downloads": {
            "csv": f"/downloads/series/{sid}.csv",
            "xlsx": f"/downloads/series/{sid}.xlsx",
            "parquet": f"/downloads/series/{sid}.parquet",
        },
    }

    if not rec["chartable"]:
        reason = NO_CHART_REASONS.get(
            rec["kind"], "Not chartable from the file as published.")
        return JSONResponse({**base, "traces": [], "no_chart_reason": reason})

    df = _series_csv(sid)
    xcol = _x_column(df, sid)

    measures = [c for c in (rec.get("value_columns") or []) if c in df.columns]
    chosen = rec.get("value_column")
    if chosen is None:
        chosen = measure if measure in measures else (measures[0] if measures else None)
    elif measure and measure in measures:
        chosen = measure
    if chosen is None or chosen not in df.columns:
        raise HTTPException(500, f"no measure column resolvable for {sid}")

    group = rec["group_column"] if rec["group_column"] in df.columns else None
    df = df[df[chosen].notna()]

    traces = []
    capped_note = None
    if group:
        n_groups = int(df[group].nunique())
        groups = df[group].dropna().astype(str).unique().tolist()
        if n_groups > MAX_TRACES:
            means = df.assign(_v=_numeric(df, chosen)).groupby(group)["_v"].apply(
                lambda s: s.abs().mean())
            groups = means.sort_values(ascending=False).head(MAX_TRACES).index.astype(str).tolist()
            capped_note = (f"Showing the {len(groups)} largest of {n_groups} "
                           f"{group} values by mean absolute {chosen}. "
                           f"The download contains all {n_groups}.")
        for g in groups:
            sub = df[df[group].astype(str) == g].sort_values(xcol)
            traces.append({
                "name": str(g),
                "x": _x_values(sub, xcol),
                "y": _y_values(sub, chosen),
            })
    else:
        sub = df.sort_values(xcol)
        traces.append({
            "name": rec["display_name"],
            "x": _x_values(sub, xcol),
            "y": _y_values(sub, chosen),
        })

    units_label = rec["units"] or "units not recorded in the manifest"
    return JSONResponse({
        **base,
        "x_label": X_LABELS[xcol],
        "y_label": units_label,
        "measure": chosen,
        "measures": measures,
        "group_column": group,
        "capped_note": capped_note,
        "n_points": int(len(df)),
        "traces": traces,
    })


@router.get("/northstar")
def northstar():
    """The /explore flagship: the major-crop commodity price-cycle frame.

    The Pink Sheet monthly series for maize, wheat, rice, soybeans and cotton,
    1960-01 onward, charted together so the post-shock boom-bust cycles
    Ezekiel described are visible at a glance. Their units differ (grains in
    ``usd_per_metric_ton``, cotton in ``usd_per_kg``), so the crops split over
    two y-axes, EACH LABELLED WITH ITS OWN VERBATIM UNIT — no series is
    converted or rescaled to force a single axis, and the ``units_note`` says
    exactly that. Every trace comes from the same chopped CSV the explorer
    serves; nothing is precomputed, smoothed or invented. A crop missing from
    the package is named in ``missing`` rather than substituted.
    """
    idx = package.series_index()
    wb = [s for s in idx.values()
          if s.get("category") == NORTHSTAR_CATEGORY and s.get("chartable")]
    by_commodity: dict[str, dict] = {}
    for s in wb:
        c = (s.get("commodity") or "").lower()
        if c in NORTHSTAR_COMMODITIES and c not in by_commodity:
            by_commodity[c] = s

    missing = [c for c in NORTHSTAR_COMMODITIES if c not in by_commodity]
    if not by_commodity:
        return JSONResponse(
            {"available": False,
             "error": "no Pink Sheet crop series present/chartable in this "
                      "package"},
            status_code=503)

    # Axis split BY MEASUREMENT: the unit carried by the most crops anchors the
    # left axis; every other unit goes right. For this package that is
    # usd_per_metric_ton (maize, wheat, rice, soybeans) left, usd_per_kg
    # (cotton) right — derived, never assumed.
    unit_counts: dict[str, int] = {}
    for c in by_commodity:
        u = by_commodity[c]["units"]
        unit_counts[u] = unit_counts.get(u, 0) + 1
    left_unit = max(unit_counts, key=lambda u: (unit_counts[u], u))
    right_units = sorted(u for u in unit_counts if u != left_unit)

    crops = []
    for name in NORTHSTAR_COMMODITIES:
        rec = by_commodity.get(name)
        if rec is None:
            continue
        df = _series_csv(rec["series_id"])
        xcol = _x_column(df, rec["series_id"])
        chosen = rec.get("value_column") or "value"
        sub = df[df[chosen].notna()].sort_values(xcol)
        crops.append({
            "sid": rec["series_id"],
            "commodity": name,
            "title": rec["display_name"],
            "source_table": rec.get("source_table"),
            "unit": rec["units"],
            "axis": "left" if rec["units"] == left_unit else "right",
            "x_label": X_LABELS[xcol],
            "start": rec["first_observation"],
            "end": rec["last_real_observation"],
            "n_points": int(len(sub)),
            "traces": [{
                "name": rec["display_name"],
                "x": _x_values(sub, xcol),
                "y": _y_values(sub, chosen),
            }],
        })

    units_note = (
        f"Units are the manifest's verbatim strings and differ by crop: the "
        f"{unit_counts[left_unit]} crops sharing {left_unit} are charted on "
        f"the left axis")
    if right_units:
        units_note += (f"; the crop in {', '.join(right_units)} is charted on "
                       f"the right axis in its own unit — no series is "
                       f"converted, rescaled or rebased to force one axis")

    return JSONResponse({
        "available": True,
        "category": NORTHSTAR_CATEGORY,
        "source": "World Bank Pink Sheet",
        "left_unit": left_unit,
        "right_units": right_units,
        "units_note": units_note,
        "missing": missing,
        "crops": crops,
    })
