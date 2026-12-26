# 05. Cấu trúc repository & Quy ước (Conventions)

Thiết kế cây thư mục áp dụng nguyên tắc **Dune-for-Data**: file/thư mục cô lập, reserved names, tự động discovery và tối thiểu hóa các file cấu hình trung tâm dễ conflict.

---

## 1. Cấu trúc thư mục mục tiêu

```text
data-engineering-agent-factory/
├── README.md
├── AGENTS.md
├── ownership.yaml                     # Single-writer ownership matrix cho mọi topic/table/index
├── contracts/                         # Schema dùng chung (JSON Schema / Avro)
│   └── event.schema.json
├── docs/
│   ├── 01-research-pstack-and-dune.md
│   ├── 02-architecture.md
│   ├── 03-invariants-and-verification-spec.md
│   ├── 04-roadmap-and-task-plan.md
│   ├── 05-repo-structure-and-conventions.md
│   └── adr/
│       └── 0001-tech-stack-and-dune-boundaries.md
├── skills/                            # Reserved file: SKILL.md (tự discovery)
│   ├── de-factory-mode/SKILL.md
│   ├── architecture/SKILL.md
│   ├── sql/SKILL.md
│   ├── kafka/SKILL.md
│   ├── reliability/SKILL.md
│   └── verify/SKILL.md
├── infra/                             # Ephemeral distributed test environment
│   ├── docker-compose.yml             # profile: core (kafka, postgres, clickhouse, toxiproxy, prom)
│   ├── docker-compose.cdp.yml         # profile: cdp-full (+ elasticsearch, qdrant)
│   ├── prometheus/
│   └── toxiproxy/
├── services/                          # Reference Target Stack
│   └── pipeline-worker/               # Java 21 + Spring Boot 3 + ArchUnit
│       ├── src/main/java/.../
│       │   ├── domain/                # Không phụ thuộc Kafka/JDBC/Web
│       │   ├── application/           # Use cases & ports
│       │   ├── consumer/              # Kafka listener, manual ack, DLQ
│       │   ├── ledger/                # PostgreSQL single writer (idempotency + stats + outbox)
│       │   └── analytics/             # Outbox relay -> ClickHouse single writer
│       ├── src/main/resources/
│       │   └── db/migration/          # Flyway SQL migrations
│       └── src/test/java/.../
│           └── ArchitectureTest.java  # ArchUnit rules
├── scenarios/                         # Reserved file: scenario.yaml (tự discovery)
│   ├── S00-env-bootstrap/scenario.yaml
│   ├── S01-worker-crash-mid-batch/scenario.yaml
│   ├── S02-kafka-redelivery-rebalance/scenario.yaml
│   ├── S03-db-timeout-retry-storm/scenario.yaml
│   └── S04-load-baseline-regression/scenario.yaml
├── baselines/                         # Performance baselines (chỉ cập nhật có chủ đích)
│   └── S04-load-baseline-regression.json
├── verifier/                          # Automated Verification Engine CLI
└── artifacts/                         # Git-ignored output (report.json, summary.md, logs)
```

---

## 2. Reserved Files & Chuẩn `SKILL.md`

Để tương thích tốt với nhiều AI agent hosts (Codex, Cursor, Claude Code, Antigravity), mỗi skill nằm trong `skills/<name>/SKILL.md` với YAML frontmatter gọn:

```markdown
---
name: kafka
description: Design and review Kafka producers/consumers for at-least-once safety, idempotency, rebalance handling, and DLQ routing.
---

# Kafka Engineering Skill

## When to use
...

## Checklist (must verify)
1. Partition key matches ordering / dedup requirements.
2. Consumer uses manual ack AFTER durable state commit.
3. Poison messages route to DLQ instead of blocking partition forever.

## Required Verification
Run `defactory verify --scenario S01-worker-crash-mid-batch` and `S02-kafka-redelivery-rebalance`.
```

---

## 3. Quy ước `ADR` (Architecture Decision Records)

- Mọi quyết định kiến trúc ảnh hưởng đến tech stack, boundary, data ownership hoặc ngưỡng regression phải có một file đánh số trong `docs/adr/XXXX-short-title.md`.
- Không sửa đè nội dung quyết định cũ; khi thay đổi quyết định, tạo ADR mới và đánh dấu ADR cũ là `Superseded by ADR-XXXX`.

---

## 4. Quy ước commit & PR

- Branch: `feat/...`, `fix/...`, `docs/...`, `scenario/...`, `skill/...`.
- Commit message theo Conventional Commits (`docs:`, `feat:`, `fix:`, `test:`, `chore:`).
- Từ Phase 2 trở đi, PR đụng vào `services/` hoặc `infra/` phải đính kèm kết quả từ `artifacts/<run-id>/summary.md`.
