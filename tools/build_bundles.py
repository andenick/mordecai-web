#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_bundles.py — build Mordecai's data + code download bundles.

Forked from deploy/myrdal/tools/build_bundles.py. Where Myrdal delegated the
zipping to the kit's tools/make_bundles.py, Mordecai (per its build plan) zips
with Python's stdlib zipfile directly — same discipline, same outputs:

    <pkg>/bundles/data/mordecai_data.zip   + BUNDLE_MANIFEST.csv   (the served one)
    <pkg>/bundles/code/mordecai_code.zip   + BUNDLE_MANIFEST.csv

Discipline kept from the estate standard:
  * the on-page size label must come from BUNDLE_MANIFEST.csv's TOTAL row,
    never a typed number (kit lesson FN-3);
  * the data bundle ships every series in all three formats plus the four
    package documents, but NOT WEB_MANIFEST.json (it records this zip's own
    byte size, so shipping it would guarantee a one-generation-stale copy);
  * the code bundle ships the package build code under an MIT grant
    (LICENSE-CODE.txt), with CODE_INDEX.csv as its dictionary.

RE-RUN tools/build_web_package.py AFTERWARDS so WEB_MANIFEST.json lists the
bundles and their byte sizes (it asserts the package both ways).

USAGE
    python build_bundles.py --pkg <Mordecai_Web_v1.0.0> --tools <deploy/mordecai/tools>

EXIT CODES
    0  both bundles written        2  usage error
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import zipfile
from datetime import date
from pathlib import Path

DATA_ZIP = "mordecai_data.zip"
CODE_ZIP = "mordecai_code.zip"
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)  # fixed → byte-reproducible archives

MIT = """MIT License

Copyright (c) 2026 Nick Anderson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

CODE_ROLE = {
    "tools/build_web_package.py": "chops the merged study parquets into the per-series CSV/parquet/XLSX package and writes WEB_MANIFEST.json",
    "tools/build_bundles.py": "builds the two download bundles (this file)",
}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def make_zip(out: Path, members: list[tuple[Path, str]]) -> None:
    """Deterministic deflate zip: (src, arcname), sorted by arcname."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arc in sorted(members, key=lambda m: m[1]):
            info = zipfile.ZipInfo(arc, date_time=ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with src.open("rb") as fh:
                zf.writestr(info, fh.read())


def write_bundle_manifest(pkg: Path, kind: str, zip_name: str,
                          members: list[tuple[Path, str]]) -> None:
    """Per-member rows carry uncompressed bytes + sha256. The TOTAL row is
    THE ZIP'S OWN SIZE ON DISK + the zip's sha256 (estate convention: the
    on-page download-size label renders this integer, and WEB_MANIFEST's
    bytes vs manifest_total_bytes must agree — kit lesson FN-3)."""
    bm = pkg / "bundles" / kind / "BUNDLE_MANIFEST.csv"
    bm.parent.mkdir(parents=True, exist_ok=True)
    z = pkg / "bundles" / kind / zip_name
    with bm.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["arcname", "bytes", "sha256"])
        for src, arc in sorted(members, key=lambda m: m[1]):
            w.writerow([arc, src.stat().st_size, _sha256(src)])
        w.writerow(["TOTAL", z.stat().st_size, _sha256(z)])
    # bundle_manifest.json mirrors the CSV for tooling (kit convention)
    (pkg / "bundles" / kind / "bundle_manifest.json").write_text(
        json.dumps({"name": f"mordecai-{kind}", "zip": zip_name,
                    "members": [{"arcname": a, "bytes": s.stat().st_size,
                                 "sha256": _sha256(s)} for s, a in members],
                    "total_bytes": z.stat().st_size}, indent=2) + "\n",
        encoding="utf-8")


