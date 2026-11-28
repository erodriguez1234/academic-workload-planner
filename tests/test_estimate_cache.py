"""Private local result reuse; no prompts, documents, credentials or real files."""

import json
import stat
from unittest.mock import Mock

import pytest

from workload_planner.estimate_cache import EstimateCache, EstimateCacheError, CACHE_TTL_SECONDS
from workload_planner.llm_estimator import EstimationDecision
from workload_planner.models import Assignment, DurationEstimate

KEY = "a" * 64


@pytest.fixture
def assignment():
    return Assignment("canvas:example.edu:42:7", "Private course", "Private title", "unknown", None,
                      description="Private assignment instructions")


def decision(assignment):
    return EstimationDecision(DurationEstimate(assignment.assignment_id, 120,
        "llm_v1:ollama:qwen3:4b", "Provisional reading and revision time."))


def test_cache_round_trip_permissions_and_minimized_content(tmp_path, assignment):
    path = tmp_path / "estimates.json"
    cache = EstimateCache(path)
    cache.put(KEY, decision(assignment), now=100)
    restored = EstimateCache(path).get(KEY, assignment, now=101)
    assert restored.estimate == decision(assignment).estimate
    assert restored.fallback_reason is None
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    text = path.read_text()
    for private in (assignment.assignment_id, assignment.course, assignment.title, assignment.description):
        assert private not in text


def test_expired_results_are_not_reused(tmp_path, assignment):
    cache = EstimateCache(tmp_path / "cache.json")
    cache.put(KEY, decision(assignment), now=100)
    assert cache.get(KEY, assignment, now=100 + CACHE_TTL_SECONDS + 1) is None


def test_transient_failure_is_not_persisted(tmp_path, assignment):
    path = tmp_path / "cache.json"
    cache = EstimateCache(path)
    fallback = EstimationDecision(DurationEstimate(assignment.assignment_id, 90, "rule_based_v1", "Fallback."), "timeout")
    cache.put(KEY, fallback, now=100)
    assert not path.exists()


def test_insufficiency_can_be_reused(tmp_path, assignment):
    cache = EstimateCache(tmp_path / "cache.json")
    value = EstimationDecision(DurationEstimate(assignment.assignment_id, 90, "rule_based_v1", "Insufficient information; baseline."), "insufficient_information")
    cache.put(KEY, value, now=100)
    assert cache.get(KEY, assignment, now=101).fallback_reason == "insufficient_information"


@pytest.mark.parametrize("raw", ["bad JSON", "[]", '{"version":99,"entries":{}}',
    '{"version":1,"entries":{"bad-key":{}}}'])
def test_corrupt_cache_is_preserved_on_read_and_write(tmp_path, assignment, raw):
    path = tmp_path / "cache.json"
    path.write_text(raw)
    with pytest.raises(EstimateCacheError):
        EstimateCache(path)
    assert path.read_text() == raw


def test_invalid_cached_minutes_are_rejected(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text(json.dumps({"version": 1, "entries": {KEY: {
        "minutes": True, "method": "llm_v1:ollama:qwen3:4b", "explanation": "Work.",
        "fallback_reason": None, "created_at": 100,
    }}}))
    with pytest.raises(EstimateCacheError):
        EstimateCache(path)


def test_failed_atomic_replace_keeps_previous_file(tmp_path, assignment, monkeypatch):
    path = tmp_path / "cache.json"
    cache = EstimateCache(path)
    cache.put(KEY, decision(assignment), now=100)
    before = path.read_bytes()
    monkeypatch.setattr("workload_planner.estimate_cache.os.replace", Mock(side_effect=OSError("private")))
    with pytest.raises(EstimateCacheError):
        cache.put("b" * 64, decision(assignment), now=101)
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]
