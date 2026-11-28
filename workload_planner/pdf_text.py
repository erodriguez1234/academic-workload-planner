"""Bounded selectable-text extraction from PDF bytes, with no saved PDF files.

The parser runs in a short-lived local subprocess. Its private input uses stdin;
stdout is a bounded structured result, and library diagnostics are suppressed.
This does not provide OCR or prove mathematical/visual completeness.
"""

import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_PDF_BYTES = 5_000_000
MAX_PDF_PAGES = 20
MAX_TEXT_CHARACTERS = 60_000
EXTRACTION_SECONDS = 10


@dataclass(frozen=True)
class PdfText:
    text: str = ""
    page_count: int = 0
    issues: tuple[str, ...] = ()


def extract_pdf_text(data: bytes) -> PdfText:
    """Extract in memory; fail closed on timeout, corrupt data or parser failure."""
    if not isinstance(data, bytes):
        raise TypeError("PDF input must be bytes.")
    if len(data) > MAX_PDF_BYTES:
        return PdfText(issues=("pdf_too_large",))
    if not data.startswith(b"%PDF-"):
        return PdfText(issues=("invalid_pdf",))
    try:
        result = subprocess.run(
            [sys.executable, "-m", "workload_planner.pdf_text", "--worker"],
            input=data, capture_output=True, timeout=EXTRACTION_SECONDS,
            cwd=Path(__file__).resolve().parents[1],
        )
        if result.returncode != 0 or len(result.stdout) > 400_000:
            return PdfText(issues=("extraction_failed",))
        value = json.loads(result.stdout)
        if (not isinstance(value, dict) or not isinstance(value.get("text"), str)
                or len(value["text"]) > MAX_TEXT_CHARACTERS
                or type(value.get("page_count")) is not int
                or not 0 <= value["page_count"] <= MAX_PDF_PAGES
                or not isinstance(value.get("issues"), list)
                or not all(isinstance(issue, str) for issue in value["issues"])):
            return PdfText(issues=("extraction_failed",))
        return PdfText(value["text"], value["page_count"], tuple(value["issues"]))
    except subprocess.TimeoutExpired:
        return PdfText(issues=("extraction_timeout",))
    except (OSError, ValueError, UnicodeError):
        return PdfText(issues=("extraction_failed",))


def _extract_in_worker(data: bytes) -> PdfText:
    from io import BytesIO
    from pypdf import PdfReader, apply_configuration

    # Context-local limits do not alter the main app's PDF configuration.
    with apply_configuration(
        maximum_declared_stream_length=2_000_000,
        zlib_maximum_output_length=2_000_000,
        lzw_maximum_output_length=2_000_000,
        run_length_maximum_output_length=2_000_000,
        array_based_stream_maximum_output_length=2_000_000,
        stream_decoding_work_maximum_length=8_000_000,
        stream_parsing_work_maximum_count=100_000,
        page_tree_maximum_entries=1_000,
    ):
        reader = PdfReader(BytesIO(data), strict=True, xref_stream_maximum_entries=50_000)
        if reader.is_encrypted:
            return PdfText(issues=("encrypted_pdf",))
        count = len(reader.pages)
        if count > MAX_PDF_PAGES:
            return PdfText(issues=("too_many_pages",))
        if count == 0:
            return PdfText(issues=("empty_pdf",))
        sections = []
        issues = []
        for number, page in enumerate(reader.pages, start=1):
            visual = False

            def inspect_operator(operator: bytes, operands: object, cm: object, tm: object) -> None:
                nonlocal visual
                # Image/form placement and vector paths may contain essential diagrams.
                if operator in (b"Do", b"INLINE IMAGE", b"BI", b"m", b"l", b"c", b"re"):
                    visual = True

            text = page.extract_text(visitor_operand_before=inspect_operator).strip()
            if not text:
                issues.append("unreadable_pages")
            if visual:
                issues.append("visual_content")
            if "\ufffd" in text or any(ord(c) < 32 and c not in "\n\r\t" for c in text):
                issues.append("suspect_text")
            sections.append(f"[Page {number}]\n{text}")
            if sum(len(section) for section in sections) + 2 * len(sections) > MAX_TEXT_CHARACTERS:
                return PdfText(issues=("text_too_large",))
        return PdfText("\n\n".join(sections), count, tuple(dict.fromkeys(issues)))


def _worker() -> None:
    import logging
    import warnings

    # Suppression is isolated to this child; never print raw parser diagnostics.
    logging.disable(logging.CRITICAL)
    warnings.simplefilter("ignore")
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    except (ImportError, OSError, ValueError):
        pass  # The parent still enforces the wall-clock timeout.
    try:
        data = sys.stdin.buffer.read(MAX_PDF_BYTES + 1)
        result = (PdfText(issues=("pdf_too_large",)) if len(data) > MAX_PDF_BYTES
                  else _extract_in_worker(data))
    except Exception:
        # Third-party parsing runs at this isolated boundary. No partial text or raw errors.
        result = PdfText(issues=("invalid_pdf",))
    sys.stdout.write(json.dumps(asdict(result)))


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    _worker()
