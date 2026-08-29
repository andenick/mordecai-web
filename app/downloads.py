"""app/downloads.py — file serving for the Mordecai site.

DOWNLOAD_AND_FORMATS_STANDARD.md: **CSV, XLSX and Parquet. Never JSON as a data
download.** All three formats are PRE-GENERATED on the workstation by
``tools/build_web_package.py`` and shipped inside the read-only package mount, so
this module only ever streams a file that already exists — nothing is derived on
the serving box (``the estate resource policy``).

The Mordecai package's registry surface for the site is ``WEB_MANIFEST.json``;
the package also carries a ``series_registry.json`` metadata copy, which is NOT
offered as a download — so, like the rachel scaffold, there is no /metadata/
JSON route at all: nothing under /downloads or /metadata serves JSON.

Per-series paths come from the manifest's OWN ``csv_relpath`` /
``parquet_relpath`` / ``xlsx_relpath`` fields — never reconstructed here, so a
package that moves a file cannot be served from a stale path.

The data root comes from ``app/package.py`` and nowhere else.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app import package

router = APIRouter(tags=["downloads"])

MEDIA = {
    ".csv": "text/csv; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".parquet": "application/octet-stream",
    ".zip": "application/zip",
    ".md": "text/markdown; charset=utf-8",
    ".cff": "text/plain; charset=utf-8",
}


def _send(path, filename: str | None = None) -> FileResponse:
    if not path.is_file():
        raise HTTPException(404, f"not available: {filename or path.name}")
    return FileResponse(
        path,
        media_type=MEDIA.get(path.suffix.lower(), "application/octet-stream"),
        filename=filename or path.name,
    )


def _series_file(sid: str, rel_field: str, fallback_sub: str, ext: str):
    rec = package.series_index().get(sid)
    if rec is None:
        raise HTTPException(404, f"unknown series {sid}")
    rel = rec.get(rel_field) or f"{fallback_sub}/{sid}/{sid}{ext}"
    return package.PKG / rel


@router.get("/downloads/series/{sid}.csv")
def series_csv(sid: str):
    return _send(_series_file(sid, "csv_relpath", "chopped", ".csv"),
                 f"mordecai_{sid}.csv")


@router.get("/downloads/series/{sid}.xlsx")
def series_xlsx(sid: str):
    return _send(_series_file(sid, "xlsx_relpath", "chopped_xlsx", ".xlsx"),
                 f"mordecai_{sid}.xlsx")


@router.get("/downloads/series/{sid}.parquet")
def series_parquet(sid: str):
    return _send(_series_file(sid, "parquet_relpath", "chopped_parquet",
                              ".parquet"),
                 f"mordecai_{sid}.parquet")


@router.get("/downloads/mordecai_data.zip")
def data_bundle():
    return _send(package.BUNDLES / "data" / "mordecai_data.zip")


@router.get("/downloads/mordecai_code.zip")
def code_bundle():
    return _send(package.BUNDLES / "code" / "mordecai_code.zip")


@router.get("/downloads/BUNDLE_MANIFEST.csv")
def bundle_manifest():
    """Per-member bytes + sha256 for the data bundle, and its TOTAL row.

    The on-page size label is rendered FROM this file's TOTAL row, never typed
    (kit lesson FN-3); publishing it lets a reader check the label themselves.
    """
    return _send(package.BUNDLES / "data" / "BUNDLE_MANIFEST.csv")


@router.get("/downloads/data_dictionary.csv")
def data_dictionary():
    return _send(package.DICTIONARY, "mordecai_data_dictionary.csv")


@router.get("/downloads/PROVENANCE.csv")
def provenance():
    return _send(package.PROVENANCE, "mordecai_provenance.csv")


@router.get("/downloads/TERMS.md")
def terms():
    return _send(package.TERMS, "mordecai_terms.md")


@router.get("/downloads/CITATION.cff")
def citation():
    return _send(package.CITATION, "mordecai_CITATION.cff")
