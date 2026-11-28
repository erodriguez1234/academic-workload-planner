"""Provider-neutral estimate validation and baseline fallback; no model transport.

Provider JSON has exactly one of these shapes:
  {"status": "sufficient", "estimated_minutes": 120, "explanation": "..."}
  {"status": "insufficient_information", "reason": "..."}

Sufficiency is a provider judgment, not proof of accuracy. A future content
preparer must report known essential gaps rather than relying on that judgment.
"""

import json
import re
from dataclasses import dataclass, field, replace
from typing import Literal, Protocol

from workload_planner.estimator import estimate_duration
from workload_planner.models import Assignment, DurationEstimate

# Operational limits, not claims about realistic workloads or model context size.
MAX_ESTIMATED_MINUTES = 100_000  # Matches the current planning-minute widget limit.
MAX_CONTENT_CHARACTERS = 60_000
MAX_RESPONSE_CHARACTERS = 16_000
MAX_EXPLANATION_CHARACTERS = 2_000
DEFAULT_TIMEOUT_SECONDS = 60.0
MAX_TIMEOUT_SECONDS = 300.0


class InvalidEstimationResponse(ValueError):
    """The provider's response cannot safely become an estimate."""


class ProviderError(Exception):
    """Expected provider failure; adapters translate transport errors into this."""


class ModelUnavailableError(ProviderError):
    """The configured model or local model service is unavailable."""


class InputTooLargeError(ProviderError):
    """Prepared content exceeds this provider's bounded prompt capacity."""


def _validate_response_text(value: object) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_EXPLANATION_CHARACTERS:
        raise InvalidEstimationResponse("Response text must be nonblank and bounded.")


@dataclass(frozen=True)
class SufficientEstimate:
    """Validated model estimate; its explanation remains untrusted text."""

    estimated_minutes: int
    explanation: str

    def __post_init__(self) -> None:
        # Python treats bool as an int subclass; True must not mean one minute.
        if (type(self.estimated_minutes) is not int
                or not 1 <= self.estimated_minutes <= MAX_ESTIMATED_MINUTES):
            raise InvalidEstimationResponse("Minutes must be a bounded positive integer.")
        _validate_response_text(self.explanation)


@dataclass(frozen=True)
class InsufficientInformation:
    """The provider cannot estimate the work from the supplied content."""

    reason: str

    def __post_init__(self) -> None:
        _validate_response_text(self.reason)


# The | means either outcome is allowed; it does not mix their fields together.
ProviderOutcome = SufficientEstimate | InsufficientInformation


@dataclass(frozen=True)
class EstimationRequest:
    """Untrusted assignment data only: no credentials, deadlines, or write tools.

    document_text is already-extracted text, not a path or URL to open. Nothing
    here executes HTML, downloads documents, or builds a model prompt.
    """

    course: str
    title: str
    description: str
    document_text: str = ""

    def __post_init__(self) -> None:
        for value in (self.course, self.title, self.description, self.document_text):
            if not isinstance(value, str):
                raise TypeError("Estimation input fields must be strings.")
        if not self.course.strip() or not self.title.strip():
            raise ValueError("Course and title must not be blank.")


class EstimationProvider(Protocol):
    """Interface implemented by mocks now and a local transport adapter later.

    Adapters must enforce timeout_seconds on I/O, bound response reads, keep
    request data separate from trusted estimation instructions, and expose no
    model tools. Return raw outcome JSON, not an Ollama HTTP envelope. Translate
    expected errors to ProviderError/ModelUnavailableError or TimeoutError.
    Merely passing a timeout cannot interrupt arbitrary Python provider code.
    """

    provider_name: str
    model_name: str

    def estimate(self, request: EstimationRequest, *, timeout_seconds: float) -> str:
        """Return one bounded JSON outcome; do not retry automatically."""
        ...


FallbackReason = Literal[
    "insufficient_information", "timeout", "model_unavailable", "provider_error",
    "invalid_response", "missing_content", "input_too_large",
]


@dataclass(frozen=True)
class EstimationDecision:
    """An existing planner estimate plus separate fallback/assessment metadata.

    The contained DurationEstimate retains its existing mutable model contract.
    assessment may contain private model text; do not log it by default.
    """

    estimate: DurationEstimate
    fallback_reason: FallbackReason | None = None
    assessment: ProviderOutcome | None = field(default=None, repr=False)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidEstimationResponse("Duplicate JSON fields are not supported.")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise InvalidEstimationResponse("Non-finite JSON numbers are not supported.")