def build_data_bundle(pkg: Path, stamp: str) -> int:
    man = json.loads((pkg / "WEB_MANIFEST.json").read_text(encoding="utf-8"))
    top = f"mordecai-climate-data-{stamp}"
    members: list[tuple[Path, str]] = []
    for s in man["series"]:
        sid = s["series_id"]
        members.append((pkg / s["csv_relpath"], f"{top}/csv/{sid}.csv"))
        members.append((pkg / s["parquet_relpath"], f"{top}/parquet/{sid}.parquet"))
        xl = pkg / s["xlsx_relpath"]
        if xl.is_file():  # xlsx_skipped series ship CSV+parquet only
            members.append((xl, f"{top}/xlsx/{sid}.xlsx"))
    for doc in ("CITATION.cff", "llms.txt", "TERMS.md",
                "data_dictionary.csv", "PROVENANCE.csv"):
        members.append((pkg / doc, f"{top}/{doc}"))
    missing = [str(src) for src, _ in members if not src.is_file()]
    if missing:
        print(f"ERROR: data bundle members missing: {missing[:5]}", file=sys.stderr)
        return 2
    out = pkg / "bundles" / "data" / DATA_ZIP
    make_zip(out, members)
    write_bundle_manifest(pkg, "data", DATA_ZIP, members)
    print(f"data   bundle: {out.name}  {out.stat().st_size} bytes  "
          f"({len(members)} members)")
    return 0


def build_code_bundle(pkg: Path, tools: Path, stamp: str) -> int:
    top = f"mordecai-climate-code-{stamp}"
    scripts = sorted(p for p in tools.glob("*.py") if p.is_file())
    if not scripts:
        print(f"ERROR: no build scripts found under {tools}", file=sys.stderr)
        return 2

    lic = pkg / "bundles" / "code" / "LICENSE-CODE.txt"
    lic.parent.mkdir(parents=True, exist_ok=True)
    lic.write_text(MIT, encoding="utf-8")

    idx = pkg / "bundles" / "code" / "CODE_INDEX.csv"
    with idx.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "bytes", "role", "license"])
        for m in scripts + [lic]:
            rel = f"tools/{m.name}" if m.suffix == ".py" else m.name
            w.writerow([rel, m.stat().st_size,
                        CODE_ROLE.get(rel, ""), "MIT"])

    prov = pkg / "bundles" / "code" / "CODE_PROVENANCE.csv"
    prov.write_text(
        "artifact,produced_by,input\n"
        "chopped/ + chopped_parquet/ + chopped_xlsx/,tools/build_web_package.py,merged study parquets (AnuData)\n"
        "data_dictionary.csv + PROVENANCE.csv + WEB_MANIFEST.json,tools/build_web_package.py,the package directory itself\n"
        "bundles/,tools/build_bundles.py,the package + the build scripts\n",
        encoding="utf-8")

    members = [(p, f"{top}/tools/{p.name}") for p in scripts]
    members += [(lic, f"{top}/LICENSE-CODE.txt"), (idx, f"{top}/CODE_INDEX.csv")]
    out = pkg / "bundles" / "code" / CODE_ZIP
    make_zip(out, members)
    write_bundle_manifest(pkg, "code", CODE_ZIP, members)
    print(f"code   bundle: {out.name}  {out.stat().st_size} bytes  "
          f"({len(members)} members)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build Mordecai's data + code bundles")
    ap.add_argument("--pkg", required=True, help="path to Mordecai_Web_v1.0.0")
    ap.add_argument("--tools", required=True,
                    help="path to the deploy/mordecai/tools directory")
    args = ap.parse_args(argv)
    pkg, tools = Path(args.pkg), Path(args.tools)
    if not pkg.is_dir() or not tools.is_dir():
        print("ERROR: --pkg and --tools must both be directories", file=sys.stderr)
        return 2
    stamp = f"{date.today():%Y-%m-%d}"
    rc = build_data_bundle(pkg, stamp)
    if rc:
        return rc
    rc = build_code_bundle(pkg, tools, stamp)
    if rc:
        return rc
    print("NOTE: re-run tools/build_web_package.py afterwards so WEB_MANIFEST.json "
          "lists the bundle files too (it asserts the package both ways).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
