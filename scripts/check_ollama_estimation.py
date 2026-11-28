"""Opt-in local check: .venv/bin/python -m scripts.check_ollama_estimation.

Uses only the fictional worksheet below, never saved Canvas/Calendar state.
Requires an already-running Ollama with qwen3:4b; does not download anything.
This is a connectivity/behavior smoke check, not an accuracy benchmark.
"""

import json
from time import perf_counter

from workload_planner.llm_estimator import estimate_with_provider
from workload_planner.models import Assignment
from workload_planner.ollama_provider import OllamaProvider, PROMPT_VERSION

WORKSHEET = """Fictional worksheet, complete text. Find the derivative of each function:
1. f(x) = 3x^4 - 2x^2 + 7
2. f(x) = (x^2 + 1)(2x - 3)
3. f(x) = (x^2 + 3)/(x + 1)
4. f(x) = sin(3x^2)
5. f(x) = exp(2x + 1)
6. f(x) = ln(x^2 + 1)
Show intermediate steps and check each answer. The student attended the relevant
lectures and has practiced these rules. No proofs, research, coding, or extra
problems are required. This is all the worksheet content; no diagrams are needed.
"""


def main() -> int:
    assignment = Assignment(
        "synthetic-math-review", "Calculus I", "Derivative practice", "unknown", None,
        description="Complete the attached worksheet. Show your work and check your answers.",
    )
    provider = OllamaProvider()
    passed = True
    for label, text, expected_reason in [
        ("brief_description", "", "insufficient_information"),
        ("complete_worksheet", WORKSHEET, None),
        ("complete_worksheet_repeat", WORKSHEET, None),
    ]:
        start = perf_counter()
        decision = estimate_with_provider(assignment, provider, document_text=text)
        matched = decision.fallback_reason == expected_reason
        passed = passed and matched
        print(json.dumps({
            "trial": label, "prompt_version": PROMPT_VERSION,
            "elapsed_seconds": round(perf_counter() - start, 2),
            "expected_outcome_matched": matched,
            "fallback_reason": decision.fallback_reason,
            "minutes": decision.estimate.estimated_minutes,
            "method": decision.estimate.method,
            "explanation": decision.estimate.explanation,
            "insufficiency_reason": getattr(decision.assessment, "reason", None),
        }), flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
