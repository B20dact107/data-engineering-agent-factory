# Data Engineering Agent Factory

> **AI không chỉ viết được data pipeline — mà còn phải chứng minh pipeline hoạt động đúng khi hệ thống gặp sự cố.**

**Tài liệu Tiếng Việt** · [English Quickstart](./README.en.md)

**Data Engineering Agent Factory** là dự án mã nguồn mở lấy cảm hứng từ **pstack** và kiến trúc **Dune** (Lauren Tan / `@poteto`), nhưng được thiết kế chuyên biệt cho **Backend & Data Engineering** (Kafka, Spring Boot, PostgreSQL, ClickHouse, mở rộng cho Elasticsearch & Qdrant trong bài toán CDP).

Thay vì chỉ dừng ở bộ prompt hoặc skill markdown, dự án kết hợp:
1. **Agent Skills & Playbooks** (tương thích Codex, Cursor, Claude Code, Antigravity)
2. **Dune-for-Data Structural Rules** (ràng buộc kiến trúc cơ học bằng linter/ArchUnit/schema thay vì chỉ nhắc nhở bằng văn bản)
3. **Reference Distributed Pipeline** (Kafka + Spring Boot + Database thực tế)
4. **Automated Verification Engine** (tự dựng môi trường distributed systems, fault injection, kiểm tra idempotency/consistency, load test và chặn regression về latency/CPU/RAM)

---

## Kiến trúc tổng quan

```mermaid
flowchart TD
    A["AI Coding Agents (Codex / Cursor / Claude Code / Antigravity)"]
    B["Backend & Data Agent Skills (Architecture · SQL · Kafka · Reliability · Verify)"]
    C1["Kafka (Broker / Redelivery / DLQ)"]
    C2["Spring Boot (Pipeline Worker / API)"]
    C3["Databases (PostgreSQL · ClickHouse · ES · Qdrant)"]
    D["Automated Verification Engine (Fault injection · Consistency · Idempotency · Load test · Recovery)"]
    E["Proof Bundle (report.json · metrics · baseline diff)"]

    A --> B
    B --> C1
    B --> C2
    B --> C3
    C1 --> D
    C2 --> D
    C3 --> D
    D --> E
    E -.->|"Pass/Fail evidence"| A
```

---

## 6 bất biến cốt lõi (Core Invariants)

Mọi thay đổi code do AI hoặc con người thực hiện đều phải vượt qua các kiểm chứng tự động sau:

| # | Bất biến | Cách kiểm chứng |
|---|---|---|
| 1 | **Không mất dữ liệu khi worker crash** | `SIGKILL` worker giữa lúc xử lý batch, restart và đối chiếu `unique(produced) == unique(persisted) + unique(dlq)` |
| 2 | **Không tạo duplicate khi Kafka redelivery** | Cố ý gửi lại event / trigger rebalance, kiểm tra `duplicate_count == 0` tại sink và bảng thống kê |
| 3 | **Không sai statistics khi retry** | Gây lỗi tạm thời (timeout, 5xx, restart DB), so sánh tổng/count/revenue sau retry với ground-truth ledger |
| 4 | **Không giảm throughput sau khi thay đổi code** | Load test định kỳ so sánh `msg/s` với baseline đã lưu, fail nếu sụt vượt ngưỡng |
| 5 | **Tự phát hiện regression về latency, CPU và RAM** | So sánh `p50/p95/p99`, CPU peak/avg, RAM/GC footprint với `baselines/*.json` |
| 6 | **Tự tạo môi trường kiểm thử distributed systems** | Một lệnh duy nhất dựng/hủy cụm tạm thời (Kafka, PostgreSQL, ClickHouse, Toxiproxy, worker, metrics) |

---

## Tài liệu dự án

| Tài liệu | Nội dung |
|---|---|
| [AGENTS.md](./AGENTS.md) | Quy tắc ngắn gọn cho AI coding agent làm việc trong repo |
| [01-research-pstack-and-dune.md](./docs/01-research-pstack-and-dune.md) | Nghiên cứu `pstack` & `Dune`, điểm mạnh, khoảng trống ở Backend/Data và cách chuyển hóa |
| [02-architecture.md](./docs/02-architecture.md) | Kiến trúc 4 tầng, quy tắc Dune-for-Data, single-writer ownership, thiết kế Verification Engine |
| [03-invariants-and-verification-spec.md](./docs/03-invariants-and-verification-spec.md) | Đặc tả chi tiết 6 bất biến, phương pháp fault injection, công thức đối soát và schema `report.json` |
| [04-roadmap-and-task-plan.md](./docs/04-roadmap-and-task-plan.md) | Kế hoạch triển khai theo từng Phase (0–5), tiêu chí nghiệm thu và backlog GitHub Issues |
| [05-repo-structure-and-conventions.md](./docs/05-repo-structure-and-conventions.md) | Cấu trúc thư mục chuẩn, reserved files, format `SKILL.md`, `scenario.yaml` và quy ước ADR |
| [06-agent-host-integration.md](./docs/06-agent-host-integration.md) | Hướng dẫn dùng bộ `skills/*/SKILL.md` trên Antigravity, Cursor, Claude Code, Codex |
| [07-demo-walkthrough.md](./docs/07-demo-walkthrough.md) | Walkthrough demo end-to-end với số đo live verification thật (`S00`–`S03`) |
| [ADR-0001](./docs/adr/0001-tech-stack-and-dune-boundaries.md) | Quyết định kiến trúc đầu tiên về tech stack MVP và ranh giới module |
| [mcp/README.md](./mcp/README.md) | Cấu hình thin MCP server `defactory-mcp` |

---

## Trạng thái hiện tại

- **v0.1.0 (Phase 0 → Phase 5):** Đã hoàn thiện kiến trúc, Reference Pipeline (`Kafka + Spring Boot + PostgreSQL + ClickHouse`), Automated Verification Engine (`S00`–`S06`), GitHub Actions CI (`pr-check.yml`, `full-verify.yml`), 6 Agent Skills (`SKILL.md`), CDP adapters (Elasticsearch & Qdrant), `defactory-mcp` và bộ tài liệu/templates mã nguồn mở.
- **Đã kiểm chứng live trên Docker thật:** `S00`–`S03` **PASS** (xem [07-demo-walkthrough.md](./docs/07-demo-walkthrough.md)).
- Chi tiết phiên bản: xem [CHANGELOG.md](./CHANGELOG.md).

---

## Giấy phép

Dự án phát hành theo giấy phép **Apache-2.0** — xem [LICENSE](./LICENSE).
