"""Real page interactions with synthetic Canvas and local model responses."""

import json
from unittest.mock import Mock

import pytest

from tests.test_canvas_ui import canvas, canvas_page, imported, FIRST_ID, SECOND_ID
from workload_planner.llm_estimator import ModelUnavailableError


@pytest.fixture
def inference(monkeypatch):
    method = Mock(return_value=json.dumps({"status": "sufficient", "estimated_minutes": 120,
        "explanation": "Conservative time for reading and composing."}))
    monkeypatch.setattr("workload_planner.ollama_provider.OllamaProvider.estimate", method)
    return method


def test_canvas_automatically_estimates_and_uses_minutes_without_new_button(canvas, inference):
    app = imported(canvas_page())
    assert not app.exception
    assert app.number_input(key=f"minutes_{FIRST_ID}").value == 120
    assert app.dataframe[1].value["Estimate source"].tolist() == ["Local Qwen"]
    assert not any("estimate" in button.label.lower() for button in app.button)
    app.button(key="generate").click().run()
    assert app.session_state["result"].tasks[0].required_minutes == 120
    inference.assert_called_once()


def test_reruns_selection_and_fresh_page_reuse_result(canvas, inference):
    app = imported(canvas_page())
    app.number_input(key="daily_limit").set_value(90).run()
    app.multiselect(key="canvas_assignment_ids").set_value([]).run()
    app.multiselect(key="canvas_assignment_ids").set_value([FIRST_ID]).run()
    imported(canvas_page())
    inference.assert_called_once()


def test_reestimate_updates_only_unedited_planning_minutes(canvas, inference):
    app = imported(canvas_page())
    canvas[1].return_value[0]["description"] = "A changed task with more work."
    inference.return_value = json.dumps({"status": "sufficient", "estimated_minutes": 180, "explanation": "More work."})
    app.button(key="canvas_import").click().run()
    assert app.number_input(key=f"minutes_{FIRST_ID}").value == 180
    app.number_input(key=f"minutes_{FIRST_ID}").set_value(75).run()
    canvas[1].return_value[0]["description"] = "Another changed task."
    inference.return_value = json.dumps({"status": "sufficient", "estimated_minutes": 240, "explanation": "More work again."})
    app.button(key="canvas_import").click().run()
    assert app.number_input(key=f"minutes_{FIRST_ID}").value == 75
    assert app.dataframe[1].value["Original estimate (min)"].tolist() == [240]
    refreshed = imported(canvas_page())
    assert refreshed.number_input(key=f"minutes_{FIRST_ID}").value == 75


def test_failure_is_visible_and_does_not_retry_until_reimport(canvas, inference):
    inference.side_effect = ModelUnavailableError("private diagnostic")
    app = imported(canvas_page())
    assert not app.exception
    assert app.number_input(key=f"minutes_{FIRST_ID}").value == 90
    assert app.dataframe[1].value["Estimate source"].tolist() == ["Rule-based fallback"]
    app.run()
    app.number_input(key="daily_limit").set_value(90).run()
    inference.assert_called_once()
    app.button(key="canvas_import").click().run()
    assert inference.call_count == 2


def test_sample_mode_never_calls_model(canvas, inference):
    app = canvas_page()
    app.radio(key="data_source").set_value("Sample data").run()
    app.button(key="generate").click().run()
    assert not app.exception
    assert sum(s.duration_minutes for s in app.session_state["result"].sessions) == 390
    inference.assert_not_called()


def test_corrupt_cache_warns_but_is_not_overwritten(canvas, inference):
    from workload_planner import estimate_cache
    estimate_cache.DEFAULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    estimate_cache.DEFAULT_PATH.write_text("corrupt")
    app = imported(canvas_page())
    assert not app.exception
    assert any("saved estimates" in item.value.lower() for item in app.warning)
    assert estimate_cache.DEFAULT_PATH.read_text() == "corrupt"
    assert app.number_input(key=f"minutes_{FIRST_ID}").value == 120


def test_only_selected_work_is_estimated(canvas, inference):
    app = imported(canvas_page())
    inference.assert_called_once()
    app.multiselect(key="canvas_assignment_ids").set_value([FIRST_ID, SECOND_ID]).run()
    assert inference.call_count == 2
    assert [call.args[0].title for call in inference.call_args_list] == ["Upload task", "Completed quiz"]


def test_automatic_results_do_not_become_student_adjustments(canvas, inference):
    from workload_planner import duration_storage
    app = imported(canvas_page())
    assert FIRST_ID not in app.session_state["duration_overrides"]
    assert not duration_storage.DEFAULT_PATH.exists()
    app.number_input(key=f"minutes_{FIRST_ID}").set_value(75).run()
    assert duration_storage.load_adjustments()[FIRST_ID] == 75


def test_pdf_retrieval_integrates_with_page_once_per_import(canvas, inference, monkeypatch):
    from tests.pdf_fixtures import make_pdf
    from workload_planner.canvas_files import DownloadedPdf
    canvas[1].return_value[0]["description"] = '<a href="/courses/42/files/9/download">worksheet</a>'
    fetch = Mock(return_value=DownloadedPdf(9, "worksheet.pdf", make_pdf("Solve six problems.")))
    monkeypatch.setattr("workload_planner.canvas_files.CanvasFileClient.fetch_pdf", fetch)
    app = imported(canvas_page())
    assert not app.exception
    assert "Solve six problems." in inference.call_args.args[0].document_text
    app.run()
    fetch.assert_called_once_with(42, 9)
    app.button(key="canvas_import").click().run()
    assert fetch.call_count == 2
    inference.assert_called_once()


def test_missing_pdf_uses_visible_fallback_without_model(canvas, inference):
    canvas[1].return_value[0]["description"] = '<a href="/files/9">worksheet</a>'
    app = imported(canvas_page())
    assert not app.exception
    assert app.number_input(key=f"minutes_{FIRST_ID}").value == 90
    assert app.dataframe[1].value["Estimate source"].tolist() == ["Rule-based fallback"]
    inference.assert_not_called()


def test_cache_write_failure_warning_survives_reruns(canvas, inference, monkeypatch):
    from workload_planner.estimate_cache import EstimateCacheError
    monkeypatch.setattr("workload_planner.estimate_cache.EstimateCache.put",
                        Mock(side_effect=EstimateCacheError("synthetic write failure")))
    app = imported(canvas_page())
    assert not app.exception
    app.run()
    assert any("saved estimates" in item.value.lower() for item in app.warning)
    inference.assert_called_once()
