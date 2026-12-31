---
name: sql
description: Design and review PostgreSQL transactional migrations and ClickHouse OLAP schemas, idempotent writes, dedup keys, and query performance.
---

# SQL & Storage Skill (PostgreSQL & ClickHouse)

## When to use
- Adding or altering Flyway migrations (`db/migration/V__*.sql`) or ClickHouse DDL (`infra/clickhouse/migrations/`).
- Writing aggregation, upsert, outbox polling, or replay queries.
- Investigating slow queries, lock contention, or stats drift.

## Checklist
1. **Never edit committed migrations:** Always add a new numbered migration (`V2__...sql`, `002_...sql`).
2. **Idempotency at the ledger:** Use `INSERT INTO processed_events ... ON CONFLICT (event_id) DO NOTHING` and update `merchant_stats` / `outbox_events` strictly inside the same transaction only when `inserted == 1`.
3. **Exact money math:** Store currency amounts as integer minor units (`BIGINT` / `Int64`), never floating point.
4. **Safe ClickHouse semantics:** Define explicit `ReplacingMergeTree` sorting keys matching the dedup key (`event_id`), and account for eventual merge (`FINAL` only for bounded verification/views, avoid unindexed full scans on hot paths).
5. **Outbox concurrency:** Use `FOR UPDATE SKIP LOCKED` with partial index `WHERE status = 'PENDING'` and keep HTTP/network writes outside PostgreSQL transactions.
6. **Check query plans:** For performance-sensitive SQL changes, validate with `EXPLAIN (ANALYZE, BUFFERS)` before claiming improvements.

## Required Verification
- `python verifier/defactory.py verify --scenario S03-db-timeout-retry-storm` (validates exact `INV-03` bucket totals)
- `python verifier/defactory.py verify --scenario S04-load-baseline-regression` (when query changes affect throughput/latency)
