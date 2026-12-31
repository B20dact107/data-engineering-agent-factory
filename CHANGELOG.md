# Changelog

All notable changes to **Data Engineering Agent Factory** are documented in this file.

## [0.1.0] - 2026-12-31

### Added
- **Phase 0 — Architecture & Specs:** Research on `pstack` & `Dune`, 4-layer architecture, 6 core invariants specification, roadmap, conventions, and `ADR-0001`.
- **Phase 1 — Ephemeral Infra & Reference Pipeline:**
  - `infra/docker-compose.yml` (Kafka KRaft `3.9.0`, PostgreSQL `16.6`, ClickHouse `24.8`, Toxiproxy `2.11.0`, Prometheus `v2.55.1`, cAdvisor `v0.51.0`, `pipeline-worker`).
  - `contracts/event.schema.json`, `ownership.yaml`, and `scripts/validate_contracts.py`.
  - `services/pipeline-worker` (Java 21, Spring Boot 3.4.1, Maven, Flyway, idempotent consumer, manual ack, DLQ, ClickHouse HTTP outbox relay, ArchUnit boundary enforcement).
- **Phase 2 — Automated Verification Engine:**
  - `verifier/defactory.py` CLI (`list`, `env up/down`, `verify --scenario <id|all>`, `baseline update`).
  - Auto-discovered scenarios `S00-env-bootstrap`, `S01-worker-crash-mid-batch`, `S02-kafka-redelivery-rebalance`, `S03-db-timeout-retry-storm`.
  - Proof bundle writer (`report.json`, `summary.md`, `metrics.json`, `ground_truth.json`, failure `logs/`).
- **Phase 3 — Performance Regression Gate & CI:**
  - `S04-load-baseline-regression` (warm-up 15s + measure 60s, median 3 runs), Actuator Prometheus + Docker stats collector, `baselines/S04-load-baseline-regression.json` (provisional), `INV-04`/`INV-05` comparator, and sabotage tests.
  - GitHub Actions workflows: `.github/workflows/pr-check.yml` and `.github/workflows/full-verify.yml`.
- **Phase 4 — Agent Skills & CDP Adapters:**
  - 6 portable skills under `skills/*/SKILL.md` (`de-factory-mode`, `architecture`, `sql`, `kafka`, `reliability`, `verify`), `scripts/validate_skills.py`, and `docs/06-agent-host-integration.md`.
  - Optional `cdp-full` overlay (`infra/docker-compose.cdp.yml`), idempotent Elasticsearch (`search_projector.py`, `S05`) and Qdrant (`vector_projector.py`, `S06`) projectors + unit tests.
- **Phase 5 — MCP Server & Open-Source Polish:**
  - Zero-dependency MCP stdio server `mcp/defactory_mcp.py` (`list_scenarios`, `run_scenario`, `get_report`, `diff_baseline`).
  - `LICENSE` (Apache-2.0), `CONTRIBUTING.md`, `SECURITY.md`, PR/Issue templates, `README.en.md`, and `docs/07-demo-walkthrough.md`.

### Verified Evidence
- Live Docker verification (`S00`–`S03`): **4/4 PASS** (see `docs/07-demo-walkthrough.md` and PR #34).
- Offline CI (`pr-check.yml`): contracts, skill frontmatter, ArchUnit, Java & Python unit/sabotage suites **PASS**.

### Open Follow-ups (Honest Status)
- `#16` (`P2-08`): optional live Docker mutation/sabotage run (unit sabotage tests already pass).
- `#21` (`P3-05`): optional live Docker slowdown run against `S04` (unit sabotage tests already pass).
- `#26` (`P4-05`) & `#27` (`P4-06`): live `cdp-full` Elasticsearch & Qdrant replay runs.
- `#30` (`P5-03`): visual GIF/video demo recording (written walkthrough & bilingual quickstart complete).
