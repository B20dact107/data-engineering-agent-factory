# Data Engineering Agent Factory

> **AI shouldn't just write data pipelines — it must prove they behave correctly under failure.**

**English Quickstart** · [Tài liệu Tiếng Việt](./README.md)

**Data Engineering Agent Factory** is an open-source blueprint inspired by **pstack** and **Dune** (Lauren Tan / `@poteto`), tailored for **Backend & Data Engineering** (Kafka, Spring Boot, PostgreSQL, ClickHouse, plus optional Elasticsearch & Qdrant CDP adapters).

## 4-Layer Architecture
1. **AI Coding Agent Hosts:** Codex, Cursor, Claude Code, Antigravity (via `AGENTS.md`, `skills/*/SKILL.md`, and `mcp/defactory_mcp.py`).
2. **Backend & Data Agent Skills (`skills/`):** `de-factory-mode`, `architecture`, `sql`, `kafka`, `reliability`, `verify`.
3. **Reference Target Stack (`services/`, `infra/`):** Kafka (KRaft) + Spring Boot 3.4 / Java 21 (ArchUnit-guarded) + PostgreSQL 16 (Flyway ledger/outbox) + ClickHouse 24.8 + Toxiproxy + Prometheus/cAdvisor. Optional `cdp-full` overlay adds Elasticsearch & Qdrant.
4. **Automated Verification Engine (`verifier/`, `scenarios/`):** Discovers `S00`–`S06`, injects faults (`SIGKILL`, offset reset, Toxiproxy latency/TCP reset), checks data consistency/idempotency/regression gates, and emits `report.json` + `summary.md` + `metrics.json`.

## 5-Minute Quickstart

### 1. Run Offline Mechanical Gates (No Docker Required)
```bash
pip install -r verifier/requirements.txt
python scripts/validate_contracts.py
python scripts/validate_skills.py
python verifier/defactory.py list
python -m unittest discover -s verifier/tests -v
mvn -f services/pipeline-worker/pom.xml -B test
```

### 2. Run Live Distributed Verification (Requires Docker)
```bash
mvn -f services/pipeline-worker/pom.xml -B package -DskipTests
python verifier/defactory.py verify --scenario S00-env-bootstrap
python verifier/defactory.py verify --scenario S01-worker-crash-mid-batch
python verifier/defactory.py verify --scenario S02-kafka-redelivery-rebalance
python verifier/defactory.py verify --scenario S03-db-timeout-retry-storm
python verifier/defactory.py env down -v
```

### 3. Connect `defactory-mcp`
See [mcp/README.md](./mcp/README.md) to expose `list_scenarios`, `run_scenario`, `get_report`, and `diff_baseline` over MCP stdio.

## Documentation
- [AGENTS.md](./AGENTS.md)
- [01 — Research: pstack & Dune](./docs/01-research-pstack-and-dune.md)
- [02 — System Architecture](./docs/02-architecture.md)
- [03 — Invariants & Verification Spec](./docs/03-invariants-and-verification-spec.md)
- [04 — Roadmap & Task Plan](./docs/04-roadmap-and-task-plan.md)
- [05 — Repo Structure & Conventions](./docs/05-repo-structure-and-conventions.md)
- [06 — Agent Host Integration Guide](./docs/06-agent-host-integration.md)
- [07 — End-to-End Demo Walkthrough](./docs/07-demo-walkthrough.md)
- [ADR-0001 — Tech Stack & Dune Boundaries](./docs/adr/0001-tech-stack-and-dune-boundaries.md)
- [CHANGELOG.md](./CHANGELOG.md)
