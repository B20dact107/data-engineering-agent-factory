"""Unit and sabotage tests for Phase 3 performance metrics & regression gate."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

VERIFIER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = VERIFIER_DIR.parent
sys.path.insert(0, str(VERIFIER_DIR))

from engine.discovery import discover_scenarios  # noqa: E402
from engine.metrics import (  # noqa: E402
    compute_run_metrics,
    extract_worker_metrics,
    median_metrics,
    parse_cpu_percent,
    parse_memory_mb,
)
from engine.proof import write_proof_bundle  # noqa: E402
from engine.regression import evaluate_regression, load_baseline  # noqa: E402

SAMPLE_PROM = """
# HELP defactory_events_processed_total Events processed
# TYPE defactory_events_processed_total counter
defactory_events_processed_total{application="pipeline-worker"} 9500.0
defactory_events_duplicate_total{application="pipeline-worker"} 12.0
defactory_events_dlq_total{application="pipeline-worker"} 2.0
defactory_events_e2e_latency_seconds{application="pipeline-worker",quantile="0.5"} 0.022
defactory_events_e2e_latency_seconds{application="pipeline-worker",quantile="0.95"} 0.055
defactory_events_e2e_latency_seconds{application="pipeline-worker",quantile="0.99"} 0.098
jvm_gc_pause_seconds_max{application="pipeline-worker"} 0.031
jvm_memory_used_bytes{area="heap",id="G1 Eden Space"} 134217728
jvm_memory_used_bytes{area="heap",id="G1 Old Gen"} 268435456
"""

BASE_METRICS = {
    "throughput_msg_per_sec": 150.0,
    "e2e_latency_p50_ms": 25.0,
    "e2e_latency_p95_ms": 60.0,
    "e2e_latency_p99_ms": 110.0,
    "cpu_p95_percent": 65.0,
    "memory_peak_mb": 420.0,
    "gc_pause_max_ms": 35.0,
    "error_rate_percent": 0.0,
}


class PerfRegressionGateTest(unittest.TestCase):
    def test_parses_prometheus_metrics_and_docker_stats(self) -> None:
        m = extract_worker_metrics(SAMPLE_PROM)
        self.assertEqual(m["processed_total"], 9500.0)
        self.assertEqual(m["duplicate_total"], 12.0)
        self.assertEqual(m["dlq_total"], 2.0)
        self.assertEqual(m["e2e_latency_p50_ms"], 22.0)
        self.assertEqual(m["e2e_latency_p95_ms"], 55.0)
        self.assertEqual(m["e2e_latency_p99_ms"], 98.0)
        self.assertEqual(m["gc_pause_max_ms"], 31.0)
        self.assertEqual(m["jvm_memory_used_mb"], 384.0)
        self.assertEqual(parse_cpu_percent("48.75%"), 48.75)
        self.assertEqual(parse_memory_mb("412.5MiB / 768MiB"), 412.5)
        self.assertEqual(parse_memory_mb("0.5GiB / 1GiB"), 512.0)

    def test_computes_run_metrics_and_median(self) -> None:
        before = {"processed_total": 500.0, "dlq_total": 0.0}
        after = extract_worker_metrics(SAMPLE_PROM)
        run = compute_run_metrics(
            before=before,
            after=after,
            duration_seconds=60.0,
            cpu_samples=[40.0, 50.0, 62.0, 70.0],
            memory_samples_mb=[380.0, 410.0, 405.0],
        )
        self.assertEqual(run["throughput_msg_per_sec"], 150.0)
        self.assertEqual(run["memory_peak_mb"], 410.0)
        self.assertEqual(run["cpu_p95_percent"], 70.0)
        self.assertGreater(run["error_rate_percent"], 0.0)

        med = median_metrics(
            [
                {"throughput_msg_per_sec": 140.0, "cpu_p95_percent": 60.0},
                {"throughput_msg_per_sec": 150.0, "cpu_p95_percent": 90.0},
                {"throughput_msg_per_sec": 155.0, "cpu_p95_percent": 62.0},
            ]
        )
        self.assertEqual(med["throughput_msg_per_sec"], 150.0)
        self.assertEqual(med["cpu_p95_percent"], 62.0)

    def test_clean_metrics_pass_inv04_and_inv05(self) -> None:
        baseline = load_baseline(REPO_ROOT / "baselines" / "S04-load-baseline-regression.json")
        current = dict(BASE_METRICS)
        current["throughput_msg_per_sec"] = 148.0  # -1.3% (within -10%)
        current["e2e_latency_p95_ms"] = 66.0  # +10% (within +15% / +25ms)
        results, diff = evaluate_regression(
            invariants=["INV-04", "INV-05"],
            baseline=baseline,
            current_metrics=current,
            expectations={},
        )
        self.assertTrue(all(r["status"] == "PASS" for r in results), results)
        self.assertTrue(all(c["status"] == "PASS" for c in diff["checks"]))

    def test_sabotage_batch_size_1_triggers_inv04_throughput_fail(self) -> None:
        """Sabotage A: simulate setting consumer batch size = 1 (throughput drops 25%)."""
        baseline = {"git_sha": "base123", "metrics": BASE_METRICS}
        slow = dict(BASE_METRICS)
        slow["throughput_msg_per_sec"] = 112.5  # -25% drop
        results, _diff = evaluate_regression(
            invariants=["INV-04", "INV-05"],
            baseline=baseline,
            current_metrics=slow,
            expectations={"max_throughput_drop_pct": 10.0},
        )
        by_id = {r["id"]: r for r in results}
        self.assertEqual(by_id["INV-04"]["status"], "FAIL")
        self.assertEqual(by_id["INV-04"]["actual"]["delta_pct"], -25.0)
        self.assertEqual(by_id["INV-05"]["status"], "PASS")

    def test_sabotage_n_plus_1_and_leak_triggers_inv05_fail(self) -> None:
        """Sabotage B & C: simulate N+1 query latency spike, CPU spin, RAM leak, and errors."""
        baseline = {"git_sha": "base123", "metrics": BASE_METRICS}
        degraded = dict(BASE_METRICS)
        degraded["e2e_latency_p95_ms"] = 140.0
        degraded["e2e_latency_p99_ms"] = 240.0
        degraded["cpu_p95_percent"] = 92.0
        degraded["memory_peak_mb"] = 610.0
        degraded["error_rate_percent"] = 0.5
        results, diff = evaluate_regression(
            invariants=["INV-04", "INV-05"],
            baseline=baseline,
            current_metrics=degraded,
            expectations={},
        )
        by_id = {r["id"]: r for r in results}
        self.assertEqual(by_id["INV-04"]["status"], "PASS")
        self.assertEqual(by_id["INV-05"]["status"], "FAIL")
        regressed = set(by_id["INV-05"]["actual"]["regressed_metrics"])
        self.assertEqual(
            regressed,
            {
                "e2e_latency_p95_ms",
                "e2e_latency_p99_ms",
                "cpu_p95_percent",
                "memory_peak_mb",
                "error_rate_percent",
            },
        )
        self.assertEqual(len(diff["checks"]), 7)

    def test_s04_scenario_and_proof_bundle_baseline_diff(self) -> None:
        specs = {s.id: s for s in discover_scenarios(REPO_ROOT / "scenarios")}
        self.assertIn("S04-load-baseline-regression", specs)
        baseline = {"git_sha": "base123", "metrics": BASE_METRICS}
        results, diff = evaluate_regression(
            invariants=["INV-04", "INV-05"],
            baseline=baseline,
            current_metrics=BASE_METRICS,
            expectations=specs["S04-load-baseline-regression"].expectations,
        )
        with tempfile.TemporaryDirectory() as tmp:
            report_path = write_proof_bundle(
                artifacts_root=Path(tmp),
                run_id="20261231-s04-test",
                git_sha="head456",
                scenario_id="S04-load-baseline-regression",
                profile="core",
                duration_seconds=75.0,
                invariant_results=results,
                metrics=BASE_METRICS,
                baseline_diff=diff,
            )
            self.assertTrue((report_path.parent / "metrics.json").exists())
            summary = (report_path.parent / "summary.md").read_text(encoding="utf-8")
            self.assertIn("## Baseline Diff", summary)
            self.assertIn("throughput_msg_per_sec", summary)
            parsed = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
