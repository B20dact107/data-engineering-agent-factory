"""Idempotent Qdrant vector projector (Single Writer for collection: user_embeddings)."""
from __future__ import annotations

import json
import urllib.request
import uuid
from typing import Any

# Fixed namespace guarantees identical event_id always maps to identical Qdrant point ID
EVENT_NAMESPACE = uuid.UUID("7f3f9a10-2e1c-4d5a-9b81-202612310001")


def deterministic_point_id(event_id: str) -> str:
    return str(uuid.uuid5(EVENT_NAMESPACE, event_id))


def build_upsert_payload(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build deterministic Qdrant /points upsert request preventing retry duplicates."""
    points: list[dict[str, Any]] = []
    for rec in records:
        event_id = str(rec["event_id"])
        points.append(
            {
                "id": deterministic_point_id(event_id),
                "vector": list(rec["vector"]),
                "payload": {
                    "event_id": event_id,
                    "user_id": str(rec["user_id"]),
                    "version": int(rec.get("version", 1)),
                },
            }
        )
    return {"points": points}


def compute_stale_point_ids(source_event_ids: set[str], existing_point_ids: set[str]) -> list[str]:
    """Identify stale Qdrant points whose source event no longer exists."""
    expected_point_ids = {deterministic_point_id(eid) for eid in source_event_ids}
    return sorted(existing_point_ids - expected_point_ids)


def verify_vector_idempotency(
    *,
    source_event_ids: set[str],
    actual_point_ids: list[str],
) -> dict[str, Any]:
    expected_ids = {deterministic_point_id(eid) for eid in source_event_ids}
    actual_set = set(actual_point_ids)
    duplicates = len(actual_point_ids) - len(actual_set)
    missing = sorted(expected_ids - actual_set)
    stale = sorted(actual_set - expected_ids)
    passed = duplicates == 0 and not missing and not stale
    return {
        "invariant": "INV-08",
        "status": "PASS" if passed else "FAIL",
        "expected_points": len(expected_ids),
        "actual_distinct_points": len(actual_set),
        "duplicates": duplicates,
        "missing_count": len(missing),
        "stale_count": len(stale),
    }


class QdrantProjectorClient:
    def __init__(self, base_url: str = "http://localhost:16333", collection: str = "user_embeddings") -> None:
        self.base_url = base_url.rstrip("/")
        self.collection = collection

    def upsert_points(self, records: list[dict[str, Any]]) -> dict[str, Any]:
        body = json.dumps(build_upsert_payload(records)).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/collections/{self.collection}/points?wait=true",
            data=body,
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def delete_points(self, point_ids: list[str]) -> dict[str, Any]:
        body = json.dumps({"points": point_ids}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/collections/{self.collection}/points/delete?wait=true",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
