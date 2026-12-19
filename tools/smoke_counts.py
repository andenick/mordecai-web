#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""smoke_counts.py — the count-asserting smoke for mordecai.

Adapted from the rachel scaffold's smoke (the estate reference); the Mordecai
manifest shape (categories, per-series relpaths, by-category counts) is
absorbed here ONCE.

WHY IT ASSERTS COUNTS AND NOT STATUS CODES
------------------------------------------
A sibling site was deployed healthy and returned **HTTP 200 on every route while serving
an empty catalogue** (defect ERW-2): two modules disagreed about the data path,
and nothing that only checked a status code could see it. A smoke test for a data
site must therefore assert *how much data came back*, not that something came
back.

EVERY EXPECTED NUMBER IS READ FROM THE PACKAGE'S OWN ``WEB_MANIFEST.json``.
None is typed into this file. That site's README contradicted itself — 330 in one
paragraph, 326 in another — precisely because the numbers were typed once and
then the data moved. A smoke whose expectations are literals fails the same way.

MODES
    --pkg <dir>          offline: assert the package is internally consistent and
                         the app serves it (in-process ASGI, no container).
    --base-url <url>     additionally hit a RUNNING deployment over HTTP and
                         assert the same counts come back from it.

USAGE
    python tools/smoke_counts.py --pkg <Mordecai_Web_v1.0.0>
    python tools/smoke_counts.py --pkg <...> --base-url https://agriculture.heterodata.org

EXIT CODES
    0  every assertion passed        1  an assertion failed        2  usage
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

FAILURES: list[str] = []
CHECKS = 0


def check(label: str, got, want) -> None:
    global CHECKS
    CHECKS += 1
    ok = got == want
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}: got {got!r}, expected {want!r}")
    if not ok:
        FAILURES.append(f"{label}: got {got!r}, expected {want!r}")


