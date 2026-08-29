"""conftest — point the app at the Mordecai web package BEFORE it is imported.

``app/package.py`` resolves the data root from ``MORDECAI_DATA_DIR`` exactly
once, at import time. pytest imports this file before any test module, so
setting the variable here guarantees every test (and the app under test) sees
the same package.

Resolution order:
  1. ``MORDECAI_DATA_DIR`` already set (box .env, CI, explicit run);
  2. a repo-local ``data/Mordecai_Web_v1.0.0`` tree (clone + mounted data),
     computed from THIS FILE's location — never a typed absolute workspace path
     (a workspace path in a shipped file is a P10/P11 FAIL-severity leak).

If neither exists the package-dependent tests FAIL LOUDLY with a clear message —
they do not skip. A data site whose data-facing tests silently vanish is the
erwin ERW-2 failure mode wearing a different hat.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent          # deploy/mordecai/
# SITE.parents: [0]=deploy [1]=Technical [2]=Carson [3]=Council [4]=workspace
_LOCAL_PKG = SITE / "data" / "Mordecai_Web_v1.0.0"

if not os.environ.get("MORDECAI_DATA_DIR") and _LOCAL_PKG.is_dir():
    os.environ["MORDECAI_DATA_DIR"] = str(_LOCAL_PKG)

# Make `app` importable exactly the way the smoke tool does.
sys.path.insert(0, str(SITE))

PKG_PATH = Path(os.environ.get("MORDECAI_DATA_DIR", str(SITE / "data" / "Mordecai_Web_v1.0.0")))
MANIFEST = PKG_PATH / "WEB_MANIFEST.json"


def _require_package() -> None:
    import os
    if MANIFEST.is_file():
        return
    standalone = not os.environ.get("MORDECAI_DATA_DIR") and not (SITE / "data").is_dir()
    if standalone:
        # Public code-only clone: no data package by design. Skip VISIBLY
        # (-rs) so a green run never masquerades as a data-verified run.
        pytest.skip(
            "data package absent (standalone clone: set MORDECAI_DATA_DIR or mount "
            "data/Mordecai_Web_v1.0.0 to run the data-facing tests)", allow_module_level=True
        )
    raise pytest.UsageError(
        f"Mordecai web_v1.0.0 package not found at {PKG_PATH} — set MORDECAI_DATA_DIR "
        "or mount data/Mordecai_Web_v1.0.0. In a workspace/deploy context a missing mount "
        "must fail loudly (ERW-2), not skip."
    )


_require_package()


@pytest.fixture(scope="session")
def manifest() -> dict:
    import json

    return json.loads(MANIFEST.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c
