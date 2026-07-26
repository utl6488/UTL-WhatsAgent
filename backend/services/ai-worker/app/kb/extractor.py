"""Text extraction from uploaded bytes.

Supports:
* `text/plain`, `text/markdown`, `application/json`, empty MIME → decode as UTF-8.
* `application/pdf` → pypdf.
* Anything else → best-effort UTF-8 decode with `errors='ignore'`.

Extraction never raises — a corrupt PDF returns an empty string, and the caller flips
the document to FAILED with a descriptive error. Keeps the pipeline single-purpose.
"""

from __future__ import annotations

import io

_PDF_PREFIX = b"%PDF-"


def extract_text_from_bytes(body: bytes, *, mime_type: str | None = None) -> str:
    if not body:
        return ""
    kind = (mime_type or "").split(";")[0].strip().lower()

    if kind == "application/pdf" or body.startswith(_PDF_PREFIX):
        return _extract_pdf(body)
    # UTF-8 decode covers text/plain, text/markdown, text/html (best-effort), JSON, etc.
    return body.decode("utf-8", errors="ignore")


def _extract_pdf(body: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - install-time only
        return ""

    try:
        reader = PdfReader(io.BytesIO(body))
    except Exception:
        return ""

    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n\n".join(p for p in parts if p.strip())


__all__ = ["extract_text_from_bytes"]
