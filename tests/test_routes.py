"""Route-level behaviour against the REAL mounted package.

The healthz contract here is EXACT: the body is compared for string equality
against the counts block of the package's own WEB_MANIFEST.json. A 200 that
only proves the process is up is the estate's named failure mode (a sibling-site ERW-2);
these tests fail on it.
"""
from __future__ import annotations

import importlib

import pytest

from tests.conftest import MANIFEST, PACKAGE_AVAILABLE

if not PACKAGE_AVAILABLE:
    pytest.skip("Standalone checkout without data package", allow_module_level=True)


def _shipped_categories(manifest: dict) -> list[str]:
    return sorted(manifest["by_category"].keys())


def _registered_but_unshipped(manifest: dict) -> list[str]:
    return sorted(set(manifest["by_category_registered"])
                  - set(manifest["by_category"]))


# ---------------------------------------------------------------- healthz --
def test_healthz_body_is_exactly_the_manifest_counts(client, manifest):
    c = manifest["counts"]
    expected = (f"ok package=mounted series={c['series_shipped']} "
                f"csv={c['chopped_csv']} parquet={c['chopped_parquet']} "
                f"xlsx={c['chopped_xlsx']} chartable={c['series_chartable']}")
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.text == expected, (
        f"healthz body must equal the manifest counts exactly.\n"
        f"  observed: {r.text!r}\n  expected: {expected!r}"
    )


def test_healthz_known_shape_for_the_mordecai_package(client, manifest):
    """The accepted deployment body (SITE_SPEC acceptance, counts from the
    manifest — asserted against the manifest again, not typed from memory)."""
    c = manifest["counts"]
    assert (c["series_shipped"], c["chopped_csv"], c["chopped_parquet"],
            c["chopped_xlsx"], c["series_chartable"]) == (65, 65, 65, 65, 65)
    assert client.get("/healthz").text == (
        "ok package=mounted series=65 csv=65 parquet=65 xlsx=65 chartable=65")


def test_healthz_503_when_the_package_is_missing(tmp_path):
    """Fail-loud: an unmounted/empty package must 503, never a bare 200."""
    import os

    from fastapi.testclient import TestClient

    real = os.environ["MORDECAI_DATA_DIR"]
    os.environ["MORDECAI_DATA_DIR"] = str(tmp_path / "no_such_package")
    try:
        import app.package as pkg_mod

        importlib.reload(pkg_mod)  # rebind PKG to the missing dir
        from app.main import app  # same module object; reads pkg_mod at call time

        r = TestClient(app).get("/healthz")
        assert r.status_code == 503
        assert "degraded" in r.text and "package=unmounted" in r.text
    finally:
        os.environ["MORDECAI_DATA_DIR"] = real
        importlib.reload(pkg_mod)  # restore the real resolver for other tests


# ------------------------------------------------------------------ routes --
@pytest.mark.parametrize("path", [
    "/", "/explore", "/data", "/code", "/methodology", "/about",
    "/llms.txt", "/api/counts", "/api/series-list", "/api/northstar",
])
def test_core_routes_return_200(client, path):
    r = client.get(path)
    assert r.status_code == 200, f"{path} returned {r.status_code}"


def test_llms_txt_is_the_package_one(client, manifest):
    r = client.get("/llms.txt")
    assert "Mordecai" in r.text
    assert str(manifest["counts"]["series_shipped"]) in r.text


def test_track_beacon_returns_204(client):
    r = client.post("/__track")
    assert r.status_code == 204


def test_unknown_series_404s(client):
    assert client.get("/api/series/D999_does_not_exist").status_code == 404


# ------------------------------------------------------------ domain pages --
def test_every_shipped_category_has_a_domain_page(client, manifest):
    cats = _shipped_categories(manifest)
    assert len(cats) == manifest["counts"]["categories_shipped"] == 9
    for cat in cats:
        r = client.get(f"/domain/{cat}")
        assert r.status_code == 200, f"/domain/{cat} returned {r.status_code}"


@pytest.mark.parametrize("cat", _shipped_categories(
    __import__("json").loads(MANIFEST.read_text(encoding="utf-8"))))
def test_domain_page_lists_only_its_own_category_series(client, manifest, cat):
    """Each domain page shows exactly its category's series — every one of
    them, and no series from any other category."""
    r = client.get(f"/domain/{cat}")
    assert r.status_code == 200
    html = r.text
    own = [s["series_id"] for s in manifest["series"] if s["category"] == cat]
    others = [s["series_id"] for s in manifest["series"] if s["category"] != cat]
    assert own, f"category {cat} has no series in the manifest"
    for sid in own:
        assert sid in html, f"{sid} missing from /domain/{cat}"
    for sid in others:
        assert sid not in html, f"{sid} (category mismatch) leaked onto /domain/{cat}"
    # The page names its original sources, per the SITE_SPEC defer-to registry.
    for s in manifest["series"]:
        if s["category"] == cat:
            assert s["source"] in html, f"{cat}: source {s['source']} not named"
            break


@pytest.mark.parametrize("cat", _shipped_categories(
    __import__("json").loads(MANIFEST.read_text(encoding="utf-8"))))
def test_domain_pages_carry_the_disclaimer(client, cat):
    html = client.get(f"/domain/{cat}").text
    assert "not a substitute for the original source" in html
    assert "defer to the named original source" in html


