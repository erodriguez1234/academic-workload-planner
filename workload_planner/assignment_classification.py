"""Conservative title hints for the six existing fallback categories.

This classifies task kind only. It does not estimate scope, read HTML, call a
model, or change the rule-based minute defaults. Unknown is a valid outcome.
"""

import re


# Whole-word boundaries prevent, for example, 'read' matching 'thread'.
_TITLE_PATTERNS: dict[str, str] = {
    "quiz": r"\b(?:quiz|quizzes)\b",
    "discussion": r"\bdiscussions?\b",
    "reading": (
        r"\breading\b|\bread\s+(?:(?:a|an|the)\s+)?"
        r"(?:chapters?|introduction|articles?|pages?|sections?|books?|text|excerpt)\b"
    ),
    "homework": (
        r"\bhomework\b|\bhw(?:\s*#?\s*\d+)?\b|\bproblem\s+sets?\b|"
        r"\bworksheets?\b|\b(?:review|practice)\s+problems\b"
    ),
    "essay": r"\bessays?\b|\bresearch\s+paper\b|\bargumentative\s+paper\b",
    "programming": (
        r"\bprogramming\b|\bcoding\s+(?:assignments?|exercises?|projects?|homework)\b|"
        r"\bimplement\s+\w+"
    ),
}


def infer_title_type(title: str) -> str:
    """Return one supported type, or unknown for weak/conflicting title signals."""
    normalized = " ".join(re.sub(r"[-_–—]", " ", title.casefold()).split())
    # Preparation for a quiz is different work from taking the quiz itself.
    if re.search(
        r"\b(?:review|study guide|practice)\b.*\b(?:quiz|quizzes)\b|"
        r"\b(?:quiz|quizzes)\b.*\b(?:review|study guide|practice)\b", normalized,
    ):
        return "unknown"
    # Short written responses do not fit either the reading or full essay default.
    if re.search(r"\breading\s+(?:response|reflection)\b|\bread\b.*\bwrite\b", normalized):
        return "unknown"
    matches = {kind for kind, pattern in _TITLE_PATTERNS.items() if re.search(pattern, normalized)}
    if "quiz" in matches and re.search(r"\breading\s+quiz\b", normalized):
        matches.discard("reading")
    # 'Homework' is often a generic label for a more specific deliverable.
    if len(matches) > 1:
        matches.discard("homework")
    return matches.pop() if len(matches) == 1 else "unknown"
