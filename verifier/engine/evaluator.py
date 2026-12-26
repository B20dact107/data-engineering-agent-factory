"""Pure invariant evaluation logic (INV-01, INV-02, INV-03, INV-06).

Kept strictly independent of Docker/Kafka so both unit tests and sabotage/mutation
tests can prove the verifier catches real correctness failures.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ActualSnapshot:
    pg_event_ids: set[str]
    pg_total_rows: int
    pg_buckets: dict[str, dict[str, int]]
    dlq_keys_or_ids: set[str]
    ch_distinct_event_ids: set[str]
    ch_total_rows_final: int
    ch_buckets: dict[str, dict[str, int]]
    recovery_seconds: float = 0.0
    bootstrap_seconds: float = 0.0
    all_services_healthy: bool = True


def _compare_buckets(
    expected: dict[str, dict[str, int]],
    actual: dict[str, dict[str, int]],
) -> list[dict[str, Any]]:
    mismatches: list[dict[str, Any]] = []
    all_keys = sorted(set(expected.keys()) | set(actual.keys()))
    for key in all_keys:
        exp = expected.get(key)
        act = actual.get(key)
        if exp != act:
            mismatches.append({"bucket": key, "expected": exp, "actual": act})
    return mismatches


def evaluate_invariants(
    *,
    invariants: list[str],
    ground_truth: dict[str, Any],
    snapshot: ActualSnapshot,
    expectations: dict[str, Any],
) -> list[dict[str, Any]]:
    expected_valid = set(ground_truth.get("valid_event_ids", []))
    expected_poison = set(ground_truth.get("poison_event_ids", []))
    expected_buckets = dict(ground_truth.get("merchant_hour_buckets", {}))

    results: list[dict[str, Any]] = []

    for inv in invariants:
        if inv == "INV-01":
            missing_valid = sorted(expected_valid - snapshot.pg_event_ids)
            missing_dlq = sorted(expected_poison - snapshot.dlq_keys_or_ids)
            max_missing_valid = int(expectations.get("missing_valid_events", 0))
            max_missing_dlq = int(expectations.get("missing_dlq_events", 0))
            max_recovery = float(expectations.get("max_recovery_seconds", 30.0))
            ok = (
                len(missing_valid) <= max_missing_valid
                and len(missing_dlq) <= max_missing_dlq
                and snapshot.recovery_seconds <= max_recovery
            )
            results.append(
                {
                    "id": "INV-01",
                    "status": "PASS" if ok else "FAIL",
                    "expected": {
                        "missing_valid": max_missing_valid,
                        "missing_dlq": max_missing_dlq,
                        "max_recovery_seconds": max_recovery,
                    },
                    "actual": {
                        "missing_valid": len(missing_valid),
                        "missing_dlq": len(missing_dlq),
                        "recovery_seconds": round(snapshot.recovery_seconds, 2),
                        "sample_missing_valid": missing_valid[:5],
                    },
                }
            )
        elif inv == "INV-02":
            pg_duplicates = snapshot.pg_total_rows - len(snapshot.pg_event_ids)
            ch_duplicates = snapshot.ch_total_rows_final - len(snapshot.ch_distinct_event_ids)
            ch_missing = len(expected_valid - snapshot.ch_distinct_event_ids)
            max_pg_dup = int(expectations.get("pg_duplicates", 0))
            max_ch_dup = int(expectations.get("ch_duplicates", 0))
            ok = pg_duplicates <= max_pg_dup and ch_duplicates <= max_ch_dup and ch_missing == 0
            results.append(
                {
                    "id": "INV-02",
                    "status": "PASS" if ok else "FAIL",
                    "expected": {
                        "pg_duplicates": max_pg_dup,
                        "ch_duplicates": max_ch_dup,
                        "ch_distinct_count": len(expected_valid),
                    },
                    "actual": {
                        "pg_duplicates": pg_duplicates,
                        "ch_duplicates": ch_duplicates,
                        "ch_distinct_count": len(snapshot.ch_distinct_event_ids),
                        "ch_missing": ch_missing,
                    },
                }
            )
        elif inv == "INV-03":
            pg_mismatches = _compare_buckets(expected_buckets, snapshot.pg_buckets)
            ch_mismatches = _compare_buckets(expected_buckets, snapshot.ch_buckets)
            max_mismatches = int(expectations.get("mismatched_buckets", 0))
            ok = len(pg_mismatches) <= max_mismatches and len(ch_mismatches) <= max_mismatches
            results.append(
                {
                    "id": "INV-03",
                    "status": "PASS" if ok else "FAIL",
                    "expected": {
                        "pg_mismatched_buckets": max_mismatches,
                        "ch_mismatched_buckets": max_mismatches,
                    },
                    "actual": {
                        "pg_mismatched_buckets": len(pg_mismatches),
                        "ch_mismatched_buckets": len(ch_mismatches),
                        "sample_pg_mismatches": pg_mismatches[:3],
                        "sample_ch_mismatches": ch_mismatches[:3],
                    },
                }
            )
        elif inv == "INV-06":
            max_bootstrap = float(expectations.get("max_bootstrap_seconds", 90.0))
            ok = snapshot.all_services_healthy and snapshot.bootstrap_seconds <= max_bootstrap
            results.append(
                {
                    "id": "INV-06",
                    "status": "PASS" if ok else "FAIL",
                    "expected": {
                        "all_services_healthy": True,
                        "max_bootstrap_seconds": max_bootstrap,
                    },
                    "actual": {
                        "all_services_healthy": snapshot.all_services_healthy,
                        "bootstrap_seconds": round(snapshot.bootstrap_seconds, 2),
                    },
                }
            )
        else:
            results.append(
                {
                    "id": inv,
                    "status": "FAIL",
                    "expected": "supported invariant evaluator",
                    "actual": f"unsupported invariant id: {inv}",
                }
            )
    return results
