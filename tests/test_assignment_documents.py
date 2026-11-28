"""Description-local discovery and preparation with synthetic document content."""

from dataclasses import asdict, replace
from unittest.mock import Mock
import json

import pytest

from tests.pdf_fixtures import make_pdf
from workload_planner.assignment_documents import discover_documents, prepare_assignment_content, estimate_prepared_assignment
from workload_planner.canvas_files import CanvasFileClient, CanvasFileError, DownloadedPdf
from workload_planner.models import Assignment

SITE = "https://canvas.example.edu"


@pytest.fixture
def assignment() -> Assignment:
    return Assignment("canvas:canvas.example.edu:42:99", "Math", "Homework", "unknown", None,
                      description='<p>Complete this <a href="/courses/42/files/7/download">worksheet</a>.</p>')


def client() -> Mock:
    value = Mock(spec=CanvasFileClient)
    value.site_url = SITE
    value.fetch_pdf.return_value = DownloadedPdf(7, "worksheet.pdf", make_pdf("Solve six problems. Show work."))
    return value


def test_detects_canvas_file_without_pdf_extension_and_preserves_context(assignment) -> None:
    result = discover_documents(assignment, SITE, 42)
    assert result.assignment_id == assignment.assignment_id
    assert result.description_text == "Complete this worksheet."
    assert len(result.links) == 1
    assert result.links[0].file_id == 7
    assert result.links[0].label == "worksheet"
    assert "Complete this" in result.links[0].context


@pytest.mark.parametrize("href", [
    "/files/7", "/api/v1/files/7", "/api/v1/courses/42/files/7",
    SITE + "/courses/42/files/7/download?download_frd=1", "//canvas.example.edu/files/7/preview",
])
def test_common_canvas_file_link_shapes(assignment, href) -> None:
    assignment = replace(assignment, description=f'<a href="{href}">Assignment</a>')
    assert discover_documents(assignment, SITE, 42).links[0].file_id == 7


def test_assignment_association_prevents_cross_course_or_site_mixups(assignment) -> None:
    with pytest.raises(ValueError):
        discover_documents(assignment, SITE, 43)
    with pytest.raises(ValueError):
        discover_documents(assignment, "https://other.example.edu", 42)


def test_only_links_in_this_description_are_retrieved_and_duplicates_download_once(assignment) -> None:
    assignment = replace(assignment, description=assignment.description + '<p>Use <a href="/files/7">this rubric too</a>.</p>')
    source = client()
    result = prepare_assignment_content(assignment, source, course_id=42)
    source.fetch_pdf.assert_called_once_with(42, 7)
    assert result.document_text.count("Solve six problems.") == 1
    assert "worksheet" in result.document_text and "rubric" in result.document_text
    assert result.essential_content_missing is False


@pytest.mark.parametrize("href", [
    "https://evil.example/worksheet.pdf", "/courses/43/files/7/download",
    "javascript:fetch('/files/7')", "/files/../files/7", "/files/%2e%2e/7",
    "https://canvas.example.edu.evil.example/files/7", "/files/7?access_token=private",
])
def test_unsupported_or_unsafe_links_are_warnings_not_requests(assignment, href) -> None:
    source = client()
    result = prepare_assignment_content(replace(assignment, description=f'<a href="{href}">worksheet</a>'), source, course_id=42)
    assert not result.essential_content_missing
    assert result.issues
    source.fetch_pdf.assert_not_called()


def test_readable_math_pdf_with_graphics_and_extra_links_reaches_qwen(assignment) -> None:
    source = client()
    source.fetch_pdf.return_value = DownloadedPdf(7, "homework.pdf", make_pdf("Solve six double integrals. Show work.", drawing=True))
    assignment = replace(assignment, description=assignment.description +
        '<img src="/equation.png" alt="x squared"><a href="https://gradescope.example/">Submission website</a>')
    prepared = prepare_assignment_content(assignment, source, course_id=42)
    assert prepared.issues
    assert not prepared.essential_content_missing
    provider = Mock(provider_name="ollama", model_name="qwen3:4b")
    provider.estimate.return_value = json.dumps({"status": "sufficient", "estimated_minutes": 120, "explanation": "Six integrals with review."})
    result = estimate_prepared_assignment(assignment, prepared, provider)
    provider.estimate.assert_called_once()
    assert "visual" in provider.estimate.call_args.args[0].document_text.lower()
    assert result.fallback_reason is None


