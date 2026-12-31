---
name: architecture
description: Design and review Backend/Data module boundaries, single-writer ownership, outbox patterns, and mechanical enforcement (ArchUnit) under Dune-for-Data rules.
---

# Architecture Skill (Dune-for-Data)

## When to use
- Creating a new package, service, projector, topic, table, index, or collection.
- Reviewing cross-module imports or shared-store write paths.
- Recording a significant technical trade-off in `docs/adr/`.

## Checklist
1. **Single Writer:** Confirm every durable resource has exactly one `owner` and one `writer_module` in `ownership.yaml`. Reject parallel writers to the same table/topic/index.
2. **Isolated Boundaries:**
   - `domain` must not import frameworks, Kafka, JDBC, HTTP, or adapters.
   - `application` must not depend on `consumer`, `ledger`, or `analytics`.
   - `consumer` calls `application` use cases only (never touches repositories or ClickHouse directly).
   - `analytics` never writes back to PostgreSQL transactional tables.
3. **Mechanical Enforcement:** Encode every new boundary rule in `ArchitectureTest.java` (ArchUnit) or a validator script instead of prose-only comments.
4. **Isolated Extension:** New skills go in `skills/<name>/SKILL.md`, new scenarios in `scenarios/<id>/scenario.yaml`, and new major decisions in `docs/adr/XXXX-title.md`.
5. **Subtract before you add:** Do not introduce wrappers, base classes, or indirection when a plain record/port/interface suffices.

## Required Verification
- `python scripts/validate_contracts.py`
- `mvn -f services/pipeline-worker/pom.xml -B test` (ArchUnit rules must pass with 0 violations)
