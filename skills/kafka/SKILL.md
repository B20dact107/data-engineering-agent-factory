---
name: kafka
description: Design and review Kafka producers and consumers for at-least-once safety, manual offset commit, idempotency, rebalance handling, and DLQ routing.
---

# Kafka Engineering Skill

## When to use
- Modifying Kafka consumer/producer config, listener logic, ack mode, serialization, partition keys, or DLQ routing.
- Investigating duplicate processing, message loss after crash, or consumer lag spikes.

## Checklist
1. **Commit offset AFTER durable write:** Keep `enable-auto-commit: false` and `ack-mode: manual_immediate`. Call `acknowledge()` strictly after PostgreSQL transaction commits.
2. **Idempotent producer:** Keep `acks: all` and `enable.idempotence: true` for DLQ and outbound publishing.
3. **Poison pill isolation:** Non-retryable payload/schema errors (`EventValidationException`) must route immediately to `events.dlq` with headers (`x-error-reason`, `x-retry-attempts`, `x-failed-at`) and acknowledge so they never stall a partition.
4. **Redelivery & rebalance safety:** Assume every message can be delivered 2+ times after crashes, timeouts, or rebalances; downstream writes must be keyed by `event_id`.
5. **Contract discipline:** Keep event fields aligned with `contracts/event.schema.json`; reject unexpected/missing required fields explicitly.
6. **Observability:** Emit counters for processed, duplicate, DLQ, and e2e latency percentiles.

## Required Verification
- `python verifier/defactory.py verify --scenario S01-worker-crash-mid-batch` (`INV-01`: zero data loss on `SIGKILL`)
- `python verifier/defactory.py verify --scenario S02-kafka-redelivery-rebalance` (`INV-02`: zero duplicates on offset reset)
