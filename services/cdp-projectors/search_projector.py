"""Idempotent Elasticsearch projector (Single Writer for index/alias: cdp_profiles)."""
from __future__ import annotations

import json
import urllib.request
from typing import Any


def build_bulk_ndjson(index_name: str, events: list[dict[str, Any]]) -> str:
    """Build deterministic Elasticsearch _bulk NDJSON payload keyed by event_id."""
    lines: list[str] = []
    for ev in events:
        doc_id = str(ev["event_id"])
        meta = {"index": {"_index": index_name, "_id": doc_id}}
        lines.append(json.dumps(meta, separators=(",", ":")))
        lines.append(json.dumps(ev, separators=(",", ":"), sort_keys=True))
    return ("\n".join(lines) + "\n") if lines else ""


def build_alias_swap_payload(*, alias: str, new_index: str, old_index: str | None = None) -> dict[str, Any]:
    """Build atomic _aliases swap request so replay cutover causes zero downtime or duplicates."""
    actions: list[dict[str, Any]] = []
    if old_index:
        actions.append({"remove": {"index": old_index, "alias": alias}})
    actions.append({"add": {"index": new_index, "alias": alias}})
    return {"actions": actions}


def verify_replay_consistency(expected_event_ids: set[str], indexed_event_ids: list[str]) -> dict[str, Any]:
    """Verify zero missing docs and zero duplicate doc IDs after replay."""
    indexed_set = set(indexed_event_ids)
    missing = sorted(expected_event_ids - indexed_set)
    extra = sorted(indexed_set - expected_event_ids)
    duplicates = len(indexed_event_ids) - len(indexed_set)
    passed = not missing and not extra and duplicates == 0
    return {
        "invariant": "INV-07",
        "status": "PASS" if passed else "FAIL",
        "expected_count": len(expected_event_ids),
        "actual_distinct_count": len(indexed_set),
        "duplicates": duplicates,
        "missing_count": len(missing),
        "extra_count": len(extra),
    }


class ElasticsearchProjectorClient:
    def __init__(self, base_url: str = "http://localhost:19200") -> None:
        self.base_url = base_url.rstrip("/")

    def bulk_index(self, index_name: str, events: list[dict[str, Any]]) -> dict[str, Any]:
        payload = build_bulk_ndjson(index_name, events).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/_bulk?refresh=wait_for",
            data=payload,
            headers={"Content-Type": "application/x-ndjson"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def swap_alias(self, *, alias: str, new_index: str, old_index: str | None = None) -> dict[str, Any]:
        body = json.dumps(build_alias_swap_payload(alias=alias, new_index=new_index, old_index=old_index)).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/_aliases",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