def parse_estimation_response(raw: object) -> ProviderOutcome:
    """Strict JSON validation: no coercion, code fences, or unknown fields.

    Errors deliberately exclude raw responses, which may contain private text.
    """
    if not isinstance(raw, str) or len(raw) > MAX_RESPONSE_CHARACTERS:
        raise InvalidEstimationResponse("Response must be bounded JSON text.")
    try:
        payload = json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise InvalidEstimationResponse("Response must be unambiguous valid JSON.") from None
    if not isinstance(payload, dict):
        raise InvalidEstimationResponse("Response must be a JSON object.")
    if (payload.get("status") == "sufficient"
            and set(payload) == {"status", "estimated_minutes", "explanation"}):
        return SufficientEstimate(payload["estimated_minutes"], payload["explanation"])
    if (payload.get("status") == "insufficient_information"
            and set(payload) == {"status", "reason"}):
        return InsufficientInformation(payload["reason"])
    raise InvalidEstimationResponse("Response fields do not match a supported outcome.")


_FALLBACK_MESSAGES: dict[FallbackReason, str] = {
    "insufficient_information": "The model reported insufficient assignment information.",
    "timeout": "The estimation request timed out.",
    "model_unavailable": "The configured model is unavailable.",
    "provider_error": "The estimation provider could not complete the request.",
    "invalid_response": "The model response did not meet the estimation contract.",
    "missing_content": "Essential assignment content is known to be missing.",
    "input_too_large": "Assignment content exceeds the input limit for this estimator or local model.",
}


def _fallback(
    assignment: Assignment, reason: FallbackReason, assessment: ProviderOutcome | None = None,
) -> EstimationDecision:
    baseline = estimate_duration(assignment)
    estimate = DurationEstimate(
        baseline.assignment_id, baseline.estimated_minutes, baseline.method,
        f"{_FALLBACK_MESSAGES[reason]} Using rule-based fallback. {baseline.explanation}",
    )
    return EstimationDecision(estimate, reason, assessment)


def estimate_with_provider(
    assignment: Assignment,
    provider: EstimationProvider,
    *,
    document_text: str = "",
    essential_content_missing: bool = False,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> EstimationDecision:
    """Attempt one estimate, falling back only for expected operational failures.

    Configuration/programming errors remain visible. No network, persistence,
    student adjustment, scheduling, or UI logic is implemented here.
    """
    # This bounded comparison also rejects NaN and infinity without conversion.
    if (isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float))
            or not 0 < timeout_seconds <= MAX_TIMEOUT_SECONDS):
        raise ValueError("timeout_seconds must be finite and between 0 (exclusive) and 300.")
    if type(essential_content_missing) is not bool:
        raise TypeError("essential_content_missing must be a bool.")
    request = EstimationRequest(assignment.course, assignment.title, assignment.description, document_text)
    for identity in (provider.provider_name, provider.model_name):
        if (not isinstance(identity, str)
                or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}", identity) is None):
            raise ValueError("Provider/model identity must be a bounded identifier.")
    if essential_content_missing:
        return _fallback(assignment, "missing_content")
    content_size = sum(len(value) for value in (
        request.course, request.title, request.description, request.document_text,
    ))
    if content_size > MAX_CONTENT_CHARACTERS:
        return _fallback(assignment, "input_too_large")
    try:
        raw = provider.estimate(request, timeout_seconds=timeout_seconds)
    except TimeoutError:
        return _fallback(assignment, "timeout")
    except ModelUnavailableError:
        return _fallback(assignment, "model_unavailable")
    except InputTooLargeError:
        return _fallback(assignment, "input_too_large")
    except ProviderError:
        return _fallback(assignment, "provider_error")
    try:
        outcome = parse_estimation_response(raw)
    except InvalidEstimationResponse:
        return _fallback(assignment, "invalid_response")
    if isinstance(outcome, InsufficientInformation):
        decision = _fallback(assignment, "insufficient_information", outcome)
        return replace(decision, estimate=replace(
            decision.estimate, explanation=decision.estimate.explanation + " Model assessment: " + outcome.reason,
        ))
    return EstimationDecision(DurationEstimate(
        assignment.assignment_id, outcome.estimated_minutes,
        f"llm_v1:{provider.provider_name}:{provider.model_name}", outcome.explanation,
    ), assessment=outcome)
