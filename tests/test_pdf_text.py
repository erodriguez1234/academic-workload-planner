"""Real selectable-text extraction from synthetic in-memory documents."""

from unittest.mock import Mock
import subprocess

import pytest

from tests.pdf_fixtures import make_pdf
from workload_planner.pdf_text import MAX_PDF_BYTES, MAX_PDF_PAGES, extract_pdf_text


def test_extracts_all_pages_with_page_boundaries() -> None:
    result = extract_pdf_text(make_pdf("Solve six derivatives.", "Show work and check answers."))
    assert result.issues == ()
    assert result.page_count == 2
    assert "[Page 1]" in result.text and "[Page 2]" in result.text
    assert "Solve six derivatives." in result.text
    assert "Show work and check answers." in result.text


@pytest.mark.parametrize("data,code", [
    (b"<html>Login</html>", "invalid_pdf"), (b"%PDF-1.7\nbroken", "invalid_pdf"),
    (b"%PDF-" + b"x" * MAX_PDF_BYTES, "pdf_too_large"),
], ids=["html-instead-of-pdf", "corrupt-pdf", "size-limit"])
def test_invalid_or_oversized_data_reports_gap(data: bytes, code: str) -> None:
    assert code in extract_pdf_text(data).issues


def test_encrypted_pdf_is_not_decrypted_or_prompted_for_password() -> None:
    assert "encrypted_pdf" in extract_pdf_text(make_pdf("Private", encrypted=True)).issues


def test_blank_or_mixed_blank_pages_are_not_silently_accepted() -> None:
    result = extract_pdf_text(make_pdf("Read these problems.", ""))
    assert "unreadable_pages" in result.issues


def test_visual_content_is_flagged_even_when_text_is_present() -> None:
    result = extract_pdf_text(make_pdf("Use the graph.", drawing=True))
    assert "visual_content" in result.issues


@pytest.mark.parametrize("text", ["", "Use the pictured diagram."])
def test_scanned_or_mixed_image_pages_are_not_treated_as_complete_text(text: str) -> None:
    result = extract_pdf_text(make_pdf(text, image=True))
    assert "visual_content" in result.issues
    if not text:
        assert "unreadable_pages" in result.issues


def test_page_limit_does_not_return_partial_text() -> None:
    result = extract_pdf_text(make_pdf(*(["Problem"] * (MAX_PDF_PAGES + 1))))
    assert "too_many_pages" in result.issues
    assert result.text == ""


def test_worker_timeout_is_a_safe_gap(monkeypatch) -> None:
    runner = Mock(side_effect=subprocess.TimeoutExpired("worker", 10))
    monkeypatch.setattr("workload_planner.pdf_text.subprocess.run", runner)
    result = extract_pdf_text(make_pdf("Read."))
    assert result.issues == ("extraction_timeout",)
    assert result.text == ""


def test_no_pdf_is_written_to_disk(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = extract_pdf_text(make_pdf("Six problems."))
    assert "Six problems." in result.text
    assert list(tmp_path.iterdir()) == []


def test_extracted_text_limit_does_not_silently_truncate() -> None:
    result = extract_pdf_text(make_pdf("word " * 13_000))
    assert result.text == ""
    assert "text_too_large" in result.issues


def test_empty_document_has_no_usable_text() -> None:
    assert "empty_pdf" in extract_pdf_text(make_pdf()).issues


@pytest.mark.parametrize("returncode,output", [(1, b"private"), (0, b"bad json"), (0, b"{}")])
def test_worker_failure_does_not_echo_diagnostics(monkeypatch, returncode, output, capsys) -> None:
    monkeypatch.setattr("workload_planner.pdf_text.subprocess.run", Mock(return_value=Mock(returncode=returncode, stdout=output)))
    result = extract_pdf_text(make_pdf("Read."))
    assert result.issues == ("extraction_failed",)
    assert "private" not in repr(result)
    assert capsys.readouterr() == ("", "")
