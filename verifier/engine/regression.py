"""Baseline storage and INV-04 / INV-05 performance regression gate."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_baseline(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Baseline file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_baseline(
    *,
    path: Path,
    scenario_id: str,
    git_sha: str,
    metrics: dict[str, float],
    environment: str = "docker-compose-core",
    provisional: bool = False,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "scenario_id": scenario_id,
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_sha": git_sha,
        "environment": environment,
        "provisional": provisional,
        "metrics": metrics,
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _pct_delta(base: float, curr: float) -> float:
    if base <= 0:
        return 0.0
    return round(((curr - base) / base) * 100.0, 2)


def _check_upper_bound(
    *,
    metric: str,
    base: float,
    curr: float,
    max_pct: float,
    max_abs: float = 0.0,
) -> dict[str, Any]:
    delta_abs = round(curr - base, 4)
    delta_pct = _pct_delta(base, curr)
    allowed_limit = max(base * (1.0 + max_pct / 100.0), base + max_abs)
    passed = curr <= allowed_limit
    return {
        "metric": metric,
        "baseline": base,
        "actual": curr,
        "delta_abs": delta_abs,
        "delta_pct": delta_pct,
        "allowed_limit": round(allowed_limit, 4),
        "status": "PASS" if passed else "FAIL",
    }


def evaluate_regression(
    *,
    invariants: list[str],
    baseline: dict[str, Any],
    current_metrics: dict[str, float],
    expectations: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    base_metrics = dict(baseline.get("metrics", {}))
    checks: list[dict[str, Any]] = []

    # INV-04: throughput must not drop below threshold
    base_rps = float(base_metrics.get("throughput_msg_per_sec", 0.0))
    curr_rps = float(current_metrics.get("throughput_msg_per_sec", 0.0))
    max_drop_pct = float(expectations.get("max_throughput_drop_pct", 10.0))
    min_rps = round(base_rps * (1.0 - max_drop_pct / 100.0), 4)
    inv04_ok = curr_rps >= min_rps
    throughput_check = {
        "metric": "throughput_msg_per_sec",
        "baseline": base_rps,
        "actual": curr_rps,
        "delta_abs": round(curr_rps - base_rps, 4),
        "delta_pct": _pct_delta(base_rps, curr_rps),
        "allowed_limit": min_rps,
        "status": "PASS" if inv04_ok else "FAIL",
    }
    checks.append(throughput_check)

    # INV-05: latency, CPU, RAM, and error rate must not regress
    inv05_checks = [
        _check_upper_bound(
            metric="e2e_latency_p50_ms",
            base=float(base_metrics.get("e2e_latency_p50_ms", 0.0)),
            curr=float(current_metrics.get("e2e_latency_p50_ms", 0.0)),
            max_pct=float(expectations.get("max_p50_increase_pct", 15.0)),
            max_abs=float(expectations.get("max_p50_increase_ms", 10.0)),
        ),
        _check_upper_bound(
            metric="e2e_latency_p95_ms",
            base=float(base_metrics.get("e2e_latency_p95_ms", 0.0)),
            curr=float(current_metrics.get("e2e_latency_p95_ms", 0.0)),
            max_pct=float(expectations.get("max_p95_increase_pct", 15.0)),
            max_abs=float(expectations.get("max_p95_increase_ms", 25.0)),
        ),
        _check_upper_bound(
            metric="e2e_latency_p99_ms",
            base=float(base_metrics.get("e2e_latency_p99_ms", 0.0)),
            curr=float(current_metrics.get("e2e_latency_p99_ms", 0.0)),
            max_pct=float(expectations.get("max_p99_increase_pct", 20.0)),
            max_abs=float(expectations.get("max_p99_increase_ms", 50.0)),
        ),
        _check_upper_bound(
            metric="cpu_p95_percent",
            base=float(base_metrics.get("cpu_p95_percent", 0.0)),
            curr=float(current_metrics.get("cpu_p95_percent", 0.0)),
            max_pct=float(expectations.get("max_cpu_increase_pct", 15.0)),
        ),
        _check_upper_bound(
            metric="memory_peak_mb",
            base=float(base_metrics.get("memory_peak_mb", 0.0)),
            curr=float(current_metrics.get("memory_peak_mb", 0.0)),
            max_pct=float(expectations.get("max_memory_increase_pct", 15.0)),
            max_abs=float(expectations.get("max_memory_increase_mb", 64.0)),
        ),
    ]
    max_err_pct = float(expectations.get("max_error_rate_pct", 0.1))
    actual_err_pct = float(current_metrics.get("error_rate_percent", 0.0))
    err_check = {
        "metric": "error_rate_percent",
        "baseline": float(base_metrics.get("error_rate_percent", 0.0)),
        "actual": actual_err_pct,
        "delta_abs": round(actual_err_pct - float(base_metrics.get("error_rate_percent", 0.0)), 4),
        "delta_pct": 0.0,
        "allowed_limit": max_err_pct,
        "status": "PASS" if actual_err_pct <= max_err_pct else "FAIL",
    }
    inv05_checks.append(err_check)
    checks.extend(inv05_checks)

    inv05_ok = all(c["status"] == "PASS" for c in inv05_checks)
    failed_inv05 = [c["metric"] for c in inv05_checks if c["status"] == "FAIL"]

    results: list[dict[str, Any]] = []
    for inv in invariants:
        if inv == "INV-04":
            results.append(
                {
                    "id": "INV-04",
                    "status": "PASS" if inv04_ok else "FAIL",
                    "expected": {"min_throughput_msg_per_sec": min_rps, "max_drop_pct": max_drop_pct},
                    "actual": {"throughput_msg_per_sec": curr_rps, "delta_pct": throughput_check["delta_pct"]},
                }
            )
        elif inv == "INV-05":
            results.append(
                {
                    "id": "INV-05",
                    "status": "PASS" if inv05_ok else "FAIL",
                    "expected": {"regressed_metrics": []},
                    "actual": {"regressed_metrics": failed_inv05},
                }
            )

    baseline_diff = {
        "baseline_git_sha": baseline.get("git_sha", "unknown"),
        "provisional": bool(baseline.get("provisional", False)),
        "checks": checks,
    }
    return results, baseline_diff