def test_unknown_category_404s(client):
    assert client.get("/domain/no-such-category").status_code == 404


def test_registered_but_unshipped_categories_have_no_pages(client, manifest):
    """Scope enforcement (rs3 pattern): categories that registered series but
    shipped none (ers_food_prices, imf_commodities, fas_gats) are OFF the site
    — their gaps are named on /methodology instead, never as empty pages."""
    unshipped = _registered_but_unshipped(manifest)
    assert unshipped == ["ers_food_prices", "fas_gats", "imf_commodities"], (
        f"expected the three blocked categories, saw {unshipped}")
    for cat in unshipped:
        assert client.get(f"/domain/{cat}").status_code == 404, (
            f"{cat} shipped nothing — it must not have a domain page")
    # ...but the methodology page names every gap series honestly (reason
    # verbatim AFTER the P10/P11 sanitizer that strips internal tree prefixes).
    from markupsafe import escape

    from app.package import sanitize_reason

    meth = client.get("/methodology").text
    for g in manifest["known_gaps"]:
        assert g["series_id"] in meth, f"gap {g['series_id']} not named on /methodology"
        # Jinja autoescapes the table cell, so compare the ESCAPED form.
        assert str(escape(sanitize_reason(g["reason"]))) in meth, (
            f"gap {g['series_id']} reason not carried (sanitized verbatim)")
    # No internal tree reference may reach the page (the framework NAME
    # "AnuData" is legitimate; its paths are not).
    for bad_ref in ("Technical/AnuData", "Technical/", "AnuData/", "ANU_LEDGER"):
        assert bad_ref not in meth, f"internal reference {bad_ref!r} leaked"


# ------------------------------------------------------------ north-star ----
def test_explore_cites_all_five_flagship_crops_server_side(client, manifest):
    """The north-star artifact (SITE_SPEC) cites the five major-crop Pink Sheet
    series server-side, before any JavaScript runs."""
    html = client.get("/explore").text
    by_id = {s["series_id"]: s for s in manifest["series"]}
    flagship = [s for s in manifest["series"]
                if s["category"] == "wb_commodities"
                and s.get("commodity") in ("maize", "wheat", "rice",
                                           "soybeans", "cotton")]
    assert len(flagship) == 5, "expected exactly five flagship crops"
    for s in flagship:
        assert s["series_id"] in html, f"flagship {s['series_id']} not cited on /explore"
        assert by_id[s["series_id"]]["display_name"] in html


def test_northstar_api_returns_the_five_crops_on_two_axes(client, manifest):
    j = client.get("/api/northstar").json()
    assert j["available"] is True
    assert j["missing"] == []
    assert [c["commodity"] for c in j["crops"]] == [
        "maize", "wheat", "rice", "soybeans", "cotton"]
    by_id = {s["series_id"]: s for s in manifest["series"]}
    # Axis split BY MEASUREMENT from the units, never assumed:
    left = [c for c in j["crops"] if c["axis"] == "left"]
    right = [c for c in j["crops"] if c["axis"] == "right"]
    assert j["left_unit"] == "usd_per_metric_ton"
    assert len(left) == 4 and {c["unit"] for c in left} == {j["left_unit"]}
    assert j["right_units"] == ["usd_per_kg"]
    assert len(right) == 1 and right[0]["commodity"] == "cotton"
    # Units verbatim per crop, straight from the manifest records.
    for c in j["crops"]:
        assert c["unit"] == by_id[c["sid"]]["units"], (
            f"{c['sid']} unit must be the manifest string verbatim")
        assert c["x_label"] == "Month", "Pink Sheet monthly keys on date"
        assert c["n_points"] == by_id[c["sid"]]["rows_data"], (
            f"{c['sid']} must chart every data row")
        assert c["traces"] and any(v is not None for v in c["traces"][0]["y"])
        assert c["traces"][0]["x"][0].startswith("1960-01")
    # Nominal-price plausibility bounds (Pink Sheet historical range).
    maize = next(c for c in j["crops"] if c["commodity"] == "maize")
    m_y = [v for v in maize["traces"][0]["y"] if v is not None]
    assert m_y and 20 < max(m_y) < 600, f"maize USD/mt out of range: {max(m_y) if m_y else None}"
    cotton = right[0]
    c_y = [v for v in cotton["traces"][0]["y"] if v is not None]
    assert c_y and 0.2 < max(c_y) < 6, f"cotton USD/kg out of range: {max(c_y) if c_y else None}"
    # The units note explains the two-axis split without inventing a blend.
    assert "usd_per_metric_ton" in j["units_note"]
    assert "converted" in j["units_note"] or "no series is" in j["units_note"]


def test_northstar_503_when_no_flagship_crops(tmp_path):
    """Honest failure: a package without the flagship set says 503, never a
    half-drawn frame."""
    import os

    from fastapi.testclient import TestClient

    real = os.environ["MORDECAI_DATA_DIR"]
    os.environ["MORDECAI_DATA_DIR"] = str(tmp_path / "no_such_package")
    try:
        import app.package as pkg_mod

        importlib.reload(pkg_mod)
        from app.main import app

        r = TestClient(app).get("/api/northstar")
        assert r.status_code == 503
    finally:
        os.environ["MORDECAI_DATA_DIR"] = real
        importlib.reload(pkg_mod)
