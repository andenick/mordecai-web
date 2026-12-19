"""Layer-3 usage telemetry for mordecai (Telemetry Standard v1.0 §3/§4).

Copied from a sibling-site scaffold (the estate's canonical wiring) and renamed.
The logic is IDENTICAL — only the service labels, the synthetic header name and
the disable-env name changed.

WHY THIS FILE EXISTS
--------------------
A site with no ``carson_telemetry`` middleware writes no ``telemetry.db``, is
absent from the dashboard's ``/api/kpis``, and makes the one question the
instrumentation exists to answer — *is anyone actually using this?* —
**structurally unanswerable**. That is the nycvisualizer finding, and
it is what let **a sibling site** ship telemetry-disabled from its launch until
2026-07-29: its import was wrapped in ``try/except``, so a missing package
degraded silently into "no telemetry" instead of failing the build.

So the import below is **HARD**. If the estate's telemetry package is missing,
mordecai fails LOUDLY at startup rather than serving traffic that is silently
uncounted. ``.dockerignore`` deliberately does **not** filter ``vendor/``, so the
package cannot go missing from the image by accident either.

THE CANARY SPLIT
----------------
``docker-compose.yml`` declares a ``/healthz`` healthcheck every 30 s (~2,880
self-generated requests/day) and the box runs Uptime Kuma monitors that poll
routed sites roughly every 60 s. Recorded under one label those would swamp
real traffic by orders of magnitude and reproduce T1's pathology (169 of
nycvisualizer's 173 observed user-agents were its own canary) on a brand-new
site. Requests are therefore classified before they are recorded, and synthetic
traffic is written under a **separate service name** rather than dropped:

* ``service="mordecai"``            → real, human/third-party traffic. THIS is the
  number that answers "is anyone using this?".
* ``service="mordecai-synthetic"``  → the compose healthcheck, Uptime Kuma, netdata,
  headless-browser audits. Still counted, still visible in ``/api/kpis``, but it
  can never inflate the real number.

Tagging rather than dropping keeps the probes' own liveness observable (a
healthcheck that stopped running is itself a signal) while keeping the two
populations un-mixable.

WHAT IS DELIBERATELY *NOT* CLASSIFIED AS SYNTHETIC — ``curl`` AND ``wget``
--------------------------------------------------------------------------
A sibling site carried ``curl/`` and ``wget/`` user-agent markers until 2026-07-29, when
they were removed estate-wide: this estate ships ``/llms.txt``, stable bundle
URLs and a Code-&-Data-First contract precisely to INVITE programmatic
consumers, and curl and wget are the two commonest ways anyone takes that
invitation. Classifying them as synthetic would erase the audience ``/llms.txt``
exists to serve, and would do it invisibly. Mordecai never has them and must not
gain them.

**First-party probes DECLARE themselves** with the ``X-Mordecai-Synthetic: 1``
header. Declaration beats sniffing: it cannot silently reclassify a stranger's
traffic. The user-agent list below is a narrow backstop for monitoring clients we
do not control and cannot add a header to.

PRIVACY CONTRACT (§3/§6 — unchanged from the shared implementation)
--------------------------------------------------------------------
``client_id = sha256(client_ip + daily_salt)[:16]``, salt rotating by UTC day and
persisted under ``$CARSON_TELEMETRY_SALT_DIR``. **A raw IP is never stored.** No
user-agent, query string, referrer or cookie is persisted — ``meta`` stays
``None`` exactly as the shared middleware writes it. The synthetic classifier
reads the UA header in memory and throws it away; only the service label
survives.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Awaitable, Callable, Optional

# carson-telemetry is NOT on PyPI; every site in this estate vendors it. The Dockerfile
# pip-installs vendor/carson-telemetry[fastapi], so in the image the installed
# copy is used. This sys.path fallback exists ONLY so a dev workstation can run
# the app straight from the tree without a pip install.
_VENDOR_SRC = Path(__file__).resolve().parent.parent / "vendor" / "carson-telemetry" / "src"
if _VENDOR_SRC.is_dir() and str(_VENDOR_SRC) not in sys.path:
    sys.path.append(str(_VENDOR_SRC))

# HARD import — see the module docstring. Never wrap this in try/except.
from carson_telemetry import telemetry  # noqa: E402

SERVICE_REAL = "mordecai"
SERVICE_SYNTHETIC = "mordecai-synthetic"

SYNTHETIC_HEADER = b"x-mordecai-synthetic"

_SYNTHETIC_UA_MARKERS = (
    "python-urllib",      # the docker-compose healthcheck (urllib.request.urlopen)
    "docker-healthcheck",
    "uptime-kuma",        # the box's Uptime Kuma monitors
    "netdata",            # box health agent
    "headlesschrome",     # headless-browser visual audits
    "playwright",
    "puppeteer",
    "go-http-client",     # cloudflared / internal probes
)
# DELIBERATELY ABSENT: "curl/" and "wget/". See the module docstring.

_PROBE_PATHS = frozenset({"/healthz", "/readyz", "/api/healthz"})

Scope = dict
Receive = Callable[[], Awaitable[dict]]
Send = Callable[[dict], Awaitable[None]]


def _header(scope: Scope, name: bytes) -> Optional[str]:
    for key, value in scope.get("headers") or []:
        if key == name:
            try:
                return value.decode("latin-1")
            except Exception:  # noqa: BLE001 — a malformed header is not a crash
                return None
    return None


def is_synthetic(scope: Scope) -> bool:
    """True when this request is our own monitoring rather than real usage.

    Order: declared header > probe path > user-agent signature. The user-agent
    value is examined here and discarded; it is never persisted.
    """
    declared = _header(scope, SYNTHETIC_HEADER)
    if declared and declared.strip().lower() not in ("", "0", "false", "no"):
        return True

    path = (scope.get("path") or "/").rstrip("/") or "/"
    if path in _PROBE_PATHS:
        return True

    ua = (_header(scope, b"user-agent") or "").lower()
    if not ua:
        # A browser always sends a UA; an empty UA on a non-probe path is a
        # script we cannot attribute. Count it as synthetic rather than let
        # unattributable traffic inflate usage.
        return True
    return any(marker in ua for marker in _SYNTHETIC_UA_MARKERS)


class UsageTelemetryMiddleware:
    """Routes each request to one of two stock ``ASGIMiddleware`` instances.

    Both wrap the SAME inner app and are the shared middleware — this class adds
    classification and nothing else, so mordecai's event rows are contract-identical
    to every sibling site's.

    Pure ASGI (``__call__(scope, receive, send)``): mordecai is FastAPI served by
    gunicorn with ``-k uvicorn.workers.UvicornWorker``. A sync-WSGI-shaped
    middleware here would 500 every route including /healthz.
    """

    def __init__(
        self,
        app: Callable,
        *,
        service: str = SERVICE_REAL,
        synthetic_service: str = SERVICE_SYNTHETIC,
        db_path: Optional[str] = None,
    ) -> None:
        self.app = app
        self.service = service
        self.synthetic_service = synthetic_service
        self._real = telemetry.ASGIMiddleware(app, service=service, db_path=db_path)
        self._synthetic = telemetry.ASGIMiddleware(
            app, service=synthetic_service, db_path=db_path
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        try:
            synthetic = is_synthetic(scope)
        except Exception:  # noqa: BLE001 — classification must never break a request
            synthetic = False
        inner = self._synthetic if synthetic else self._real
        await inner(scope, receive, send)


def install(app) -> bool:
    """Attach the middleware. Returns True if attached.

    Never raises: a wiring failure must not take the site down. An IMPORT
    failure, by contrast, is deliberately fatal — see the module docstring. Set
    ``MORDECAI_TELEMETRY_DISABLE=1`` to turn Layer-3 recording off without a code
    change (Telemetry Standard §7 — compliant only while this is OFF).
    """
    if os.environ.get("MORDECAI_TELEMETRY_DISABLE", "").strip().lower() in ("1", "true", "yes"):
        return False
    try:
        app.add_middleware(UsageTelemetryMiddleware)
        return True
    except Exception:  # noqa: BLE001
        return False
