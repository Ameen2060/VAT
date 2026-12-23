"""Turn an upload of several files, a folder and/or ZIP archives into transactions.

Every file is accounted for: the result lists what each one contributed or why it was
left out, so an incomplete return can never look complete.
"""

from __future__ import annotations

import hashlib
import io
import logging
import zipfile
from dataclasses import dataclass, field
from datetime import date

from .importer import UnrecognisedColumns, parse_transactions
from .schemas import Emirate, SourceFile, Transaction

logger = logging.getLogger(__name__)

MAX_FILES = 500
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 200 * 1024 * 1024   # total size after unzipping (zip-bomb guard)
MAX_ZIP_DEPTH = 3

_SUPPORTING_EXT = (
    ".pdf", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff", ".bmp", ".heic",
    ".doc", ".docx", ".ppt", ".pptx", ".msg", ".eml", ".rtf", ".htm", ".html", ".xml", ".json",
)
_SUPPORTING_MAGIC = (b"%PDF", b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"II*\x00", b"MM\x00*")
_JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}


@dataclass
class BundleResult:
    transactions: list[Transaction] = field(default_factory=list)
    sources: list[SourceFile] = field(default_factory=list)


def _is_junk(name: str) -> bool:
    """System/lock files that come along with a folder and never hold data."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return base in _JUNK_NAMES or base.startswith(("~$", "._")) or "__macosx/" in name.lower()


def _zip_names(data: bytes) -> list[str] | None:
    if data[:2] != b"PK":
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return zf.namelist()
    except zipfile.BadZipFile:
        return None


def _is_archive(name: str, data: bytes) -> bool:
    """A ZIP of files — as opposed to .xlsx/.docx/.ods, which are ZIP containers too."""
    names = _zip_names(data)
    if names is None:
        return name.lower().endswith(".zip")
    return "[Content_Types].xml" not in names and "mimetype" not in names


def _is_supporting(name: str, data: bytes) -> bool:
    if data.startswith(_SUPPORTING_MAGIC):
        return True
    names = _zip_names(data)
    if names is not None:
        return not any(n.startswith("xl/") for n in names)
    return name.lower().endswith(_SUPPORTING_EXT)


def _expand(files: list[tuple[str, bytes]], sources: list[SourceFile]) -> list[tuple[str, bytes]]:
    out: list[tuple[str, bytes]] = []
    total = 0

    def fail(name: str, message: str) -> None:
        sources.append(SourceFile(filename=name, status="failed", message=message))

    def add(name: str, data: bytes, depth: int) -> None:
        nonlocal total
        if _is_junk(name):
            return
        if not data:
            return fail(name, "The file is empty.")
        if not _is_archive(name, data):
            total += len(data)
            if len(out) >= MAX_FILES or total > MAX_TOTAL_BYTES:
                raise ValueError(
                    f"Too much data in one upload (limit {MAX_FILES} files / "
                    f"{MAX_TOTAL_BYTES // 1048576} MB after unzipping). Split it into smaller uploads."
                )
            out.append((name, data))
            return
        if depth >= MAX_ZIP_DEPTH:
            return fail(name, "ZIP files are nested too deeply — unzip it and upload again.")
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return fail(name, "The ZIP file is damaged and could not be opened.")
        with zf:
            for info in zf.infolist():
                inner = f"{name}/{info.filename}"
                if info.is_dir() or _is_junk(inner):
                    continue
                if info.flag_bits & 0x1:
                    fail(inner, "Password-protected — remove the ZIP password and upload again.")
                    continue
                if info.file_size > MAX_FILE_BYTES:
                    fail(inner, f"Larger than {MAX_FILE_BYTES // 1048576} MB.")
                    continue
                try:
                    content = zf.read(info)
                except Exception:  # noqa: BLE001 — unsupported compression, bad CRC…
                    logger.exception("VAT201: unreadable ZIP entry")
                    fail(inner, "Could not be extracted from the ZIP (damaged or unsupported compression).")
                    continue
                add(inner, content, depth + 1)

    for name, data in files:
        add(name, data, 0)
    return out


def parse_bundle(
    files: list[tuple[str, bytes]],
    period_start: date | None = None,
    period_end: date | None = None,
    default_emirate: Emirate | None = None,
) -> BundleResult:
    """Parse every transactions file in the upload. Raises ValueError only when nothing
    in it could be used as a transactions file."""
    res = BundleResult()
    entries = _expand(files, res.sources)
    single = len(entries) == 1 and not res.sources
    seen: dict[str, str] = {}

    for name, data in entries:
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            res.sources.append(SourceFile(
                filename=name, status="duplicate",
                message=f"Identical to '{seen[digest]}' — counted once.",
            ))
            continue
        seen[digest] = name

        if _is_supporting(name, data):
            res.sources.append(SourceFile(
                filename=name, status="supporting",
                message="Supporting document — kept in the archive, amounts not added to the return.",
            ))
            continue
        try:
            txns, _ = parse_transactions(name, data, period_start, period_end, default_emirate)
        except UnrecognisedColumns as exc:
            if single:
                raise
            res.sources.append(SourceFile(
                filename=name, status="not_transactions",
                message=f"Not a transactions list — not added to the return. {exc}",
            ))
            continue
        except Exception as exc:  # noqa: BLE001 — one bad file must not lose the others
            if single:
                raise
            logger.exception("VAT201: file in bundle could not be parsed")
            detail = str(exc) if isinstance(exc, ValueError) else f"Could not be read ({type(exc).__name__})."
            res.sources.append(SourceFile(filename=name, status="failed", message=detail))
            continue
        for t in txns:
            t.source_file = name
        res.transactions.extend(txns)
        res.sources.append(SourceFile(
            filename=name, status="used" if txns else "no_transactions", transactions=len(txns),
            message=None if txns else "No transactions found for the selected period.",
        ))

    if not any(s.status in ("used", "no_transactions") for s in res.sources):
        reasons = "; ".join(f"{s.filename}: {s.message}" for s in res.sources[:5])
        raise ValueError(
            "No transactions file found in the upload. Add an Excel or CSV list of the period's "
            f"transactions. {reasons}"
        )
    return res
