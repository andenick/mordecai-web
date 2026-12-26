"""Structural regressions that have each already shipped somewhere in this estate.

Adapted from a sibling-site scaffold's suite (which inherits
sibling-site lessons). Every test here corresponds to a real,
named defect. They run offline against the shipped tree — the point is that
the class of bug cannot come back quietly.

    pytest tests/ -q
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent
APP = SITE / "app"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# ERW-2 (sibling site, 2026-07-28): app/main.py honoured the env var, app/data_api.py
# hardcoded a workstation path. Every route returned HTTP 200 and the site
# served NOTHING. The fix there was "keep the two lines identical"; the fix here
# is that there is only ever one line.
# --------------------------------------------------------------------------
def test_data_root_resolved_in_exactly_one_module():
    hits = [p.name for p in APP.glob("*.py") if "MORDECAI_DATA_DIR" in _read(p)]
    assert hits == ["package.py"], (
        "the data root must be resolved ONLY in app/package.py; found in "
        f"{hits}. This is defect ERW-2."
    )


def test_every_module_that_needs_the_package_imports_the_single_source():
    for name in ("main.py", "data_api.py", "downloads.py"):
        src = _read(APP / name)
        assert "from app import package" in src, (
            f"app/{name} must import the shared resolver, not build its own path"
        )


def test_no_absolute_workspace_path_anywhere_shipped():
    """P10/P11 FAIL-severity: a workspace absolute path in a shipped file."""
    bad = re.compile(r"[A-Za-z]:[\\/](?:" + "Arc" + "anum|Us" + "ers)", re.IGNORECASE)
    roots = ["app", "templates", "tools", "tests"]
    files = [p for r in roots for p in (SITE / r).rglob("*")
             if p.is_file() and p.suffix in {".py", ".html", ".j2", ".css", ".js", ".txt"}]
    files += [SITE / "Dockerfile", SITE / "docker-compose.yml",
              SITE / ".env.example", SITE / ".dockerignore", SITE / "README.md"]
    offenders = [str(p.relative_to(SITE)) for p in files
                 if p.is_file() and bad.search(_read(p))]
    assert not offenders, f"absolute workspace paths in shipped files: {offenders}"


def test_no_workspace_tree_names_in_served_content():
    """No workspace-internal tree names in anything
    the app serves: app/, templates/, static/."""
    bad = re.compile("Coun" + r"cil[\\/]Car" + "son|Tech" + r"nical[\\/]dep" + "loy")
    roots = ["app", "templates", "static"]
    files = [p for r in roots for p in (SITE / r).rglob("*")
             if p.is_file() and p.suffix in {".py", ".html", ".j2", ".css", ".js",
                                             ".json", ".txt"}]
    offenders = [str(p.relative_to(SITE)) for p in files if bad.search(_read(p))]
    assert not offenders, f"workspace-internal tree references in served files: {offenders}"


def test_default_package_path_is_the_container_mount():
    src = _read(APP / "package.py")
    assert 'DEFAULT = "/data/Mordecai_Web_v1.0.0"' in src, (
        "the fallback must be the CONTAINER mount, never a workstation path — a "
        "wrong default is how ERW-2 stayed invisible"
    )


# --------------------------------------------------------------------------
# sibling-site deploy health gate, 2026-07-28: gunicorn's default sync WSGI worker
# against an ASGI app returns HTTP 500 on EVERY route, including /healthz.
# --------------------------------------------------------------------------
def test_dockerfile_uses_the_uvicorn_worker():
    df = _read(SITE / "Dockerfile")
    assert "uvicorn.workers.UvicornWorker" in df
    assert '"-k", "uvicorn.workers.UvicornWorker"' in df


def test_dockerfile_exposed_port_matches_compose_and_cmd():
    df = _read(SITE / "Dockerfile")
    dc = _read(SITE / "docker-compose.yml")
    assert "EXPOSE 8102" in df
    assert "0.0.0.0:8102" in df
    assert '- "8102"' in dc
    assert "localhost:8102/healthz" in dc


def test_port_8102_is_unique_across_the_deploy_trees():
    """The plan requires :8102 to be mordecai's alone. Sibling trees must not
    grow a second user of the port (silently colliding in the ingress map).

    Deploy-time check: only meaningful where the sibling deploy trees exist.
    In a standalone clone (public repo) there are no siblings, so skip."""
    deploy = SITE.parent
    if not (deploy / "rachel" / "docker-compose.yml").exists():
        import pytest
        pytest.skip("sibling deploy trees not present (standalone clone)")
    users = []
    for dc in sorted(deploy.glob("*/docker-compose.yml")):
        if ":8102" in _read(dc):
            users.append(dc.parent.name)
    assert users == ["mordecai"], f"port 8102 must be mordecai's alone; found {users}"


# --------------------------------------------------------------------------
# a sibling site (until 2026-07-29): a guarded telemetry import let the site ship
# with telemetry silently disabled from launch.
# --------------------------------------------------------------------------
def test_telemetry_import_is_hard_not_guarded():
    src = _read(APP / "telemetry.py")
    i = src.index("from carson_telemetry import telemetry")
    before = src[:i]
    # the import must not sit inside a try block
    assert not re.search(r"\btry\s*:\s*$", before.rstrip().split("\n")[-1] if before.strip() else ""), \
        "the carson_telemetry import must not be guarded"
    assert "except ImportError" not in src.split("def install")[0], \
        "no ImportError guard may wrap the telemetry import"


def test_dockerignore_does_not_filter_vendor():
    di = _read(SITE / ".dockerignore")
    lines = [ln.strip() for ln in di.splitlines()
             if ln.strip() and not ln.strip().startswith("#")]
    assert not any(ln.rstrip("/") == "vendor" for ln in lines), (
        "vendor/ must reach the build context — filtering it is how a site ships "
        "un-instrumented"
    )


def test_vendored_telemetry_package_is_present():
    pkg = SITE / "vendor" / "carson-telemetry" / "src" / "carson_telemetry"
    assert (pkg / "__init__.py").is_file()
    assert (pkg / "asgi.py").is_file()
    assert "ASGIMiddleware" in _read(pkg / "__init__.py")


def test_vendored_site_kit_provenance_is_kept():
    assert (SITE / "static" / "_shared" / "VENDORED_FROM.txt").is_file(), (
        "the vendored Arcanum Site Kit must keep its VENDORED_FROM.txt provenance"
    )


# --------------------------------------------------------------------------
# a prior finding T1 (nycvisualizer): 169 of 173 observed user-agents were the
# site's own canary. And the 2026-07-29 correction: curl/wget are REAL
# third-party consumers, not our noise.
# --------------------------------------------------------------------------
def test_synthetic_markers_do_not_include_curl_or_wget():
    src = _read(APP / "telemetry.py")
    markers = src.split("_SYNTHETIC_UA_MARKERS = (")[1].split(")")[0]
    assert "curl" not in markers, (
        "curl is a genuine third-party API consumer — the audience /llms.txt "
        "exists to serve. Removed estate-wide 2026-07-29."
    )
    assert "wget" not in markers


def test_service_names_are_split():
    src = _read(APP / "telemetry.py")
    assert 'SERVICE_REAL = "mordecai"' in src
    assert 'SERVICE_SYNTHETIC = "mordecai-synthetic"' in src
    assert b"x-mordecai-synthetic" in src.encode()


def test_no_browser_permission_api_anywhere():
    """The site serves only — no notification/geolocation/camera/mic requests.

    ``plotly.min.js`` is excluded: it is the kit's vendored OFFLINE charting
    library, and its bundled geo helpers merely *name* such APIs — the site
    never calls them. Everything the site AUTHORS must stay clean.
    """
    bad = re.compile(
        r"Notification\.|geolocation|getUserMedia|navigator\.mediaDevices|"
        r"requestMIDIAccess|deviceOrientation|permissions\.query", re.IGNORECASE)
    roots = ["app", "templates", "static"]
    files = [p for r in roots for p in (SITE / r).rglob("*")
             if p.is_file() and p.suffix in {".py", ".html", ".j2", ".js"}
             and p.name != "plotly.min.js"]
    offenders = [str(p.relative_to(SITE)) for p in files if bad.search(_read(p))]
    assert not offenders, f"browser-permission APIs in shipped files: {offenders}"


# --------------------------------------------------------------------------
# Routing: there is no `caddy` router and no `carson-net` on the box
# (the estate ingress map, verified over SSH 2026-07-28).
# --------------------------------------------------------------------------
def test_compose_targets_the_real_network_and_no_phantom_router():
    dc = _read(SITE / "docker-compose.yml")
    # Comment lines are allowed to NAME the phantoms (that is how the correction
    # travels); only live YAML must be clean of them.
    live = "\n".join(ln for ln in dc.splitlines()
                     if ln.strip() and not ln.strip().startswith("#"))
    assert "homelab_default" in live
    assert "carson-net" not in live
    assert "caddy" not in live
    assert "ports:" not in live, "no host ports may be published"
    assert "restart: unless-stopped" in live


def test_compose_data_dir_has_no_default():
    dc = _read(SITE / "docker-compose.yml")
    assert "${MORDECAI_DATA_DIR:?" in dc, (
        "the mount must fail loudly when unset — `:-` with a default would "
        "silently mount the wrong thing"
    )
    assert (SITE / ".env.example").is_file()


def test_compose_declares_limits_and_healthcheck():
    dc = _read(SITE / "docker-compose.yml")
    live = "\n".join(ln for ln in dc.splitlines()
                     if ln.strip() and not ln.strip().startswith("#"))
    for token in ("mem_limit: 1g", "mem_reservation: 256m", 'cpus: "1.0"',
                  "pids_limit: 256", "healthcheck:"):
        assert token in live, f"compose must declare {token} (the estate resource policy)"
    assert "interval: 30s" in live and "timeout: 5s" in live


# --------------------------------------------------------------------------
# DOWNLOAD_AND_FORMATS_STANDARD.md: CSV / XLSX / Parquet, never JSON as a data
# offering.
# --------------------------------------------------------------------------
@pytest.mark.parametrize("tpl", sorted(p.name for p in (SITE / "templates").glob("*.html")))
def test_no_json_offered_as_a_data_download(tpl):
    html = _read(SITE / "templates" / tpl)
    for href in re.findall(r'href="([^"]+)"', html):
        if href.lower().endswith(".json"):
            assert href.lower().startswith("/metadata/"), (
                f"{tpl} links {href} — JSON is only permitted under /metadata/"
            )
    assert 'data-cdf-format="json"' not in html
    assert 'data-format="json"' not in html


def test_downloads_offer_all_three_formats():
    src = _read(APP / "downloads.py")
    for ext in (".csv", ".xlsx", ".parquet"):
        assert f"{{sid}}{ext}" in src


# --------------------------------------------------------------------------
# The chrome context processor must find the ecosystem manifest. A sibling site's copy
# looked under app/static/ (which does not exist) and silently rendered an EMPTY
# ecosystem: no switcher entries and no cdf block for the triad.
# --------------------------------------------------------------------------
def test_chrome_finds_the_ecosystem_manifest():
    from app import chrome  # noqa: PLC0415
    assert chrome.ECO_PATH.is_file(), f"ecosystem.json not at {chrome.ECO_PATH}"
    eco = chrome._load_ecosystem()
    assert eco.get("sites"), "ecosystem parsed but empty"


def test_this_site_has_an_ecosystem_entry_with_a_cdf_block():
    from app import chrome  # noqa: PLC0415
    entry = chrome.site_entry()
    assert entry, "no `mordecai` entry in the vendored ecosystem.json"
    assert entry["accent"] == "#78350f", "SITE_SPEC accent must reach the ecosystem entry"
    cdf = entry.get("cdf")
    assert cdf, "no cdf block — the Research Triad would render nothing"
    for k in ("data", "code", "outputs"):
        assert cdf.get(k, {}).get("href"), f"cdf.{k}.href missing"
    assert "json" not in [f.lower() for f in cdf["data"].get("formats", [])]
    # The cdf bundle hrefs must match what downloads.py actually serves.
    assert cdf["data"]["href"] == "/downloads/mordecai_data.zip"
    assert cdf["code"]["href"] == "/downloads/mordecai_code.zip"


def test_ecosystem_size_label_matches_the_package_bundle_bytes():
    """The vendored cdf size label is derived from the manifest bundle bytes
    (13,792,309 → 13.8 MB), never typed from memory."""
    import json

    eco = json.loads(_read(SITE / "static" / "_shared" / "ecosystem.json"))
    entry = next(s for s in eco["sites"] if s["key"] == "mordecai")
    mb = entry["cdf"]["data"]["size"]
    assert mb.endswith(" MB")
    # the label must round-trip to within one label step of the real byte count
    labelled = float(mb.split()[0]) * 1e6
    from tests.conftest import MANIFEST, PACKAGE_AVAILABLE  # noqa: PLC0415
    if not PACKAGE_AVAILABLE:
        pytest.skip("Bundle size comparison requires the mounted data package")

    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    real = m["bundles"]["data"]["bytes"]
    assert abs(labelled - real) <= 0.05 * 1e6, (
        f"cdf size label {mb} too far from manifest bytes {real}")


# --------------------------------------------------------------------------
# D9 is a HARD gate: the footer must carry BOTH anchors on every page.
# D13 check (c): an action footer on EVERY page.
# --------------------------------------------------------------------------
def test_base_template_includes_the_action_footer():
    base = _read(SITE / "templates" / "base.html")
    assert "_shared/action-footer.html" in base


def test_action_footer_carries_both_anchors():
    foot = _read(SITE / "templates" / "_shared" / "action-footer.html")
    assert "heterodata.org" in foot and "nickanderson.us" in foot
    assert "ark-action-footer" in foot


def test_landing_renders_the_triad_server_side():
    landing = _read(SITE / "templates" / "landing.html")
    assert "adapters/jinja_triad.html.j2" in landing, (
        "the triad must be server-rendered: check_cdf --mode tree reads HTML, and "
        "a JS-hydrated triad is invisible to it (and to a no-JS visitor)"
    )


def test_accent_is_pinned_once_in_the_theme_override():
    css = _read(SITE / "static" / "_shared" / "theme.css")
    assert "--ark-accent: #78350f" in css, "SITE_SPEC accent #78350f must be pinned"
    assert "#0c4a6e" not in css, "the rachel accent must not survive the rebrand"
    assert "#1d4ed8" not in css, "the previous accent must not survive the rebrand"


def test_no_rachel_branding_survives_the_rebrand():
    """The scaffold was copied from rachel; every OPERATIONAL token must be
    rebranded. (Prose that MENTIONS the sibling Rachel site — the trio
    cross-link on /about, scaffold credits in comments — is legitimate and
    stays; what must not survive is anything that still operates under the
    rachel name: env vars, service labels, headers, urls, zip names.)"""
    bad_tokens = (
        "RACHEL_DATA_DIR", "rachel-web", "rachel-synthetic", "X-Rachel-Synthetic",
        "rachel_data.zip", "rachel_code.zip", "rachel_", "Rachel_Web",
    )
    roots = ["app", "templates", "static"]
    offenders = []
    for r in roots:
        for p in (SITE / r).rglob("*"):
            if p.is_file() and p.suffix in {".py", ".html", ".j2", ".css", ".js"} \
                    and p.name != "plotly.min.js":
                src = _read(p)
                for tok in bad_tokens:
                    if tok in src:
                        offenders.append(f"{p.relative_to(SITE)}: {tok}")
    assert not offenders, f"rachel operational tokens left behind in: {offenders}"


# --------------------------------------------------------------------------
# SITE_SPEC: no spec means no defence against editorial drift (a sibling-site case).
# The mordecai spec predates this tree and must remain untouched by it.
# --------------------------------------------------------------------------
def test_site_spec_exists_and_carries_its_sections():
    spec = _read(SITE / "SITE_SPEC.md")
    for section in ("## Mission", "## North-star artifact", "## In scope",
                    "## Out of scope", "## Page inventory", "## Acceptance checklist"):
        assert section in spec, f"SITE_SPEC.md must carry {section}"
    assert "#78350f" in spec


def test_site_spec_is_not_the_scaffold_copy():
    """The spec was written for mordecai and must never be the rachel scaffold's."""
    spec = _read(SITE / "SITE_SPEC.md")
    assert "agriculture.heterodata.org" in spec
    assert "Ezekiel" in spec, "the spec's Ezekiel framing is the site's identity"
    assert "climate.heterodata.org" not in spec