def test_sufficient_description_with_reference_link_can_be_assessed(assignment) -> None:
    assignment = replace(assignment, description='Write a 150-word reflection. <a href="https://example.org/">Optional reference</a>')
    prepared = prepare_assignment_content(assignment, client(), course_id=42)
    assert not prepared.essential_content_missing
    assert "not retrieved" in prepared.document_text.lower()


def test_unreadable_pdf_still_blocks_and_explains_content_failure(assignment) -> None:
    source = client()
    source.fetch_pdf.return_value = DownloadedPdf(7, "scan.pdf", make_pdf("", image=True))
    prepared = prepare_assignment_content(assignment, source, course_id=42)
    provider = Mock(provider_name="ollama", model_name="qwen3:4b")
    result = estimate_prepared_assignment(assignment, prepared, provider)
    assert result.fallback_reason == "missing_content"
    assert "readable text" in result.estimate.explanation.lower()
    provider.estimate.assert_not_called()


def test_script_style_and_links_inside_them_are_not_executed_or_followed(assignment) -> None:
    text = '<script><a href="/files/8">bad</a></script><style>hidden</style><p>Write 150 words.</p>'
    result = discover_documents(replace(assignment, description=text), SITE, 42)
    assert result.description_text == "Write 150 words."
    assert result.links == ()


def test_failed_download_or_unreadable_page_blocks_inference(assignment) -> None:
    source = client()
    source.fetch_pdf.side_effect = CanvasFileError("File unavailable.")
    result = prepare_assignment_content(assignment, source, course_id=42)
    provider = Mock(provider_name="ollama", model_name="qwen3:4b")
    decision = estimate_prepared_assignment(assignment, result, provider)
    provider.estimate.assert_not_called()
    assert decision.fallback_reason == "missing_content"
    source.fetch_pdf.side_effect = None
    source.fetch_pdf.return_value = DownloadedPdf(7, "scan.pdf", make_pdf(""))
    assert prepare_assignment_content(assignment, source, course_id=42).essential_content_missing


def test_prepared_text_reaches_existing_wrapper_without_mutation(assignment) -> None:
    original = asdict(assignment)
    prepared = prepare_assignment_content(assignment, client(), course_id=42)
    provider = Mock(provider_name="ollama", model_name="qwen3:4b")
    provider.estimate.return_value = json.dumps({"status": "sufficient", "estimated_minutes": 60, "explanation": "Six problems."})
    result = estimate_prepared_assignment(assignment, prepared, provider)
    request = provider.estimate.call_args.args[0]
    assert request.description == "Complete this worksheet."
    assert "[Page 1]" in request.document_text
    assert "instruction pages are not automatically assigned reading" in request.document_text.lower()
    assert result.estimate.estimated_minutes == 60
    assert asdict(assignment) == original


def test_prepared_content_cannot_be_reused_for_another_assignment(assignment) -> None:
    prepared = prepare_assignment_content(assignment, client(), course_id=42)
    with pytest.raises(ValueError):
        estimate_prepared_assignment(replace(assignment, assignment_id="other"), prepared, Mock())


def test_description_only_specific_task_does_not_require_pdf(assignment) -> None:
    source = client()
    result = prepare_assignment_content(replace(assignment, description="Write a 150-word reflection. No research."), source, course_id=42)
    assert not result.essential_content_missing
    assert result.document_text == ""
    source.fetch_pdf.assert_not_called()


def test_same_id_with_changed_description_cannot_use_stale_preparation(assignment) -> None:
    prepared = prepare_assignment_content(assignment, client(), course_id=42)
    with pytest.raises(ValueError):
        estimate_prepared_assignment(replace(assignment, description="A different task."), prepared, Mock())


def test_repeated_file_can_belong_to_two_assignments_without_mixing_them(assignment) -> None:
    source = client()
    other = replace(assignment, assignment_id="canvas:canvas.example.edu:42:100", title="Other task")
    first = prepare_assignment_content(assignment, source, course_id=42)
    second = prepare_assignment_content(other, source, course_id=42)
    assert first.assignment_id != second.assignment_id
    assert first.source_fingerprint != second.source_fingerprint
    assert source.fetch_pdf.call_count == 2  # No cache added in step 3.


