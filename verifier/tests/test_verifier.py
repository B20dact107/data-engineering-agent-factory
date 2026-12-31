"""Unit and sabotage/mutation tests for the Automated Verification Engine."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

VERIFIER_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = VERIFIER_DIR.parent
sys.path.insert(0, str(VERIFIER_DIR))

from engine.adapters import build_toxic_payload  # noqa: E402
from engine.discovery import discover_scenarios  # noqa: E402
from engine.evaluator import ActualSnapshot, evaluate_invariants  # noqa: E402
from engine.proof import write_proof_bundle  # noqa: E402
from engine.workload import generate_workload  # noqa: E402


def _clean_snapshot_from_gt(gt: dict) -> ActualSnapshot:
    valid_ids = set(gt["valid_event_ids"])
    poison_ids = set(gt["poison_event_ids"])
    buckets = copy.deepcopy(gt["merchant_hour_buckets"])
    return ActualSnapshot(
        pg_event_ids=set(valid_ids),
        pg_total_rows=len(valid_ids),
        pg_buckets=buckets,
        dlq_keys_or_ids=set(poison_ids),
        ch_distinct_event_ids=set(valid_ids),
        ch_total_rows_final=len(valid_ids),
        ch_buckets=copy.deepcopy(buckets),
        recovery_seconds=8.5,
        bootstrap_seconds=34.2,
        all_services_healthy=True,
    )


class VerifierEngineTest(unittest.TestCase):
    def test_discovers_all_phase2_scenarios(self) -> None:
        specs = discover_scenarios(REPO_ROOT / "scenarios")
        ids = [s.id for s in specs]
        self.assertEqual(
            ids,
            [
                "S00-env-bootstrap",
                "S01-worker-crash-mid-batch",
                "S02-kafka-redelivery-rebalance",
                "S03-db-timeout-retry-storm",
                "S04-load-baseline-regression",
                "S05-elasticsearch-replay-consistency",
                "S06-qdrant-upsert-idempotency",
            ],
        )

    def test_seeded_workload_is_deterministic(self) -> None:
        a = generate_workload(seed=42, valid_events=100, duplicate_ratio=0.1, poison_events=6)
        b = generate_workload(seed=42, valid_events=100, duplicate_ratio=0.1, poison_events=6)
        self.assertEqual(a.messages, b.messages)
        self.assertEqual(a.ground_truth, b.ground_truth)
        self.assertEqual(a.ground_truth["valid_event_count"], 100)
        self.assertEqual(a.ground_truth["duplicate_injected_count"], 10)
        self.assertEqual(a.ground_truth["poison_event_count"], 6)
        self.assertEqual(len(a.messages), 116)

    def test_clean_snapshot_passes_all_invariants(self) -> None:
        bundle = generate_workload(seed=101, valid_events=50, duplicate_ratio=0.1, poison_events=4)
        snap = _clean_snapshot_from_gt(bundle.ground_truth)
        results = evaluate_invariants(
            invariants=["INV-01", "INV-02", "INV-03", "INV-06"],
            ground_truth=bundle.ground_truth,
            snapshot=snap,
            expectations={"max_recovery_seconds": 30, "max_bootstrap_seconds": 90},
        )
        self.assertTrue(all(r["status"] == "PASS" for r in results), results)

    def test_sabotage_commit_before_pg_write_fails_inv01(self) -> None:
        """Mutation 1: simulate committing Kafka offset before PG write (dropped events)."""
        bundle = generate_workload(seed=202, valid_events=40, poison_events=4)
        gt = bundle.ground_truth
        dropped_id = gt["valid_event_ids"][0]
        snap = _clean_snapshot_from_gt(gt)
        mutated = ActualSnapshot(
            pg_event_ids=snap.pg_event_ids - {dropped_id},
            pg_total_rows=snap.pg_total_rows - 1,
            pg_buckets=snap.pg_buckets,
            dlq_keys_or_ids=snap.dlq_keys_or_ids,
            ch_distinct_event_ids=snap.ch_distinct_event_ids,
            ch_total_rows_final=snap.ch_total_rows_final,
            ch_buckets=snap.ch_buckets,
            recovery_seconds=5.0,
        )
        results = evaluate_invariants(
            invariants=["INV-01"],
            ground_truth=gt,
            snapshot=mutated,
            expectations={"max_recovery_seconds": 30},
        )
        self.assertEqual(results[0]["status"], "FAIL")
        self.assertEqual(results[0]["actual"]["missing_valid"], 1)

    def test_sabotage_missing_dedup_fails_inv02_and_inv03(self) -> None:
        """Mutation 2: simulate removing ON CONFLICT DO NOTHING (duplicates + inflated stats)."""
        bundle = generate_workload(seed=303, valid_events=40, duplicate_ratio=0.1, only_purchase=True)
        gt = bundle.ground_truth
        snap = _clean_snapshot_from_gt(gt)
        first_bucket_key = next(iter(snap.pg_buckets.keys()))
        inflated_buckets = copy.deepcopy(snap.pg_buckets)
        inflated_buckets[first_bucket_key]["event_count"] += 1
        inflated_buckets[first_bucket_key]["total_amount_minor"] += 10000

        mutated = ActualSnapshot(
            pg_event_ids=snap.pg_event_ids,
            pg_total_rows=snap.pg_total_rows + 1,  # duplicate row
            pg_buckets=inflated_buckets,
            dlq_keys_or_ids=snap.dlq_keys_or_ids,
            ch_distinct_event_ids=snap.ch_distinct_event_ids,
            ch_total_rows_final=snap.ch_total_rows_final + 1,
            ch_buckets=snap.ch_buckets,
        )
        results = evaluate_invariants(
            invariants=["INV-02", "INV-03"],
            ground_truth=gt,
            snapshot=mutated,
            expectations={},
        )
        by_id = {r["id"]: r for r in results}
        self.assertEqual(by_id["INV-02"]["status"], "FAIL")
        self.assertEqual(by_id["INV-02"]["actual"]["pg_duplicates"], 1)
        self.assertEqual(by_id["INV-02"]["actual"]["ch_duplicates"], 1)
        self.assertEqual(by_id["INV-03"]["status"], "FAIL")
        self.assertEqual(by_id["INV-03"]["actual"]["pg_mismatched_buckets"], 1)

    def test_proof_bundle_writer_outputs_valid_report_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report_path = write_proof_bundle(
                artifacts_root=Path(tmp),
                run_id="20261226-test-abc1234",
                git_sha="abc1234",
                scenario_id="S01-worker-crash-mid-batch",
                profile="core",
                duration_seconds=12.34,
                invariant_results=[{"id": "INV-01", "status": "PASS", "expected": {}, "actual": {}}],
                metrics={"recovery_seconds": 6.1},
                ground_truth={"valid_event_count": 10},
                logs={"pipeline-worker": "sample log"},
            )
            data = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "PASS")
            self.assertTrue((report_path.parent / "summary.md").exists())
            self.assertTrue((report_path.parent / "ground_truth.json").exists())
            self.assertTrue((report_path.parent / "logs" / "pipeline-worker.log").exists())

    def test_toxiproxy_payload_builder(self) -> None:
        p = build_toxic_payload(
            name="S03-postgres",
            toxic_type="latency",
            attributes={"latency": 800, "jitter": 200},
        )
        self.assertEqual(p["name"], "S03-postgres")
        self.assertEqual(p["type"], "latency")
        self.assertEqual(p["attributes"]["latency"], 800)


if __name__ == "__main__":
    unittest.main()
