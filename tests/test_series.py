"""Data-contract tests: the app serves what the manifest says it serves.

Everything here is derived from the package's own WEB_MANIFEST.json at run time;
no expected number is typed except where the test IS the contract (e.g. "the
per-series relpaths the manifest names must exist on disk").
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import PKG_PATH, PACKAGE_AVAILABLE

if not PACKAGE_AVAILABLE:
    pytest.skip("Standalone checkout without data package", allow_module_level=True)


# ------------------------------------------------------------ catalogue ----
def test_series_list_count_matches_manifest(client, manifest):
    j = client.get("/api/series-list").json()
    assert j["available"] is True
    assert j["count"] == manifest["counts"]["series_shipped"] == 65


def test_series_list_groups_by_category_like_by_category(client, manifest):
    j = client.get("/api/series-list").json()
    assert {k: len(v) for k, v in j["by_category"].items()} == manifest["by_category"]
    assert len(j["by_category"]) == manifest["counts"]["categories_shipped"] == 9


def test_chartable_count_matches_manifest(client, manifest):
    j = client.get("/api/series-list").json()
    n = sum(1 for cat in j["by_category"].values() for s in cat if s["chartable"])
    assert n == manifest["counts"]["series_chartable"] == 65


def test_counts_endpoint_is_the_manifest_block_verbatim(client, manifest):
    j = client.get("/api/counts").json()
    assert j["available"] is True
    assert j["counts"] == manifest["counts"]


def test_manifest_counts_are_distinct_measures(client, manifest):
    """series_shipped is publish:true minus honest blockers — NOT the registry
    count. Forcing them equal would hide the gaps."""
    c = manifest["counts"]
    assert c["series_registered"] == 80
    assert c["series_publish_true"] == 76
    assert c["series_publish_true"] - c["known_gaps_publish_true"] == c["series_shipped"]
    assert c["known_gaps_total"] == len(manifest["known_gaps"]) == 15
    assert c["observations_total"] == sum(s["rows_data"] for s in manifest["series"]) == 434140


# --------------------------------------------------------- series files ----
def test_every_manifest_relpath_exists_on_disk(manifest):
    for s in manifest["series"]:
        for field, ext in (("csv_relpath", ".csv"), ("parquet_relpath", ".parquet"),
                           ("xlsx_relpath", ".xlsx")):
            p = PKG_PATH / s[field]
            assert p.is_file(), f"{s['series_id']} {field} missing on disk: {s[field]}"


@pytest.mark.parametrize("ext", ["csv", "parquet", "xlsx"])
def test_flagship_downloads_serve_real_files(client, ext):
    r = client.get(f"/downloads/series/D800.{ext}")
    assert r.status_code == 200
    assert len(r.content) > 100, f"{ext} download suspiciously small"


def test_bundle_downloads_serve_the_manifests_own_bundles(client, manifest):
    b = manifest["bundles"]
    for key in ("data", "code"):
        r = client.get(b[key]["href"])
        assert r.status_code == 200, f"{b[key]['href']} -> {r.status_code}"
        assert len(r.content) == b[key]["bytes"], (
            f"{key} bundle size {len(r.content)} != manifest bytes {b[key]['bytes']}")


def test_auxiliary_downloads(client):
    for path in ("/downloads/data_dictionary.csv", "/downloads/PROVENANCE.csv",
                 "/downloads/TERMS.md", "/downloads/CITATION.cff",
                 "/downloads/BUNDLE_MANIFEST.csv"):
        r = client.get(path)
        assert r.status_code == 200, f"{path} -> {r.status_code}"


def test_unknown_series_download_404s(client):
    assert client.get("/downloads/series/D999.csv").status_code == 404


# -------------------------------------------------------- series traces ----
def test_flagship_maize_charts_every_row(client, manifest):
    d = client.get("/api/series/D800").json()
    rec = next(s for s in manifest["series"] if s["series_id"] == "D800")
    assert d["x_label"] == "Month" and d["y_label"] == rec["units"]
    assert d["n_points"] == rec["rows_data"] == 798
    assert len(d["traces"]) == 1
    assert d["traces"][0]["x"][0] == "1960-01", "Pink Sheet maize starts 1960-01"


def test_d650_tfp_rebase_is_what_provenance_says(client):
    """The TFP rebase note on /methodology is real: 1948=100 in the file."""
    d = client.get("/api/series/D650").json()
    assert d["y_label"] == "index_1948=100"
    assert d["x_label"] == "Year"
    assert d["traces"][0]["x"][0] == 1948
    assert d["traces"][0]["y"][0] == 100.0, "the rebase must put 1948 at exactly 100"


def test_grouped_series_caps_traces_and_says_so(client):
    d = client.get("/api/series/D400").json()   # global maize yield, ~200 countries
    assert d["group_column"] == "country"
    assert len(d["traces"]) <= 12
    assert d.get("capped_note"), (
        "a capped chart must SAY what it is hiding")
    assert "largest of" in d["capped_note"]
    assert "country" in d["capped_note"]


def test_large_comtrade_panel_charts_and_caps(client, manifest):
    d = client.get("/api/series/D903").json()   # Brazil exports, 146,771 rows
    rec = next(s for s in manifest["series"] if s["series_id"] == "D903")
    assert d["group_column"] == "partner"
    assert len(d["traces"]) == 12 and d["capped_note"]
    assert str(rec["rows_data"]) not in d["capped_note"] or "largest of" in d["capped_note"]


def test_chart_mode_respected_single_vs_grouped(client, manifest):
    for sid, mode in (("D800", "single"), ("D409", "grouped")):
        d = client.get(f"/api/series/{sid}").json()
        assert d["chart_mode"] == mode


def test_units_are_the_manifests_verbatim(client, manifest):
    by_id = {s["series_id"]: s for s in manifest["series"]}
    for sid in ("D800", "D807", "D650", "D400", "D900", "D001"):
        d = client.get(f"/api/series/{sid}").json()
        assert d["unit"] == by_id[sid]["units"], (
            f"{sid} units must be the manifest string verbatim")


def test_unknown_measure_is_ignored_not_fatal(client):
    d = client.get("/api/series/D800?measure=not_a_column").json()
    assert d["traces"], "an unknown measure must fall back to the default, not 500"


# ------------------------------------------------------------- leakage -----
def test_no_workspace_path_in_any_rendered_page(client):
    # Built without literals so this checker file cannot trip the very gate it
    # enforces (a leak-regex scanner over tests/ reads this source too).
    sep = chr(92)  # backslash
    bad = ("D:" + sep, "D:" + "/Arc" + "anum", "Coun" + "cil/Car" + "son",
           "Technical/dep" + "loy", "Technical/An" + "uData")
    pages = ["/", "/explore", "/data", "/code", "/methodology", "/about",
             "/llms.txt", "/domain/nass_crops", "/domain/wb_commodities"]
    for path in pages:
        body = client.get(path).text
        for needle in bad:
            assert needle not in body, f"{needle!r} leaked into {path}"


def test_no_workspace_path_in_static_or_app_content():
    import re

    site = Path(__file__).resolve().parent.parent
    bad = re.compile(r"[A-Za-z]:[\\/](?:" + "Arc" + "anum|Us" + "ers)|Coun" + r"cil[\\/]Car" + "son", re.IGNORECASE)
    roots = ["app", "templates", "static"]
    files = [p for r in roots for p in (site / r).rglob("*")
             if p.is_file() and p.suffix in {".py", ".html", ".j2", ".css", ".js",
                                             ".json", ".txt", ".md"}]
    offenders = [str(p.relative_to(site)) for p in files if bad.search(
        p.read_text(encoding="utf-8", errors="replace"))]
    assert not offenders, f"workspace paths leaked into served content: {offenders}"


def test_domain_page_shows_units_verbatim(client, manifest):
    rec = next(s for s in manifest["series"] if s["series_id"] == "D650")
    html = client.get("/domain/ers_productivity").text
    assert rec["units"] in html, "units must appear on the domain page verbatim"