def test_multiple_pdfs_are_separately_labeled_and_preserve_order(assignment) -> None:
    source = client()
    source.fetch_pdf.side_effect = [
        DownloadedPdf(7, "instructions.pdf", make_pdf("Write 300 words.")),
        DownloadedPdf(8, "rubric.pdf", make_pdf("Explain one connection.")),
    ]
    assignment = replace(assignment, description=assignment.description + '<a href="/files/8">rubric</a>')
    result = prepare_assignment_content(assignment, source, course_id=42)
    assert not result.essential_content_missing
    assert result.document_text.index("instructions.pdf") < result.document_text.index("rubric.pdf")
    assert "Write 300 words." in result.document_text and "Explain one connection." in result.document_text


def test_optional_context_is_retained_without_declaring_it_required(assignment) -> None:
    assignment = replace(assignment, description='<p>Optional example only: <a href="/files/7">example</a>. Do not complete it.</p>')
    result = prepare_assignment_content(assignment, client(), course_id=42)
    assert "Optional example only" in result.document_text
    assert "Do not complete it" in result.document_text
    assert "Role is determined by the assignment instructions" in result.document_text


def test_signed_link_query_is_not_passed_to_model(assignment) -> None:
    assignment = replace(assignment, description='<a href="/files/7/download?verifier=secret-link-value">worksheet</a>')
    prepared = prepare_assignment_content(assignment, client(), course_id=42)
    assert "secret-link-value" not in prepared.description_text + prepared.document_text


@pytest.mark.parametrize("html,code", [
    ('<a href="/files/7">unclosed', "malformed_links"),
    ('<p>Use graph <img src="/files/8/preview" alt="graph"></p>', "unsupported_embedded_content"),
    ('<iframe src="/files/7"></iframe>', "unsupported_embedded_content"),
    ("x" * 60_001, "description_too_large"),
    ('<a href="/files/7">file</a>' * 21, "too_many_links"),
], ids=["unclosed", "image", "iframe", "description-limit", "link-limit"])
def test_known_description_gaps_are_explicit(assignment, html, code) -> None:
    result = discover_documents(replace(assignment, description=html), SITE, 42)
    assert code in result.issues


def test_too_many_documents_are_not_partially_downloaded(assignment) -> None:
    source = client()
    assignment = replace(assignment, description="".join(f'<a href="/files/{n}">file</a>' for n in range(1, 7)))
    result = prepare_assignment_content(assignment, source, course_id=42)
    assert "too_many_documents" in result.issues
    source.fetch_pdf.assert_not_called()


def test_partial_success_remains_missing_content(assignment) -> None:
    source = client()
    source.fetch_pdf.side_effect = [source.fetch_pdf.return_value, CanvasFileError("unavailable")]
    assignment = replace(assignment, description=assignment.description + '<a href="/files/8">more problems</a>')
    prepared = prepare_assignment_content(assignment, source, course_id=42)
    assert "Solve six problems." in prepared.document_text
    assert prepared.essential_content_missing
    provider = Mock(provider_name="ollama", model_name="qwen3:4b")
    assert estimate_prepared_assignment(assignment, prepared, provider).fallback_reason == "missing_content"
    provider.estimate.assert_not_called()


@pytest.mark.parametrize("code, phrase", [
    ("metadata_http_403", "metadata request returned HTTP 403"),
    ("download_http_403", "download request returned HTTP 403"),
    ("unsupported_location", "download location"),
    ("file_locked", "locked or hidden"),
])
def test_file_failures_have_safe_specific_help(assignment, code, phrase) -> None:
    source = client()
    source.fetch_pdf.side_effect = CanvasFileError("private signed URL", code=code)
    prepared = prepare_assignment_content(assignment, source, course_id=42)
    result = estimate_prepared_assignment(assignment, prepared, Mock(provider_name="ollama", model_name="qwen3:4b"))
    assert result.fallback_reason == "missing_content"
    assert phrase in result.estimate.explanation
    assert "private signed URL" not in result.estimate.explanation


def test_nonpdf_canvas_file_is_skipped_without_blocking_readable_pdf(assignment) -> None:
    source = client()
    assignment = replace(assignment, description=assignment.description + '<a href="/files/8">Optional notes</a>')
    source.fetch_pdf.side_effect = [source.fetch_pdf.return_value, CanvasFileError("Not PDF", code="not_pdf")]
    prepared = prepare_assignment_content(assignment, source, course_id=42)
    assert not prepared.essential_content_missing
    assert "Solve six problems" in prepared.document_text
    assert "non-PDF" in prepared.document_text
