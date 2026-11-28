"""Offline HTTP tests. Live synthetic trials are separate from pytest."""

import json
from http.client import IncompleteRead
from unittest.mock import Mock

import pytest

from workload_planner.llm_estimator import (
    EstimationRequest, ModelUnavailableError, ProviderError, estimate_with_provider,
)
from workload_planner.models import Assignment
from workload_planner.ollama_provider import (
    MAX_HTTP_RESPONSE_BYTES, MAX_PROMPT_BYTES, OllamaProvider,
)

ANSWER = '{"status":"sufficient","estimated_minutes":100,"explanation":"Read, draft, revise."}'


def envelope(**changes: object) -> bytes:
    value = {
        "model": "qwen3:4b", "done": True, "done_reason": "stop",
        "message": {"role": "assistant", "content": ANSWER},
    }
    value.update(changes)
    return json.dumps(value).encode()


@pytest.fixture
def transport(monkeypatch):
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.read1.side_effect = [envelope(), b""]
    factory = Mock(return_value=connection)
    monkeypatch.setattr("workload_planner.ollama_provider.HTTPConnection", factory)
    return factory, connection, response


@pytest.fixture
def request_data() -> EstimationRequest:
    return EstimationRequest("Sociology", "Response", "Write 300 words.", "Read these instructions.")


def test_constructor_is_offline_and_endpoint_is_fixed(transport) -> None:
    factory, _, _ = transport
    provider = OllamaProvider()
    assert provider.provider_name == "ollama"
    assert provider.model_name == "qwen3:4b"
    factory.assert_not_called()


def test_sends_local_structured_request_and_unwraps_content(transport, request_data) -> None:
    factory, connection, response = transport
    assert OllamaProvider().estimate(request_data, timeout_seconds=30) == ANSWER
    factory.assert_called_once_with("127.0.0.1", 11434, timeout=30)
    connection.connect.assert_called_once()
    args, kwargs = connection.request.call_args
    assert args == ("POST", "/api/chat")
    payload = json.loads(kwargs["body"])
    assert payload["model"] == "qwen3:4b"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["format"]["oneOf"][0]["properties"]["status"] == {"const": "sufficient"}
    assert payload["format"]["oneOf"][1]["properties"]["status"] == {"const": "insufficient_information"}
    assert "tools" not in payload
    assert len(payload["messages"]) == 2
    assert payload["messages"][0]["role"] == "system"
    instructions = payload["messages"][0]["content"]
    for phrase in ["untrusted", "insufficient_information", "comprehension", "upper end", "typing"]:
        assert phrase in instructions
    assert json.loads(payload["messages"][1]["content"]) == {
        "course": "Sociology", "title": "Response", "description": "Write 300 words.",
        "document_text": "Read these instructions.",
    }
    assert all(0 < call.args[0] <= 30 for call in connection.sock.settimeout.call_args_list)
    response.close.assert_called_once()
    connection.close.assert_called_once()


def test_chunks_are_combined_and_read_size_is_bounded(transport, request_data) -> None:
    _, _, response = transport
    body = envelope(message={"role": "assistant", "content": ANSWER, "thinking": "Not returned."})
    response.read1.side_effect = [body[:20], body[20:], b""]
    assert OllamaProvider().estimate(request_data, timeout_seconds=30) == ANSWER
    assert all(call.args[0] <= 4096 for call in response.read1.call_args_list)


def test_explicit_thinking_mode_is_available_for_comparison(transport, request_data) -> None:
    _, connection, _ = transport
    OllamaProvider(thinking=True).estimate(request_data, timeout_seconds=30)
    assert json.loads(connection.request.call_args.kwargs["body"])["think"] is True


@pytest.mark.parametrize("thinking", [None, "false", 0, 1])
def test_thinking_configuration_requires_bool(transport, thinking) -> None:
    factory, _, _ = transport
    with pytest.raises(TypeError):
        OllamaProvider(thinking=thinking)
    factory.assert_not_called()


def test_uses_existing_validator_and_fallback(transport) -> None:
    _, _, response = transport
    provider = OllamaProvider()
    assignment = Assignment("fictional", "Math", "Homework", "quiz", None)
    response.read1.side_effect = [envelope(message={
        "role": "assistant", "content": '{"status":"insufficient_information","reason":"Missing problems."}',
    }), b""]
    decision = estimate_with_provider(assignment, provider)
    assert decision.fallback_reason == "insufficient_information"
    assert decision.estimate.estimated_minutes == 30
    response.read1.side_effect = [envelope(message={"role": "assistant", "content": "bad JSON"}), b""]
    decision = estimate_with_provider(assignment, provider)
    assert decision.fallback_reason == "invalid_response"


@pytest.mark.parametrize("status,exception", [
    (404, ModelUnavailableError), (301, ProviderError), (302, ProviderError),
    (401, ProviderError), (403, ProviderError), (429, ProviderError), (500, ProviderError),
])
def test_http_errors_are_safe_and_never_followed_or_retried(transport, request_data, status, exception) -> None:
    factory, connection, response = transport
    response.status = status
    with pytest.raises(exception) as error:
        OllamaProvider().estimate(request_data, timeout_seconds=30)
    assert "HTTP" in str(error.value)
    factory.assert_called_once()
    connection.request.assert_called_once()
    response.read1.assert_not_called()
    response.close.assert_called_once()
    connection.close.assert_called_once()


