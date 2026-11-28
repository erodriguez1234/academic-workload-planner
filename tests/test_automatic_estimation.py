"""Automatic backend orchestration; synthetic assignments, mocked local providers."""

from dataclasses import replace
import json
from unittest.mock import Mock

import pytest

from workload_planner.automatic_estimation import EstimationSession, estimate_assignments
from workload_planner.assignment_documents import prepare_assignment_content
from workload_planner.canvas_files import CanvasFileClient, DownloadedPdf, CanvasFileError
from workload_planner.llm_estimator import ModelUnavailableError, ProviderError
from workload_planner.models import Assignment
from workload_planner.estimate_cache import EstimateCache
from tests.pdf_fixtures import make_pdf


@pytest.fixture
def setup(tmp_path):
    assignment = Assignment("canvas:canvas.example.edu:42:7", "Math", "Practice", "unknown", None,
                            description="Write a 150-word reflection. No research.")
    client = Mock(spec=CanvasFileClient)
    client.site_url = "https://canvas.example.edu"
    client.scope_id = "synthetic-account-scope"
    provider = Mock(provider_name="ollama", model_name="qwen3:4b", thinking=False)
    provider.estimate.return_value = json.dumps({"status": "sufficient", "estimated_minutes": 120,
                                               "explanation": "Reading, composing, revision."})
    return assignment, client, provider, tmp_path / "cache.json"


def run(setup, session=None, revision=1, policy="test-policy", assignments=None):
    assignment, client, provider, path = setup
    return estimate_assignments(assignments or [assignment], client, provider,
        session=session or EstimationSession(), revision=revision,
        cache=EstimateCache(path), policy_fingerprint=policy)


def test_ordinary_reruns_and_deselection_reselection_do_not_repeat_work(setup):
    session = EstimationSession()
    first = run(setup, session)
    second = run(setup, session)
    assert first.decisions == second.decisions
    setup[2].estimate.assert_called_once()


def test_fresh_session_and_reimport_reuse_unchanged_estimate(setup):
    run(setup)
    run(setup, revision=2)
    setup[2].estimate.assert_called_once()


def test_changed_description_policy_or_account_requires_new_estimate(setup):
    assignment, client, provider, path = setup
    session = EstimationSession()
    run(setup, session)
    changed = replace(assignment, description="Write 600 words.")
    run((changed, client, provider, path), session)
    run((changed, client, provider, path), session, policy="new-policy")
    client.scope_id = "other-account"
    run((changed, client, provider, path), session, policy="new-policy")
    assert provider.estimate.call_count == 4


def test_deadline_or_points_change_does_not_change_workload_cache(setup):
    assignment, client, provider, path = setup
    run(setup)
    run((replace(assignment, points_possible=100), client, provider, path))
    provider.estimate.assert_called_once()


def test_pdf_is_rechecked_on_reimport_but_not_on_widget_rerun(setup):
    assignment, client, provider, path = setup
    assignment = replace(assignment, description='<a href="/files/9">worksheet</a>')
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", make_pdf("Solve six problems."))
    setup = assignment, client, provider, path
    session = EstimationSession()
    run(setup, session)
    run(setup, session)
    client.fetch_pdf.assert_called_once()
    run(setup, session, revision=2)
    assert client.fetch_pdf.call_count == 2
    provider.estimate.assert_called_once()
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", make_pdf("Solve twelve problems."))
    run(setup, session, revision=3)
    assert provider.estimate.call_count == 2


def test_unavailable_model_is_attempted_once_per_import_not_per_assignment(setup):
    assignment, client, provider, path = setup
    provider.estimate.side_effect = ModelUnavailableError("private diagnostics")
    other = replace(assignment, assignment_id="canvas:canvas.example.edu:42:8")
    session = EstimationSession()
    result = run(setup, session, assignments=[assignment, other])
    assert all(d.fallback_reason == "model_unavailable" for d in result.decisions)
    run(setup, session, assignments=[assignment, other])
    provider.estimate.assert_called_once()
    assert not path.exists()
    run(setup, session, revision=2)
    assert provider.estimate.call_count == 2


