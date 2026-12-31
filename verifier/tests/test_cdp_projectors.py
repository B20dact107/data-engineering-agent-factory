"""Unit tests for Phase 4 CDP projectors (Elasticsearch & Qdrant)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
PROJECTORS_DIR = REPO_ROOT / "services" / "cdp-projectors"
VERIFIER_DIR = REPO_ROOT / "verifier"
sys.path.insert(0, str(PROJECTORS_DIR))
sys.path.insert(0, str(VERIFIER_DIR))

from engine.discovery import discover_scenarios  # noqa: E402
from search_projector import (  # noqa: E402
    build_alias_swap_payload,
    build_bulk_ndjson,
    verify_replay_consistency,
)
from vector_projector import (  # noqa: E402
    build_upsert_payload,
    compute_stale_point_ids,
    deterministic_point_id,
    verify_vector_idempotency,
)


class CdpProjectorsTest(unittest.TestCase):
    def test_elasticsearch_bulk_ndjson_uses_deterministic_event_id(self) -> None:
        ndjson = build_bulk_ndjson(
            "cdp_profiles_v2",
            [{"event_id": "evt-1", "user_id": "u1"}, {"event_id": "evt-2", "user_id": "u2"}],
        )
        lines = [json.loads(ln) for ln in ndjson.strip().splitlines()]
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[0], {"index": {"_index": "cdp_profiles_v2", "_id": "evt-1"}})
        self.assertEqual(lines[2], {"index": {"_index": "cdp_profiles_v2", "_id": "evt-2"}})

    def test_elasticsearch_alias_swap_is_atomic(self) -> None:
        payload = build_alias_swap_payload(
            alias="cdp_profiles",
            old_index="cdp_profiles_v1",
            new_index="cdp_profiles_v2",
        )
        self.assertEqual(
            payload["actions"],
            [
                {"remove": {"index": "cdp_profiles_v1", "alias": "cdp_profiles"}},
                {"add": {"index": "cdp_profiles_v2", "alias": "cdp_profiles"}},
            ],
        )

    def test_elasticsearch_replay_consistency_catches_duplicates_and_missing(self) -> None:
        ok = verify_replay_consistency({"e1", "e2"}, ["e1", "e2"])
        self.assertEqual(ok["status"], "PASS")

        bad = verify_replay_consistency({"e1", "e2", "e3"}, ["e1", "e1", "e4"])
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual(bad["duplicates"], 1)
        self.assertEqual(bad["missing_count"], 2)
        self.assertEqual(bad["extra_count"], 1)

    def test_qdrant_point_id_is_deterministic_and_idempotent(self) -> None:
        p1 = deterministic_point_id("evt-99")
        p2 = deterministic_point_id("evt-99")
        p3 = deterministic_point_id("evt-100")
        self.assertEqual(p1, p2)
        self.assertNotEqual(p1, p3)

        body = build_upsert_payload([{"event_id": "evt-99", "user_id": "u9", "vector": [0.1, 0.2], "version": 2}])
        self.assertEqual(body["points"][0]["id"], p1)
        self.assertEqual(body["points"][0]["payload"]["version"], 2)

    def test_qdrant_stale_vector_cleanup_and_verification(self) -> None:
        keep_id = deterministic_point_id("evt-1")
        stale_id = deterministic_point_id("evt-old")
        self.assertEqual(compute_stale_point_ids({"evt-1"}, {keep_id, stale_id}), [stale_id])

        ok = verify_vector_idempotency(source_event_ids={"evt-1"}, actual_point_ids=[keep_id])
        self.assertEqual(ok["status"], "PASS")

        bad = verify_vector_idempotency(source_event_ids={"evt-1"}, actual_point_ids=[keep_id, keep_id, stale_id])
        self.assertEqual(bad["status"], "FAIL")
        self.assertEqual(bad["duplicates"], 1)
        self.assertEqual(bad["stale_count"], 1)

    def test_discovers_cdp_full_scenarios(self) -> None:
        ids = {s.id for s in discover_scenarios(REPO_ROOT / "scenarios")}
        self.assertIn("S05-elasticsearch-replay-consistency", ids)
        self.assertIn("S06-qdrant-upsert-idempotency", ids)


if __name__ == "__main__":
    unittest.main()
