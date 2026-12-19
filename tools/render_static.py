#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_static.py — render the Mordecai site to a static tree for the D13 gate.

Ported from a sibling site's tools/render_static.py (same purpose): check_cdf.py
--mode tree reads RENDERED pages, not Jinja source. Walks the real ASGI app
in-process (no container, no network), writes index.html plus one directory per
route, /llms.txt as a file, static assets, and the data bundle's
BUNDLE_MANIFEST.csv (check (e) locates it by rglob under --site-root).

USAGE
    python tools/render_static.py --pkg <Mordecai_Web_v1.0.0> --out <dir>
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

BASE_ROUTES = {
    "/": "index.html",
    "/explore": "explore/index.html",
    "/data": "data/index.html",
    "/code": "code/index.html",
    "/methodology": "methodology/index.html",
    "/about": "about/index.html",
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render mordecai to a static tree")
    ap.add_argument("--pkg", required=True, help="path to Mordecai_Web_v1.0.0")
    ap.add_argument("--out", required=True, help="output directory (recreated)")
    args = ap.parse_args(argv)

    pkg, out = Path(args.pkg), Path(args.out)
    if not pkg.is_dir():
        print(f"ERROR: --pkg {pkg} is not a directory", file=sys.stderr)
        return 2

    os.environ["MORDECAI_DATA_DIR"] = str(pkg)
    site_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(site_root))

    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.main import app  # noqa: PLC0415
    from app import package  # noqa: PLC0415

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    routes = dict(BASE_ROUTES)
    for cat in package.categories():
        cat_id = cat["key"] if isinstance(cat, dict) else cat
        routes[f"/domain/{cat_id}"] = f"domain/{cat_id}/index.html"

    client = TestClient(app)
    for route, rel in routes.items():
        r = client.get(route)
        if r.status_code != 200:
            print(f"ERROR: {route} -> HTTP {r.status_code}", file=sys.stderr)
            return 1
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(r.text, encoding="utf-8")
        print(f"  {route:44s} -> {rel} ({len(r.text)} bytes)")

    # /llms.txt is a FILE check in tree mode.
    (out / "llms.txt").write_text(client.get("/llms.txt").text, encoding="utf-8")
    print("  /llms.txt      -> llms.txt")

    # Static assets, so the rendered tree is self-contained.
    shutil.copytree(site_root / "static", out / "static")

    bm = pkg / "bundles" / "data" / "BUNDLE_MANIFEST.csv"
    if bm.is_file():
        shutil.copy2(bm, out / "BUNDLE_MANIFEST.csv")
        print("  BUNDLE_MANIFEST.csv copied (check (e) needs it under --site-root)")
    else:
        print("  WARNING: no BUNDLE_MANIFEST.csv — check (e) will SKIP, which is "
              "NOT a pass. Run tools/build_bundles.py first.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
