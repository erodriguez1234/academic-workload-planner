"""Thin Streamlit progress/status layer around automatic local estimation."""

import streamlit as st

from workload_planner.automatic_estimation import EstimationSession, AutomaticEstimates, estimate_assignments
from workload_planner.canvas_client import CanvasClient
from workload_planner.canvas_files import CanvasFileClient
from workload_planner.estimate_cache import EstimateCache, EstimateCacheError
from workload_planner.models import Assignment
from workload_planner.ollama_provider import OllamaProvider


def canvas_estimates(assignments: list[Assignment], client: CanvasClient, revision: int) -> AutomaticEstimates:
    session = st.session_state.setdefault("canvas_estimation_state", EstimationSession())
    cache_warning = None
    try:
        cache = EstimateCache()
    except EstimateCacheError:
        cache = None
        cache_warning = "Saved estimates could not be read. Estimating in this session; the existing file was not overwritten."
    progress = None

    def report(done: int, total: int) -> None:
        nonlocal progress
        if progress is None:
            progress = st.empty()
        progress.info(f"Preparing local estimates: {done} of {total}. PDF checks and the first model response may take a moment.")

    result = estimate_assignments(
        assignments, CanvasFileClient.from_canvas_client(client), OllamaProvider(),
        session=session, revision=revision, cache=cache, on_progress=report,
    )
    if progress is not None:
        progress.empty()
    st.session_state["canvas_estimation_warnings"] = tuple(
        ([cache_warning] if cache_warning else []) + list(result.warnings)
    )
    return result
