"""Selected-assignment estimation and reuse, independent of Streamlit widgets."""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Callable
from time import monotonic

from workload_planner.assignment_documents import discover_documents, prepare_assignment_content, estimate_prepared_assignment
from workload_planner.canvas_files import CanvasFileClient
from workload_planner.estimate_cache import EstimateCache, EstimateCacheError
from workload_planner.estimator import estimate_duration
from workload_planner.llm_estimator import EstimationDecision, EstimationProvider
from workload_planner.models import Assignment, DurationEstimate
from workload_planner.ollama_provider import (
    SYSTEM_INSTRUCTIONS, OUTCOME_SCHEMA, PROMPT_VERSION, CONTEXT_TOKENS, OUTPUT_TOKENS, MAX_PROMPT_BYTES,
)

INFERENCE_TIMEOUT_SECONDS = 30
BATCH_BUDGET_SECONDS = 90


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


def policy_identity(provider: EstimationProvider) -> str:
    return _digest((
        "automatic_v2_pdfprep_v4_pypdf7.1.0", provider.provider_name, provider.model_name,
        getattr(provider, "thinking", False), SYSTEM_INSTRUCTIONS, OUTCOME_SCHEMA, PROMPT_VERSION,
        CONTEXT_TOKENS, OUTPUT_TOKENS, MAX_PROMPT_BYTES,
    ))


@dataclass
class EstimationSession:
    revision: int | None = None
    context: str = ""
    results: dict[str, EstimationDecision] = field(default_factory=dict)
    signatures: dict[str, str] = field(default_factory=dict)
    service_failure: str | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AutomaticEstimates:
    decisions: tuple[EstimationDecision, ...]
    signature: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def estimate_assignments(
    assignments: list[Assignment], client: CanvasFileClient, provider: EstimationProvider,
    *, session: EstimationSession, revision: int, cache: EstimateCache | None,
    policy_fingerprint: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> AutomaticEstimates:
    """Finish selected work before generation; memoize all outcomes for this import.

    Fresh imports re-prepare PDFs before consulting durable estimates. This detects
    changed files at unchanged URLs without repeated downloads on widget reruns.
    A definitely unavailable model stops further attempts until the next import;
    one task timing out does not suppress unrelated assignments.
    """
    policy = policy_fingerprint or policy_identity(provider)
    context = _digest((client.scope_id, policy))
    if session.context != context or session.revision != revision:
        session.context, session.revision = context, revision
        session.results.clear()
        session.signatures.clear()
        session.service_failure = None
        session.warnings.clear()
    keys = [_digest((context, a.assignment_id, a.course, a.title, a.assignment_type, a.description)) for a in assignments]
    total = sum(key not in session.results for key in keys)
    deadline = monotonic() + BATCH_BUDGET_SECONDS
    done = 0
    def priority(index: int) -> int:
        assignment = assignments[index]
        course_id = int(assignment.assignment_id.rsplit(":", 2)[1])
        links = discover_documents(assignment, client.site_url, course_id).links
        return 0 if any(link.file_id is not None for link in links) else 1

    pending = [index for index, key in enumerate(keys) if key not in session.results]
    # Give the strongest available sources a chance before spending the soft batch budget.
    for index in sorted(pending, key=priority):
        assignment, key = assignments[index], keys[index]
        if key in session.results:
            continue
        done += 1
        if on_progress is not None:
            on_progress(done, total)
        if monotonic() >= deadline:
            baseline = estimate_duration(assignment)
            session.results[key] = EstimationDecision(DurationEstimate(
                baseline.assignment_id, baseline.estimated_minutes, baseline.method,
                "The automatic estimation batch reached its time budget. Using rule-based fallback. " + baseline.explanation,
            ), "timeout")
            session.signatures[key] = _digest((key, "batch_timeout"))
            continue
        course_id = int(assignment.assignment_id.rsplit(":", 2)[1])
        prepared = prepare_assignment_content(assignment, client, course_id=course_id)
        durable_key = _digest((key, prepared.document_text, prepared.issues, prepared.document_fingerprint))
        decision = cache.get(durable_key, assignment) if cache is not None else None
        if decision is None:
            if monotonic() >= deadline:
                baseline = estimate_duration(assignment)
                decision = EstimationDecision(DurationEstimate(
                    baseline.assignment_id, baseline.estimated_minutes, baseline.method,
                    "The automatic estimation batch reached its time budget. Using rule-based fallback. " + baseline.explanation,
                ), "timeout")
            elif session.service_failure is not None and not prepared.essential_content_missing:
                baseline = estimate_duration(assignment)
                decision = EstimationDecision(DurationEstimate(
                    baseline.assignment_id, baseline.estimated_minutes, baseline.method,
                    "Local estimation is unavailable for this import. Using rule-based fallback. " + baseline.explanation,
                ), session.service_failure)
            else:
                decision = estimate_prepared_assignment(
                    assignment, prepared, provider,
                    timeout_seconds=min(INFERENCE_TIMEOUT_SECONDS, max(0.01, deadline - monotonic())),
                )
            if decision.fallback_reason == "model_unavailable":
                session.service_failure = decision.fallback_reason
            if cache is not None:
                try:
                    cache.put(durable_key, decision)
                except EstimateCacheError:
                    message = "Saved estimates could not be updated. Estimates remain usable in this session."
                    if message not in session.warnings:
                        session.warnings.append(message)
        session.results[key] = decision
        session.signatures[key] = _digest((
            durable_key, decision.estimate.estimated_minutes, decision.estimate.method,
            decision.estimate.explanation, decision.fallback_reason,
        ))
    return AutomaticEstimates(tuple(session.results[key] for key in keys),
                             tuple(session.signatures[key] for key in keys), tuple(session.warnings))
