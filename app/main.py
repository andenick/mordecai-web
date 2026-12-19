"""Mordecai — Agriculture: crops, commodities, farm income & trade
(agriculture.heterodata.org).

FastAPI + Jinja blueprint site on the Arcanum Site Kit, served by gunicorn with
``-k uvicorn.workers.UvicornWorker`` (a sync WSGI worker against an ASGI app
returns HTTP 500 on EVERY route, including /healthz).

Every number rendered by these routes comes from the mounted Anu web package's
own ``WEB_MANIFEST.json`` via ``app/package.py`` — never from a literal in a
template. The data root is resolved in exactly one module; see
``app/package.py``'s header for why (a sibling-site defect: HTTP 200 on every route
while the site served nothing).

ROUTE SET (SITE_SPEC page inventory): the rachel scaffold set with study pages
rewired to DOMAIN pages — ``/domain/<category>`` for each of the 9 shipped
registry categories (manifest ``by_category`` keys). A category that registered
series but shipped none (ers_food_prices, imf_commodities, fas_gats) has no
page: its gaps are named on /methodology from ``known_gaps`` instead.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import chrome                       # ASK shared-chrome context processor
from app import package                      # THE data-root resolver (single source)
from app import telemetry as mordecai_telemetry  # Telemetry Standard §4
from app.data_api import router as data_router
from app.downloads import router as downloads_router

BASE = Path(__file__).resolve().parent          # app/
PROJECT = BASE.parent                            # deploy/mordecai/
STATIC = PROJECT / "static"

app = FastAPI(title="Mordecai - Agriculture & Food Systems")

# Layer-3 usage events into $CARSON_TELEMETRY_DB on the mordecai_telemetry named
# volume that telemetry-dash mounts read-only for /kpis. service="mordecai" tags
# real traffic; our own probes are tagged "mordecai-synthetic" so Uptime Kuma
# monitors and a 30 s healthcheck can never inflate it. See app/telemetry.py.
TELEMETRY_ON = mordecai_telemetry.install(app)

app.include_router(data_router)
app.include_router(downloads_router)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
templates = Jinja2Templates(
    directory=str(PROJECT / "templates"),
    context_processors=[chrome.ark_context],
)


def _ctx() -> dict:
    return {"meta": package.meta()}


@app.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    return templates.TemplateResponse(
        request, "landing.html",
        {**_ctx(), "categories": package.categories()})


@app.get("/explore", response_class=HTMLResponse)
async def explore(request: Request):
    # default_sid is validated against the manifest (D5: a default chart on load).
    # The north-star commodity price-cycle explorer is rendered as the featured
    # artifact; everything chartable is reachable below it.
    idx = package.series_index()
    northstar = {}
    for rec in idx.values():
        if rec.get("category") == "wb_commodities":
            northstar[(rec.get("commodity") or "").lower()] = rec
    return templates.TemplateResponse(
        request, "explore.html",
        {**_ctx(), "default_sid": package.default_series(),
         "northstar": northstar})


@app.get("/domain/{category}", response_class=HTMLResponse)
async def domain(request: Request, category: str):
    """One domain page per shipped registry category, listing exactly that
    category's series.

    The category record, its series, their row counts and their sources all
    come from the manifest. The URL axis is the registry category key VERBATIM
    (nass_crops, wb_commodities, …) — no slug derivation to drift. Only the
    9 categories present in ``by_category`` get pages (rs3 pattern); anything
    else is a 404, including registered-but-blocked categories whose gaps are
    named on /methodology instead.
    """
    cat = package.category_by_key(category)
    if cat is None:
        raise HTTPException(404, f"unknown category {category}")
    series = package.series_for_category(category)
    return templates.TemplateResponse(
        request, "domain.html",
        {**_ctx(), "cat": cat, "cat_series": series})


@app.get("/data", response_class=HTMLResponse)
async def data(request: Request):
    return templates.TemplateResponse(request, "data.html", _ctx())


@app.get("/code", response_class=HTMLResponse)
async def code(request: Request):
    return templates.TemplateResponse(request, "code.html", _ctx())


@app.get("/methodology", response_class=HTMLResponse)
async def methodology(request: Request):
    return templates.TemplateResponse(
        request, "methodology.html",
        {**_ctx(), "categories": package.categories(),
         "gaps": package.known_gaps(),
         "prov_l09": package.provenance_for("D800"),
         "prov_d650": package.provenance_for("D650")})


@app.get("/about", response_class=HTMLResponse)
async def about(request: Request):
    return templates.TemplateResponse(
        request, "about.html",
        {**_ctx(), "categories": package.categories()})


@app.get("/healthz", response_class=PlainTextResponse)
async def healthz():
    """Liveness AND data-mount readiness.

    A 200 that only proves the process is up is what let a sibling site look healthy while
    serving an empty catalogue. This reports the mount state and the series count
    in the body, so a smoke test can assert a COUNT rather than a status code.
    """
    m = package.meta()
    if not m.get("available"):
        return PlainTextResponse("degraded package=unmounted series=0", status_code=503)
    c = m["counts"]
    return (f"ok package=mounted series={c['series_shipped']} "
            f"csv={c['chopped_csv']} parquet={c['chopped_parquet']} "
            f"xlsx={c['chopped_xlsx']} chartable={c['series_chartable']}")


@app.post("/__track", response_class=PlainTextResponse, status_code=204)
async def track():
    """First-party click beacon target for ark-track.js / ark-triad.js.

    It intentionally does nothing beyond returning 204: the Layer-3 middleware
    already records one ``usage_events`` row for THIS request, so a triad click
    is counted once, under service="mordecai", with no second store to reconcile.
    The endpoint exists so the beacon does not 404 — a beacon firing into a 404
    is indistinguishable, in the logs, from a beacon that is not firing at all.
    """
    return PlainTextResponse("", status_code=204)


@app.get("/llms.txt", response_class=PlainTextResponse)
async def llms_txt():
    p = package.LLMS_TXT
    if not p.is_file():
        return ""
    # P10/P11: the package-authored llms.txt names internal tree paths inside
    # its known-gap lines (e.g. where a registry file lives). Those prefixes are
    # stripped to the file basename at the SERVE boundary — every fact, count
    # and download URL is carried unchanged. (The upstream fix belongs in the
    # package builder; the site must not leak internal trees meanwhile.)
    return package.sanitize_reason(p.read_text(encoding="utf-8"))
