---
name: verify
description: Execute the Automated Verification Engine, interpret report.json/summary.md/metrics.json/logs, and enforce the proof-first loop without relaxing thresholds.
---

# Verification Skill (Proof-First Loop)

## When to use
- Before declaring any task touching `services/`, `infra/`, `contracts/`, `scenarios/`, or `verifier/` complete.
- When diagnosing a failing invariant (`INV-01`..`INV-08`) or performance regression.

## Checklist
1. **Select scenarios matching your diff:**
   - `infra/docker-compose.yml` or healthchecks -> `S00-env-bootstrap`
   - Consumer, ack, crash recovery, DLQ -> `S01-worker-crash-mid-batch`
   - Dedup, offset reset, rebalance -> `S02-kafka-redelivery-rebalance`
   - Retry, SQL aggregates, ClickHouse outbox -> `S03-db-timeout-retry-storm`
   - Batch size, SQL plans, JVM/resource tuning -> `S04-load-baseline-regression`
   - Elasticsearch projector -> `S05-elasticsearch-replay-consistency`
   - Qdrant vector projector -> `S06-qdrant-upsert-idempotency`
2. **Run offline fast gates first:**
   - `python scripts/validate_contracts.py`
   - `python scripts/validate_skills.py`
   - `python -m unittest discover -s verifier/tests -v`
   - `mvn -f services/pipeline-worker/pom.xml -B test`
3. **Inspect proof bundles when a scenario fails:**
   - Read `artifacts/<run-id>/<scenario-id>/report.json` and `summary.md`.
   - Read `logs/<service>.log` referenced in `evidence_paths`.
   - Identify the root cause, fix the code, and re-run until `status == "PASS"`.
4. **Never tamper with gates:** Do **not** edit thresholds in `scenarios/` or run `defactory baseline update` to silence a real regression without explicit engineering approval.
5. **Attach evidence:** Report exact `run_id`, scenario status, key metrics, and whether any test was skipped (e.g., if Docker daemon was offline).

## Required Verification
- `python verifier/defactory.py list`
- `python verifier/defactory.py verify --scenario <matching-id|all>`