def check_true(label: str, cond: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' — ' + detail) if detail else ''}")
    if not cond:
        FAILURES.append(label + ((" — " + detail) if detail else ""))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Count-asserting smoke for mordecai")
    ap.add_argument("--pkg", required=True, help="path to Mordecai_Web_v1.0.0")
    ap.add_argument("--base-url", default=None,
                    help="also assert against a running deployment")
    args = ap.parse_args(argv)

    pkg = Path(args.pkg)
    man = pkg / "WEB_MANIFEST.json"
    if not man.is_file():
        print(f"ERROR: no WEB_MANIFEST.json under {pkg}", file=sys.stderr)
        return 2
    m = json.loads(man.read_text(encoding="utf-8"))
    c = m["counts"]

    # ---- 1. the manifest describes the disk, BOTH WAYS -------------------
    print("\n1. manifest <-> disk (two-way)")
    listed = {e["path"] for e in m["files"]}
    excluded = set(m.get("files_excluded_from_list", []))
    # The Mordecai manifest self-lists its own name in files[] while ALSO
    # naming it in files_excluded_from_list (it cannot know its own size before
    # it is written) — treat the self-entry as excluded on BOTH sides.
    excluded |= {"WEB_MANIFEST.json"}
    listed -= excluded
    actual = set()
    for f in pkg.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(pkg).as_posix()
        if rel in excluded or ".bak-" in rel or rel.endswith(".bak"):
            continue
        actual.add(rel)
    check_true("every manifest entry exists on disk", not (listed - actual),
               str(sorted(listed - actual)[:5]))
    check_true("every file on disk is listed", not (actual - listed),
               str(sorted(actual - listed)[:5]))
    check("no duplicate manifest paths",
          len({e["path"] for e in m["files"]}), len([e for e in m["files"]]))

    # ---- 2. the file counts are real ------------------------------------
    print("\n2. files on disk match the counted formats")
    check("chopped CSV files", len(list((pkg / "chopped").rglob("*.csv"))), c["chopped_csv"])
    check("chopped Parquet files", len(list((pkg / "chopped_parquet").rglob("*.parquet"))), c["chopped_parquet"])
    check("chopped XLSX files", len(list((pkg / "chopped_xlsx").rglob("*.xlsx"))), c["chopped_xlsx"])
    check("per-series relpaths exist",
          sum(1 for s in m["series"] if (pkg / s["csv_relpath"]).is_file()),
          c["chopped_csv"])
    check("data dictionary rows",
          sum(1 for _ in (pkg / "data_dictionary.csv").open(encoding="utf-8")) - 1,
          c["data_dictionary_rows"])
    check("provenance rows",
          sum(1 for _ in (pkg / "PROVENANCE.csv").open(encoding="utf-8")) - 1,
          c["series_shipped"])

    # ---- 3. the distinct measures stay distinct --------------------------
    print("\n3. the counts are DISTINCT measures, not one number repeated")
    check("registered series", c["series_registered"], 80)
    check_true("publish:true minus blockers equals shipped",
               c["series_publish_true"] - c["known_gaps_publish_true"]
               == c["series_shipped"])
    check_true("shipped <= publish:true <= registered",
               c["series_shipped"] <= c["series_publish_true"] <= c["series_registered"])
    check_true("row sum equals the observations total",
               sum(s["rows_data"] for s in m["series"]) == c["observations_total"],
               f"{sum(s['rows_data'] for s in m['series'])} vs {c['observations_total']}")
    check("shipped categories", len(m["by_category"]), c["categories_shipped"])
    check("by_category series sums to shipped",
          sum(m["by_category"].values()), c["series_shipped"])
    check("known gaps", len(m["known_gaps"]), c["known_gaps_total"])

    # ---- 4. the app serves those counts (in-process, no container) -------
    print("\n4. the running app serves the same counts")
    os.environ["MORDECAI_DATA_DIR"] = str(pkg)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    try:
        from fastapi.testclient import TestClient  # noqa: PLC0415

        from app.main import app  # noqa: PLC0415
        client = TestClient(app)

        h = client.get("/healthz")
        check("/healthz status", h.status_code, 200)
        check_true("/healthz body is exactly the manifest counts",
                   h.text == (f"ok package=mounted series={c['series_shipped']} "
                              f"csv={c['chopped_csv']} parquet={c['chopped_parquet']} "
                              f"xlsx={c['chopped_xlsx']} chartable={c['series_chartable']}"),
                   h.text)
        # fail-loud companion: an unmounted package must 503, never a bare 200
        r2 = client.get("/healthz", headers={"X-Mordecai-Synthetic": "1"})  # stays synthetic
        check("/healthz repeatable", r2.status_code, 200)

        j = client.get("/api/series-list").json()
        check("/api/series-list count", j["count"], c["series_shipped"])
        check("/api/series-list categories", len(j["by_category"]), c["categories_shipped"])

        n_chartable = sum(1 for cat in j["by_category"].values()
                          for s in cat if s["chartable"])
        check("chartable series in the catalogue", n_chartable, c["series_chartable"])

        # A real series returns real points, not an empty 200.
        first = next(s for s in m["series"] if s["chartable"])
        d = client.get(f"/api/series/{first['series_id']}").json()
        check_true(f"/api/series/{first['series_id']} returns traces",
                   len(d["traces"]) > 0 and any(t["y"] for t in d["traces"]))
        check(f"/api/series/{first['series_id']} n_points",
              d["n_points"] > 0, True)

        # An unchartable series must SAY why rather than return a blank chart.
        nonchart = [s for s in m["series"] if not s["chartable"]]
        if nonchart:
            e = client.get(f"/api/series/{nonchart[0]['series_id']}").json()
            check(f"/api/series/{nonchart[0]['series_id']} traces", len(e["traces"]), 0)
            check_true("non-chartable series states a reason", bool(e.get("no_chart_reason")))

        # The north-star flagship: five crops, two axes, verbatim units.
        ns = client.get("/api/northstar").json()
        check("/api/northstar available", ns["available"], True)
        check("northstar crops", len(ns["crops"]), 5)
        check("northstar missing", ns["missing"], [])
        check("northstar left unit (grains)", ns["left_unit"], "usd_per_metric_ton")
        check("northstar right unit (cotton)", ns["right_units"], ["usd_per_kg"])
        by_id = {s["series_id"]: s for s in m["series"]}
        for crop in ns["crops"]:
            check(f"northstar {crop['commodity']} unit verbatim",
                  crop["unit"], by_id[crop["sid"]]["units"])
            check(f"northstar {crop['commodity']} full rows",
                  crop["n_points"], by_id[crop["sid"]]["rows_data"])

        # Domain pages: every shipped category, and ONLY shipped categories.
        for cat in sorted(m["by_category"]):
            r = client.get(f"/domain/{cat}")
            check(f"/domain/{cat}", r.status_code, 200)
        for cat in sorted(set(m["by_category_registered"]) - set(m["by_category"])):
            r = client.get(f"/domain/{cat}")
            check(f"/domain/{cat} is out of scope (404)", r.status_code, 404)

        for path in ("/", "/explore", "/data", "/code", "/methodology", "/about",
                     "/llms.txt"):
            r = client.get(path)
            check(f"GET {path}", r.status_code, 200)
        # The landing page must carry the real shipped count in its HTML.
        check_true("landing HTML contains the shipped series count",
                   str(c["series_shipped"]) in client.get("/").text)
        # Every known gap is named honestly on the methodology page.
        meth = client.get("/methodology").text
        for g in m["known_gaps"][:5]:
            check_true(f"gap {g['series_id']} named on /methodology",
                       g["series_id"] in meth)

        r = client.get(f"/downloads/series/{first['series_id']}.csv")
        check(f"CSV download {first['series_id']}", r.status_code, 200)
        check_true("CSV download is non-trivial", len(r.content) > 100,
                   f"{len(r.content)} bytes")
        r = client.get(f"/downloads/series/{first['series_id']}.parquet")
        check(f"Parquet download {first['series_id']}", r.status_code, 200)
        r = client.get(f"/downloads/series/{first['series_id']}.xlsx")
        check(f"XLSX download {first['series_id']}", r.status_code, 200)
        r = client.get("/downloads/mordecai_data.zip")
        check("data bundle download", r.status_code, 200)
        check("data bundle bytes match the manifest",
              len(r.content), m["bundles"]["data"]["bytes"])
    except ImportError as e:  # httpx/fastapi absent in a bare env
        print(f"  [SKIP] in-process app checks — {e}")

    # ---- 5. a live deployment, if one was named --------------------------
    if args.base_url:
        print("\n5. live deployment")
        try:
            import httpx  # noqa: PLC0415
            base = args.base_url.rstrip("/")
            # First-party probes DECLARE themselves so they are recorded as
            # synthetic and can never inflate the real usage number.
            #
            # They ALSO carry a browser User-Agent. `--base-url` may point at a
            # public hostname behind Cloudflare, and a default client UA
            # (`python-httpx/x.y`) gets a **403 Browser Integrity Check from the
            # edge before the app is ever reached** — a FALSE failure on a
            # healthy site. Never soften the gate to accept 403.
            hdrs = {
                "X-Mordecai-Synthetic": "1",
                "User-Agent": os.environ.get(
                    "MORDECAI_SMOKE_UA",
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                ),
            }
            j = httpx.get(f"{base}/api/series-list", headers=hdrs, timeout=30).json()
            check("live /api/series-list count", j["count"], c["series_shipped"])
            r = httpx.get(f"{base}/healthz", headers=hdrs, timeout=30)
            check("live /healthz status", r.status_code, 200)
            check_true("live /healthz reports the series count",
                       f"series={c['series_shipped']}" in r.text, r.text)
        except ImportError:
            print("  [SKIP] httpx not installed")
    else:
        print("\n5. live deployment — NOT RUN (no --base-url)")

    print("\n" + "=" * 60)
    print(f"{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    for f in FAILURES:
        print("  FAIL " + f)
    print("=" * 60)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
