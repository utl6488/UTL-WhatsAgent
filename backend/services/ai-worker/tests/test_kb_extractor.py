"""Text extractor: plain-text, PDF, unknown MIME."""

from __future__ import annotations

import io

from app.kb.extractor import extract_text_from_bytes


def test_plain_text_passthrough() -> None:
    body = "hello world\nnice to meet you".encode("utf-8")
    out = extract_text_from_bytes(body, mime_type="text/plain")
    assert out == "hello world\nnice to meet you"


def test_markdown_passthrough() -> None:
    body = b"# Heading\n\nsome body text"
    out = extract_text_from_bytes(body, mime_type="text/markdown")
    assert "some body text" in out


def test_unknown_mime_decodes_as_utf8() -> None:
    body = b"raw text, no mime hint"
    out = extract_text_from_bytes(body, mime_type=None)
    assert out == "raw text, no mime hint"


def test_binary_junk_returns_partial_string() -> None:
    body = b"\x00\x01\x02\x03plain text\x04\x05"
    out = extract_text_from_bytes(body, mime_type=None)
    assert "plain text" in out


def test_pdf_extraction() -> None:
    """Round-trip through pypdf: encode a tiny PDF from raw bytes.

    We use `pypdf.PdfWriter` to synthesize a one-page PDF, then extract. Because
    pypdf is a runtime dependency for the worker, this test also verifies the
    dependency is installed and importable in CI.
    """

    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    body = buf.getvalue()

    # We don't check for specific text; a blank page yields "" or whitespace. The point
    # is that extraction does not raise and returns a string.
    out = extract_text_from_bytes(body, mime_type="application/pdf")
    assert isinstance(out, str)


def test_pdf_prefix_autodetected() -> None:
    """If MIME is missing but the body starts with %PDF, we still hit the PDF path."""

    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buf = io.BytesIO()
    writer.write(buf)
    body = buf.getvalue()

    out = extract_text_from_bytes(body, mime_type=None)
    assert isinstance(out, str)


def test_corrupt_pdf_returns_empty_string() -> None:
    body = b"%PDF-1.4\nnot really a pdf"
    out = extract_text_from_bytes(body, mime_type="application/pdf")
    assert out == ""


def test_empty_body_returns_empty_string() -> None:
    assert extract_text_from_bytes(b"", mime_type="text/plain") == ""