def test_known_missing_pdf_skips_model(setup):
    assignment, client, provider, path = setup
    assignment = replace(assignment, description='<a href="/files/9">worksheet</a>')
    client.fetch_pdf.side_effect = CanvasFileError("unavailable")
    result = run((assignment, client, provider, path))
    assert result.decisions[0].fallback_reason == "missing_content"
    provider.estimate.assert_not_called()


def test_progress_only_reports_new_work(setup):
    assignment, client, provider, path = setup
    progress = Mock()
    session = EstimationSession()
    for _ in range(2):
        estimate_assignments([assignment], client, provider, session=session, revision=1,
                            cache=EstimateCache(path), on_progress=progress)
    progress.assert_called_once_with(1, 1)


def test_pdf_changes_invalidate_review_signature_even_when_minutes_stay_same(setup):
    assignment, client, provider, path = setup
    assignment = replace(assignment, description='<a href="/files/9">worksheet</a>')
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", make_pdf("Six problems."))
    setup = assignment, client, provider, path
    session = EstimationSession()
    first = run(setup, session)
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", make_pdf("Six different problems."))
    second = run(setup, session, revision=2)
    assert first.decisions[0].estimate.estimated_minutes == second.decisions[0].estimate.estimated_minutes
    assert first.signature != second.signature


def test_task_specific_provider_error_does_not_disable_other_assignments(setup):
    assignment, client, provider, path = setup
    answer = provider.estimate.return_value
    provider.estimate.side_effect = [ProviderError("Task input too large"), answer]
    other = replace(assignment, assignment_id="canvas:canvas.example.edu:42:8")
    result = run(setup, assignments=[assignment, other])
    assert result.decisions[0].fallback_reason == "provider_error"
    assert result.decisions[1].fallback_reason is None
    assert provider.estimate.call_count == 2


def test_transient_result_can_recover_on_reimport_with_new_review_signature(setup):
    _, _, provider, _ = setup
    session = EstimationSession()
    provider.estimate.side_effect = TimeoutError()
    first = run(setup, session)
    provider.estimate.side_effect = None
    second = run(setup, session, revision=2)
    assert first.decisions[0].fallback_reason == "timeout"
    assert second.decisions[0].fallback_reason is None
    assert first.signature != second.signature


def test_one_assignment_timeout_does_not_disable_later_work(setup):
    assignment, client, provider, path = setup
    answer = provider.estimate.return_value
    provider.estimate.side_effect = [TimeoutError(), answer]
    other = replace(assignment, assignment_id="canvas:canvas.example.edu:42:8")
    result = run(setup, assignments=[assignment, other])
    assert result.decisions[0].fallback_reason == "timeout"
    assert result.decisions[1].fallback_reason is None
    assert provider.estimate.call_count == 2


def test_pdf_linked_work_is_processed_first_but_display_order_is_preserved(setup):
    assignment, client, provider, path = setup
    pdf_task = replace(assignment, assignment_id="canvas:canvas.example.edu:42:8", title="PDF worksheet",
                       description='<a href="/files/9">worksheet</a>')
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", make_pdf("Solve six problems."))
    result = run(setup, assignments=[assignment, pdf_task])
    assert provider.estimate.call_args_list[0].args[0].title == "PDF worksheet"
    assert [d.estimate.assignment_id for d in result.decisions] == [assignment.assignment_id, pdf_task.assignment_id]


def test_changed_file_bytes_invalidate_reuse_even_if_extracted_text_is_same(setup):
    assignment, client, provider, path = setup
    assignment = replace(assignment, description='<a href="/files/9">worksheet</a>')
    data = make_pdf("Six problems.")
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", data)
    setup = assignment, client, provider, path
    session = EstimationSession()
    run(setup, session)
    client.fetch_pdf.return_value = DownloadedPdf(9, "worksheet.pdf", data + b"\n% revised metadata\n")
    run(setup, session, revision=2)
    assert provider.estimate.call_count == 2


def test_batch_budget_stops_new_preparation_and_model_calls(setup, monkeypatch):
    assignment, client, provider, path = setup
    times = iter([0, 91])
    monkeypatch.setattr("workload_planner.automatic_estimation.monotonic", lambda: next(times))
    result = run(setup)
    assert result.decisions[0].fallback_reason == "timeout"
    assert "batch" in result.decisions[0].estimate.explanation.lower()
    provider.estimate.assert_not_called()
    client.fetch_pdf.assert_not_called()
    assert not path.exists()