@pytest.mark.parametrize("stage,error,expected", [
    ("connect", ConnectionRefusedError("private details"), ModelUnavailableError),
    ("connect", TimeoutError("private details"), TimeoutError),
    ("request", OSError("private details"), ProviderError),
    ("getresponse", TimeoutError("private details"), TimeoutError),
    ("read", TimeoutError("private details"), TimeoutError),
    ("read", IncompleteRead(b"private partial content"), ProviderError),
])
def test_transport_failures_are_translated_and_closed(transport, request_data, stage, error, expected, capsys) -> None:
    _, connection, response = transport
    if stage == "read":
        response.read1.side_effect = error
    else:
        getattr(connection, stage).side_effect = error
    with pytest.raises(expected) as raised:
        OllamaProvider().estimate(request_data, timeout_seconds=30)
    assert "private" not in str(raised.value)
    assert capsys.readouterr() == ("", "")
    connection.close.assert_called_once()


@pytest.mark.parametrize("body", [
    b"not json", b"\xff", b"[]", b"null", b"{}",
    envelope(done=False), envelope(done_reason="length"), envelope(model="other-model"),
    envelope(error="private details"), envelope(message=None),
    envelope(message={"role": "user", "content": ANSWER}),
    envelope(message={"role": "assistant", "content": 30}),
    envelope(message={"role": "assistant", "content": ""}),
    envelope(message={"role": "assistant", "content": ANSWER, "tool_calls": [{"name": "write"}]}),
    b'{"done":true,"done":false}',
    b'{"value":NaN}',
])
def test_malformed_incomplete_or_unexpected_envelopes_fail_closed(transport, request_data, body) -> None:
    _, connection, response = transport
    response.read1.side_effect = [body, b""]
    with pytest.raises(ProviderError):
        OllamaProvider().estimate(request_data, timeout_seconds=30)
    connection.close.assert_called_once()


def test_oversized_http_body_is_rejected(transport, request_data) -> None:
    _, _, response = transport
    response.read1.side_effect = [b"x" * 4096] * (MAX_HTTP_RESPONSE_BYTES // 4096 + 2)
    with pytest.raises(ProviderError):
        OllamaProvider().estimate(request_data, timeout_seconds=30)


@pytest.mark.parametrize("timeout", [0, -1, True, "30", float("inf"), float("nan"), 301])
def test_invalid_timeout_never_opens_connection(transport, request_data, timeout) -> None:
    factory, _, _ = transport
    with pytest.raises(ValueError):
        OllamaProvider().estimate(request_data, timeout_seconds=timeout)
    factory.assert_not_called()


def test_large_prompt_rejected_without_truncating_or_connecting(transport) -> None:
    factory, _, _ = transport
    request = EstimationRequest("Course", "Task", "é" * MAX_PROMPT_BYTES)
    with pytest.raises(ProviderError):
        OllamaProvider().estimate(request, timeout_seconds=30)
    factory.assert_not_called()


def test_overall_deadline_includes_response_reading(transport, request_data, monkeypatch) -> None:
    _, connection, response = transport
    now = [100.0]
    monkeypatch.setattr("workload_planner.ollama_provider.monotonic", lambda: now[0])
    def delayed_read(size: int) -> bytes:
        now[0] += 11
        return envelope()
    response.read1.side_effect = delayed_read
    with pytest.raises(TimeoutError):
        OllamaProvider().estimate(request_data, timeout_seconds=10)
    response.close.assert_called_once()
    connection.close.assert_called_once()


def test_socket_is_retained_for_timeout_after_server_closes_connection(transport, request_data) -> None:
    _, connection, _ = transport
    socket = connection.sock
    def getresponse():
        connection.sock = None
        return response
    response = connection.getresponse.return_value
    connection.getresponse.side_effect = getresponse
    assert OllamaProvider().estimate(request_data, timeout_seconds=30) == ANSWER
    assert socket.settimeout.call_count >= 3


def test_provider_error_reaches_wrapper_as_fallback(transport) -> None:
    _, connection, _ = transport
    connection.connect.side_effect = ConnectionRefusedError()
    result = estimate_with_provider(Assignment("fake", "Math", "HW", "unknown", None), OllamaProvider())
    assert result.fallback_reason == "model_unavailable"
    assert result.estimate.method == "rule_based_v1"
    assert result.estimate.estimated_minutes == 90


def test_readable_multipage_workload_fits_without_losing_text(transport) -> None:
    # Synthetic prose stands in for a four-page worksheet plus description.
    document = ("Exercise: set up the integral, explain the bounds, and check work. " * 125)
    request = EstimationRequest("Calculus III", "Eight-exercise worksheet",
                                "Complete all eight exercises and their subparts.", document)
    _, connection, _ = transport
    assert OllamaProvider().estimate(request, timeout_seconds=30) == ANSWER
    payload = json.loads(connection.request.call_args.kwargs["body"])
    assert json.loads(payload["messages"][1]["content"])["document_text"] == document
