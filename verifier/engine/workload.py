"""Deterministic seeded workload and ground-truth manifest generator."""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

EVENT_TYPES = ("view", "click", "purchase")
CURRENCIES = ("VND",)
BASE_TIME = datetime(2026, 12, 26, 4, 0, 0, tzinfo=timezone.utc)


@dataclass(frozen=True)
class WorkloadBundle:
    messages: list[tuple[str, str]]  # (kafka_key, raw_json_payload)
    ground_truth: dict[str, Any]


def hour_bucket_key(iso_ts: str) -> str:
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).astimezone(timezone.utc)
    truncated = dt.replace(minute=0, second=0, microsecond=0)
    return truncated.strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_workload(
    *,
    seed: int,
    valid_events: int,
    duplicate_ratio: float = 0.0,
    poison_events: int = 0,
    merchant_count: int = 5,
    user_count: int = 50,
    only_purchase: bool = False,
) -> WorkloadBundle:
    if valid_events < 0 or poison_events < 0:
        raise ValueError("event counts must be >= 0")
    if not (0.0 <= duplicate_ratio <= 1.0):
        raise ValueError("duplicate_ratio must be in [0.0, 1.0]")

    rng = random.Random(seed)
    unique_valid: list[dict[str, Any]] = []
    buckets: dict[str, dict[str, int]] = {}
    valid_ids: list[str] = []

    for i in range(valid_events):
        event_id = f"evt-{seed}-{i:06d}"
        user_id = f"usr-{rng.randint(1, user_count):04d}"
        merchant_id = f"mrc-{rng.randint(1, merchant_count):03d}"
        ev_type = "purchase" if only_purchase else rng.choice(EVENT_TYPES)
        amount_minor = rng.randint(10_000, 500_000) if ev_type == "purchase" else 0
        occurred_dt = BASE_TIME + timedelta(seconds=rng.randint(0, 7199))
        occurred_at = occurred_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        payload = {
            "event_id": event_id,
            "user_id": user_id,
            "merchant_id": merchant_id,
            "type": ev_type,
            "amount_minor": amount_minor,
            "currency": rng.choice(CURRENCIES),
            "occurred_at": occurred_at,
        }
        unique_valid.append(payload)
        valid_ids.append(event_id)

        bkey = f"{merchant_id}|{hour_bucket_key(occurred_at)}"
        agg = buckets.setdefault(bkey, {"event_count": 0, "total_amount_minor": 0})
        agg["event_count"] += 1
        agg["total_amount_minor"] += amount_minor

    messages: list[tuple[str, str]] = [
        (ev["merchant_id"], json.dumps(ev, separators=(",", ":"), sort_keys=True))
        for ev in unique_valid
    ]

    dup_count = int(valid_events * duplicate_ratio)
    if dup_count > 0 and unique_valid:
        for _ in range(dup_count):
            ev = rng.choice(unique_valid)
            messages.append((ev["merchant_id"], json.dumps(ev, separators=(",", ":"), sort_keys=True)))

    poison_ids: list[str] = []
    for p in range(poison_events):
        pid = f"poison-{seed}-{p:04d}"
        poison_ids.append(pid)
        if p % 2 == 0:
            bad = {
                "event_id": pid,
                "user_id": "usr-0001",
                "merchant_id": "mrc-001",
                "type": "purchase",
                "amount_minor": -100,
                "currency": "VND",
                "occurred_at": BASE_TIME.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            messages.append((pid, json.dumps(bad, separators=(",", ":"), sort_keys=True)))
        else:
            messages.append((pid, f"{{malformed-json-{pid}"))

    rng.shuffle(messages)

    ground_truth = {
        "seed": seed,
        "valid_event_count": len(valid_ids),
        "duplicate_injected_count": dup_count,
        "poison_event_count": len(poison_ids),
        "valid_event_ids": sorted(valid_ids),
        "poison_event_ids": sorted(poison_ids),
        "merchant_hour_buckets": dict(sorted(buckets.items())),
    }
    return WorkloadBundle(messages=messages, ground_truth=ground_truth)
