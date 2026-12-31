---
name: reliability
description: Design and review retries with exponential backoff and jitter, timeouts, resource limits, graceful shutdown, and failure-mode observability.
---

# Reliability Engineering Skill

## When to use
- Adding or tuning retry policies, timeouts, connection pools, outbox schedulers, or container resource limits.
- Investigating cascading failures, retry storms, OOM kills, or slow recovery times.

## Checklist
1. **Bounded retries with backoff + jitter:** Never retry infinitely in a tight loop. Use exponential backoff with jitter and route exhausted messages to `events.dlq`.
2. **Explicit timeouts everywhere:** Configure HikariCP `connection-timeout`, HTTP client `connectTimeout`/`timeout`, and Kafka send timeouts so hung dependencies cannot exhaust threads.
3. **No DB locks across network calls:** Do not hold PostgreSQL transactions open while calling ClickHouse, Elasticsearch, or Qdrant.
4. **At-least-once relay safety:** Mark `outbox_events` as `SENT` strictly after the downstream sink confirms HTTP 2xx.
5. **Deterministic fault isolation:** Verify behavior under both hard crashes (`SIGKILL`) and network degradation (Toxiproxy latency / TCP `reset_peer`).
6. **Metrics & actionable logs:** Expose `/actuator/health` and `/actuator/prometheus` with clear error counters and avoid logging raw secrets/PII.

## Required Verification
- `python verifier/defactory.py verify --scenario S01-worker-crash-mid-batch`
- `python verifier/defactory.py verify --scenario S03-db-timeout-retry-storm`
- `python verifier/defactory.py verify --scenario S04-load-baseline-regression`
