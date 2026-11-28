"""Never read or change the owner's real resume preferences during tests."""

import pytest
from unittest.mock import Mock


@pytest.fixture(autouse=True)
def isolated_resume_preferences(monkeypatch, tmp_path):
    monkeypatch.setattr("workload_planner.local_preferences.DEFAULT_PATH", tmp_path / "planner_preferences.json")
    monkeypatch.setattr("workload_planner.estimate_cache.DEFAULT_PATH", tmp_path / "estimation_cache.json")
    # Automatic page estimation must never reach the owner's running model or real PDFs.
    # Transport-specific tests override these defaults with their own response fixtures.
    connection = Mock()
    connection.connect.side_effect = ConnectionRefusedError("Synthetic offline model")
    monkeypatch.setattr("workload_planner.ollama_provider.HTTPConnection", Mock(return_value=connection))
    opener = Mock()
    opener.open.side_effect = OSError("Synthetic offline file service")
    monkeypatch.setattr("workload_planner.canvas_files.build_opener", Mock(return_value=opener))
