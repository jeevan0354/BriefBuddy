"""Document ingestion (Phase 2): .txt/.md/.pdf/.docx -> exact text.

Safety: 5MB limit, extension allow-list AND magic-byte signature
checks (a renamed binary is rejected), zip-bomb guards for .docx,
DOCTYPE/ENTITY (XXE) rejection in DOCX XML parts, pypdf/python-docx
parsing only — uploaded content is never executed or rendered.

Every upload stores an immutable source record (SHA-256 addressed,
scoped to the uploading user/guest); re-uploading identical bytes is
reported as ``duplicate: true`` and returns the original record.
Chunks carry exact character offsets: ``text[start:end]`` always
equals the chunk text, and chunks partition the full text.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Optional

from . import store

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED = 20 * 1024 * 1024
MAX_DOCX_ENTRIES = 200
CHUNK_CHARS = 1000
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}


class IngestionError(Exception):
    def __init__(self, status: int, message: str, code: str = "ingestion_error"):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def chunk_text(text: str, size: int = CHUNK_CHARS) -> list[dict[str, Any]]:
    """Partition ``text`` into chunks with exact [start, end) offsets."""
    chunks: list[dict[str, Any]] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            # Prefer a whitespace/paragraph boundary in the back half.
            window = text[start:end]
            boundary = max(window.rfind("\n\n"), window.rfind("\n"),
                           window.rfind(". "), window.rfind(" "))
            if boundary > size // 2:
                end = start + boundary + 1
        chunks.append({"index": len(chunks), "start": start, "end": end,
                       "text": text[start:end]})
        start = end
    return chunks


def _extension(filename: str) -> str:
    name = str(filename or "").strip().lower()
    dot = name.rfind(".")
    return name[dot:] if dot >= 0 else ""


def _parse_text(data: bytes) -> str:
    if data.startswith(b"%PDF-") or data.startswith(b"PK\x03\x04"):
        raise IngestionError(
            400, "File signature does not match a text document",
            "bad_signature")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise IngestionError(400, "Text files must be UTF-8 encoded",
                             "bad_encoding")
    if "\x00" in text:
        raise IngestionError(400, "File contains binary data", "bad_signature")
    controls = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\r\t")
    if text and controls / len(text) > 0.02:
        raise IngestionError(400, "File contains binary data", "bad_signature")
    return text


def _parse_pdf(data: bytes) -> tuple[str, list[str]]:
    if not data.startswith(b"%PDF-"):
        raise IngestionError(400, "File signature is not a PDF", "bad_signature")
    try:
        from pypdf import PdfReader
    except Exception:  # pragma: no cover - in requirements
        raise IngestionError(500, "PDF parser unavailable", "parser_unavailable")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise IngestionError(400, "Encrypted PDFs are not supported",
                                 "encrypted_pdf")
        pages = [(page.extract_text() or "") for page in reader.pages]
    except IngestionError:
        raise
    except Exception:
        raise IngestionError(400, "Could not parse this PDF", "parse_failed")
    text = "\n\n".join(page.strip() for page in pages if page.strip())
    warnings = []
    if not text.strip():
        warnings.append(
            "No extractable text found (scanned/image PDF?). OCR is not "
            "supported; paste the text instead.")
    return text, warnings


def _parse_docx(data: bytes) -> tuple[str, list[str]]:
    if not data.startswith(b"PK\x03\x04"):
        raise IngestionError(400, "File signature is not a DOCX (zip)",
                             "bad_signature")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = archive.infolist()
    except Exception:
        raise IngestionError(400, "Could not open this DOCX file", "parse_failed")
    if len(infos) > MAX_DOCX_ENTRIES:
        raise IngestionError(400, "DOCX archive has too many entries", "unsafe_archive")
    if sum(info.file_size for info in infos) > MAX_DOCX_UNCOMPRESSED:
        raise IngestionError(400, "DOCX expands beyond the safe size limit",
                             "unsafe_archive")
    names = {info.filename for info in infos}
    if "word/document.xml" not in names or "[Content_Types].xml" not in names:
        raise IngestionError(
            400, "Zip archive is not a DOCX document", "bad_signature")
    # XXE guard: reject DTD/entity declarations in any XML part before
    # handing the file to the XML parser.
    for info in infos:
        if info.filename.lower().endswith((".xml", ".rels")):
            head = archive.read(info.filename)[:65536].upper()
            if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
                raise IngestionError(
                    400, "DOCX contains a DTD/entity declaration (XXE guard)",
                    "unsafe_xml")
    try:
        from docx import Document
    except Exception:  # pragma: no cover - in requirements
        raise IngestionError(500, "DOCX parser unavailable", "parser_unavailable")
    try:
        document = Document(io.BytesIO(data))
    except Exception:
        raise IngestionError(400, "Could not parse this DOCX file", "parse_failed")
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n\n".join(parts)
    warnings = [] if text.strip() else ["No readable text found in this DOCX."]
    return text, warnings


def parse_upload(filename: str, data: bytes) -> dict[str, Any]:
    """Validate + extract. Returns text/format/warnings (no storage)."""
    ext = _extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestionError(
            400,
            "Only .txt, .md, .pdf and .docx files are supported",
            "unsupported_type")
    if not data:
        raise IngestionError(400, "Uploaded file is empty", "empty_file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise IngestionError(413, "File exceeds the 5MB upload limit", "too_large")
    if ext in (".txt", ".md"):
        text, warnings = _parse_text(data), []
    elif ext == ".pdf":
        text, warnings = _parse_pdf(data)
    else:
        text, warnings = _parse_docx(data)
    return {"text": text, "format": ext.lstrip("."), "warnings": warnings}


def ingest_upload(
    filename: str,
    data: bytes,
    *,
    owner_id: Optional[str] = None,
    guest_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> dict[str, Any]:
    """Parse, dedupe by SHA-256 (per owner scope) and store immutably."""
    parsed = parse_upload(filename, data)
    digest = hashlib.sha256(data).hexdigest()
    scope = owner_id or f"guest:{guest_id or 'anonymous'}"
    existing = store.find_doc("sources", sha256=digest, scope=scope)
    duplicate = existing is not None
    if existing is None:
        existing = {
            "id": uuid.uuid4().hex[:24],
            "sha256": digest,
            "scope": scope,
            "owner_id": owner_id,
            "guest_id": guest_id,
            "project_id": project_id,
            "filename": re.sub(r"[^\w.\- ]", "_", str(filename or "upload"))[:160],
            "format": parsed["format"],
            "size_bytes": len(data),
            "chars": len(parsed["text"]),
            "text": parsed["text"],
            "immutable": True,
            "createdAt": _now_iso(),
        }
        store.save_doc("sources", existing)
    text = existing["text"]
    return {
        "text": text,
        "chars": len(text),
        "sha256": digest,
        "duplicate": duplicate,
        "chunks": chunk_text(text),
        "source_id": existing["id"],
        "filename": existing["filename"],
        "format": existing["format"],
        "size_bytes": existing["size_bytes"],
        "warnings": parsed["warnings"],
        "source_record": {
            "id": existing["id"], "sha256": digest,
            "filename": existing["filename"], "format": existing["format"],
            "chars": existing["chars"], "immutable": True,
            "createdAt": existing["createdAt"],
        },
    }
