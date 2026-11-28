"""Owner-only local reuse of estimates; never stores source descriptions/PDFs."""

import json
import math
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from time import time

from workload_planner.llm_estimator import EstimationDecision
from workload_planner.models import Assignment, DurationEstimate

DEFAULT_PATH = Path(__file__).resolve().parents[1] / ".local" / "estimation_cache.json"
CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
MAX_ENTRIES = 500
MAX_CACHE_BYTES = 2_000_000
_LOCK = RLock()


class EstimateCacheError(Exception):
    """Safe storage failure; corrupt data must never be silently overwritten."""


def _valid_key(key: object) -> bool:
    return isinstance(key, str) and re.fullmatch(r"[0-9a-f]{64}", key) is not None


def _validate(value: object) -> dict:
    if (not isinstance(value, dict) or set(value) != {"version", "entries"}
            or type(value["version"]) is not int or value["version"] != 1
            or not isinstance(value["entries"], dict) or len(value["entries"]) > MAX_ENTRIES):
        raise EstimateCacheError("Saved estimates are invalid; the file was not overwritten.")
    for key, record in value["entries"].items():
        if (not _valid_key(key) or not isinstance(record, dict)
                or set(record) != {"minutes", "method", "explanation", "fallback_reason", "created_at"}):
            raise EstimateCacheError("Saved estimates are invalid; the file was not overwritten.")
        minutes, method, explanation = record["minutes"], record["method"], record["explanation"]
        created = record["created_at"]
        reason = record["fallback_reason"]
        if (type(minutes) is not int or not 1 <= minutes <= 100_000
                or not isinstance(method, str) or len(method) > 220
                or not isinstance(explanation, str) or not explanation.strip() or len(explanation) > 4_000
                or isinstance(created, bool) or not isinstance(created, (int, float))
                or created < 0 or created > 1_000_000_000_000 or not math.isfinite(created)
                or reason not in (None, "insufficient_information")
                or (reason is None and not method.startswith("llm_v1:"))
                or (reason is not None and method != "rule_based_v1")):
            raise EstimateCacheError("Saved estimates are invalid; the file was not overwritten.")
    return value["entries"]


class EstimateCache:
    def __init__(self, path: Path | None = None) -> None:
        self.path = DEFAULT_PATH if path is None else path
        self.entries = self._read()

    def _read(self) -> dict:
        try:
            with self.path.open("rb") as file:
                data = file.read(MAX_CACHE_BYTES + 1)
            if len(data) > MAX_CACHE_BYTES:
                raise EstimateCacheError("Saved estimates exceed the storage limit.")
            return _validate(json.loads(data))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, UnicodeError, RecursionError):
            raise EstimateCacheError("Saved estimates could not be read; the file was not overwritten.") from None

    def get(self, key: str, assignment: Assignment, *, now: float | None = None) -> EstimationDecision | None:
        if not _valid_key(key):
            raise ValueError("Expected a SHA-256 cache key.")
        now = time() if now is None else now
        record = self.entries.get(key)
        if record is None or not 0 <= now - record["created_at"] <= CACHE_TTL_SECONDS:
            return None
        return EstimationDecision(DurationEstimate(
            assignment.assignment_id, record["minutes"], record["method"], record["explanation"],
        ), record["fallback_reason"])

    def put(self, key: str, decision: EstimationDecision, *, now: float | None = None) -> None:
        # Network/content retrieval failures are retried only on a later import, not persisted.
        if decision.fallback_reason not in (None, "insufficient_information"):
            return
        if not _valid_key(key):
            raise ValueError("Expected a SHA-256 cache key.")
        now = time() if now is None else now
        estimate = decision.estimate
        record = {"minutes": estimate.estimated_minutes, "method": estimate.method,
                  "explanation": estimate.explanation, "fallback_reason": decision.fallback_reason,
                  "created_at": now}
        with _LOCK:
            entries = self._read()  # Merge fresh data from other local browser sessions.
            entries = {k: v for k, v in entries.items() if 0 <= now - v["created_at"] <= CACHE_TTL_SECONDS}
            entries[key] = record
            entries = dict(sorted(entries.items(), key=lambda item: item[1]["created_at"])[-MAX_ENTRIES:])
            value = {"version": 1, "entries": entries}
            _validate(value)
            encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
            # Explanation lengths vary; trim oldest entries to honor the byte bound too.
            while len(encoded) > MAX_CACHE_BYTES and len(entries) > 1:
                del entries[next(iter(entries))]
                encoded = json.dumps(value, ensure_ascii=False).encode("utf-8")
            temporary = None
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with NamedTemporaryFile(mode="wb", dir=self.path.parent, delete=False) as file:
                    temporary = Path(file.name)
                    os.fchmod(file.fileno(), 0o600)
                    file.write(encoded)
                    file.flush()
                    os.fsync(file.fileno())
                os.replace(temporary, self.path)
                self.entries = entries
            except OSError:
                raise EstimateCacheError("Saved estimates could not be written; session estimates remain usable.") from None
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
