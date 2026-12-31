---
name: de-factory-mode
description: Central orchestrator for Backend and Data Engineering tasks (inspired by pstack poteto-mode). Classifies work, selects specialized skills, enforces Dune-for-Data boundaries, and requires Automated Verification Engine proof before declaring completion.
---

# de-factory-mode (Central Orchestrator)

## When to use
- Starting any non-trivial task affecting pipelines, Kafka consumers/producers, PostgreSQL/ClickHouse schemas, retry/DLQ logic, performance, or CDP projectors.
- When you need a disciplined plan -> implement -> mechanically verify -> report proof loop.

## Checklist
1. **Classify the task & route to skills:**
   - Package boundaries, new module/service, single-writer ownership -> `skills/architecture/SKILL.md`
   - PostgreSQL/ClickHouse schema, migration, query plan, dedup key -> `skills/sql/SKILL.md`
   - Kafka topics, partition key, manual ack, rebalance, DLQ, outbox -> `skills/kafka/SKILL.md`
   - Retry, backoff, jitter, timeout, circuit breaker, observability -> `skills/reliability/SKILL.md`
   - Executing scenarios, reading `report.json`, baseline comparison -> `skills/verify/SKILL.md`
2. **Read before editing:** Read `AGENTS.md`, `docs/02-architecture.md`, and `docs/03-invariants-and-verification-spec.md`.
3. **Write an explicit plan & done check** before modifying code (name exact invariant IDs `INV-01`..`INV-08` that prove the change).
4. **Enforce Dune-for-Data rules:**
   - Single writer per durable store (`ownership.yaml`).
   - Add new skills in `skills/<name>/SKILL.md` and new scenarios in `scenarios/<id>/scenario.yaml`.
   - Do not add speculative wrappers or abstractions (`subtract before you add`).
   - Never loosen thresholds in `scenarios/` or modify `baselines/` just to make CI green.
5. **Run mechanical gates & verification** and cite concrete output/artifact paths in your final response or PR description.

## Required Verification
- Always run: `python scripts/validate_contracts.py` and `python scripts/validate_skills.py`.
- For Java worker changes: `mvn -f services/pipeline-worker/pom.xml -B test` (includes ArchUnit).
- For verifier/scenario changes: `python -m unittest discover -s verifier/tests -v`.
- Follow `skills/verify/SKILL.md` to run the relevant distributed scenarios (`S00`–`S06`).
