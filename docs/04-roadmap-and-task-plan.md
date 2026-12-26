# 04. Roadmap & Kế hoạch công việc chi tiết

Kế hoạch triển khai theo từng giai đoạn ngắn, mỗi phase đều tạo ra **sản phẩm chạy được & kiểm chứng được** thay vì đợi làm xong hết mới test.

---

## Tổng quan tiến độ (Phases)

```mermaid
flowchart LR
    P0["Phase 0: Docs & Design"] --> P1["Phase 1: Infra & Reference Pipeline"]
    P1 --> P2["Phase 2: Verification Engine (INV-01..03)"]
    P2 --> P3["Phase 3: Perf & Regression Gate (INV-04..05)"]
    P3 --> P4["Phase 4: Agent Skills & CDP Adapters"]
    P4 --> P5["Phase 5: Packaging & Open-Source Polish"]
```

| Phase | Mục tiêu chính | Deliverable chính | Ước lượng |
|---|---|---|---|
| **Phase 0** | Nghiên cứu `pstack`/`Dune`, kiến trúc, đặc tả 6 bất biến, tạo repo | Tài liệu `docs/*`, `README.md`, `AGENTS.md`, `ADR-0001` | ✅ Đã xong (tạo ở bước này) |
| **Phase 1** | Dựng môi trường distributed systems & Reference Pipeline tối thiểu | `infra/` + `services/pipeline-worker` + ArchUnit + Flyway + `ownership.yaml` | 1–2 tuần |
| **Phase 2** | Xây Automated Verification Engine cho tính đúng đắn & phục hồi | `verifier/` + Scenarios `S00`, `S01`, `S02`, `S03` + `report.json` | 1.5–2 tuần |
| **Phase 3** | Đo tải & tự phát hiện regression hiệu năng/tài nguyên | k6/bench + Prometheus/cAdvisor + `S04` + `baselines/` + GitHub Actions | 1–1.5 tuần |
| **Phase 4** | Viết bộ Agent Skills chuẩn + mở rộng CDP (ES / Qdrant) | `skills/*` (`SKILL.md`), MCP/CLI wrapper, adapter Elasticsearch & Qdrant | 2 tuần |
| **Phase 5** | Hoàn thiện mã nguồn mở, demo end-to-end với AI agent | Video/GIF demo, template repo, docs tiếng Anh/Việt, release `v0.1.0` | 1 tuần |

---

## Chi tiết từng công việc (Backlog gợi ý cho GitHub Issues)

### Phase 1 — Ephemeral Infra & Reference Pipeline (`INV-06` nền tảng)
- [ ] **P1-01:** Tạo `infra/docker-compose.yml` (Kafka KRaft, PostgreSQL 16, ClickHouse, Toxiproxy, Prometheus, cAdvisor) kèm healthchecks và resource limits.
- [ ] **P1-02:** Tạo `contracts/event.schema.json` định nghĩa schema sự kiện CDP (`event_id`, `user_id`, `merchant_id`, `type`, `amount_minor`, `currency`, `occurred_at`).
- [ ] **P1-03:** Tạo `ownership.yaml` khai báo single-writer ownership cho toàn bộ topic/table.
- [ ] **P1-04:** Khởi tạo `services/pipeline-worker` (Java 21, Spring Boot 3, Spring Kafka, JDBC/Flyway, ClickHouse client, Actuator/Micrometer).
- [ ] **P1-05:** Viết Flyway migrations (`processed_events`, `merchant_stats`, `outbox_events`) và ClickHouse migrations (`event_facts`, `hourly_stats`).
- [ ] **P1-06:** Cài đặt consumer idempotent (`ON CONFLICT DO NOTHING`), manual offset commit, exponential backoff retry và định tuyến `events.dlq` cho poison message.
- [ ] **P1-07:** Cài đặt `outbox-relay` đồng bộ lô từ PostgreSQL sang ClickHouse với dedup key.
- [ ] **P1-08:** Viết **ArchUnit tests** cưỡng chế ranh giới module (Dune-for-Data) và script kiểm tra `ownership.yaml`.

**Tiêu chí nghiệm thu Phase 1:** Chạy `./gradlew test` (bao gồm ArchUnit) xanh; `docker compose up -d` lên đủ service healthy; bắn thử 100 event vào `events.raw` thấy dữ liệu đúng ở PostgreSQL và ClickHouse.

---

### Phase 2 — Automated Verification Engine: Correctness & Recovery (`INV-01`, `INV-02`, `INV-03`, `INV-06`)
- [ ] **P2-01:** Khởi tạo CLI `verifier/` (lệnh `env up`, `env down`, `verify --scenario <id|all>`).
- [ ] **P2-02:** Viết **Seeded Workload & Ground-Truth Generator** (sinh normal, duplicate, poison events và xuất `ground_truth.json`).
- [ ] **P2-03:** Implement `S00-env-bootstrap` kiểm chứng thời gian dựng/hủy môi trường (`INV-06`).
- [ ] **P2-04:** Implement Fault Injector cho `container_kill` (`SIGKILL` + restart) và `S01-worker-crash-mid-batch` (`INV-01`).
- [ ] **P2-05:** Implement Fault Injector cho Kafka offset reset / rebalance và `S02-kafka-redelivery-rebalance` (`INV-02`).
- [ ] **P2-06:** Implement tích hợp **Toxiproxy** (latency spike, TCP timeout/reset) và `S03-db-timeout-retry-storm` (`INV-03`).
- [ ] **P2-07:** Xây **Proof Bundle Writer** xuất `artifacts/<run-id>/report.json`, `summary.md` và thu gom logs khi fail.
- [ ] **P2-08:** Thêm test "mutation/sabotage" (cố tình tắt `ON CONFLICT` hoặc commit offset trước DB write) để chứng minh Verifier **bắt được lỗi thật** (không false-positive).

**Tiêu chí nghiệm thu Phase 2:** Tất cả `S00–S03` pass trên bản code đúng **và** fail rõ ràng với nguyên nhân chính xác khi cố tình cài bug.

---

### Phase 3 — Load Test & Performance Regression Gate (`INV-04`, `INV-05`)
- [ ] **P3-01:** Viết kịch bản tải chuẩn (warm-up 15s + đo 60s) cho `S04-load-baseline-regression`.
- [ ] **P3-02:** Thu thập `throughput`, `e2e_latency (p50/p95/p99)`, `cpu_p95`, `memory_peak_mb`, `GC pause`, `error_rate` từ Prometheus/cAdvisor/Actuator.
- [ ] **P3-03:** Tạo cơ chế lưu & so sánh `baselines/S04-load-baseline-regression.json` (chạy median nhiều lượt để giảm nhiễu).
- [ ] **P3-04:** Tạo GitHub Actions workflow:
  - Fast PR check: compile + ArchUnit + schema/ownership check + smoke `S01/S02` (nếu runner đủ tài nguyên).
  - Full / nightly check: chạy `S00–S04` và đăng `summary.md` làm PR artifact/comment.
- [ ] **P3-05:** Thử nghiệm một commit cố tình làm chậm (ví dụ thêm N+1 query hoặc sleep nhỏ / giảm batch size) để chứng minh Regression Gate chặn được.

**Tiêu chí nghiệm thu Phase 3:** Commit gây giảm throughput >10% hoặc tăng p95/CPU/RAM vượt ngưỡng bị Verifier đánh dấu `FAIL` kèm bảng diff cụ thể.

---

### Phase 4 — Agent Skills & Mở rộng CDP Adapters
- [ ] **P4-01:** Viết `skills/de-factory-mode/SKILL.md` (orchestrator kiểu `poteto-mode` định tuyến task và gắn bắt buộc verification step).
- [ ] **P4-02:** Viết 4 skill cốt lõi:
  - `skills/architecture/SKILL.md` (Dune boundaries, single-writer, outbox)
  - `skills/sql/SKILL.md` (PostgreSQL/ClickHouse migration, dedup key, `EXPLAIN`)
  - `skills/kafka/SKILL.md` (partition key, ack mode, rebalance, DLQ, idempotency)
  - `skills/reliability/SKILL.md` (retry/backoff/jitter, timeout, backpressure, observability)
- [ ] **P4-03:** Viết `skills/verify/SKILL.md` hướng dẫn AI agent chạy `verifier`, đọc `report.json`, phân tích lỗi và lặp lại cho đến khi `PASS`.
- [ ] **P4-04:** Thử nghiệm song song trên **Codex / Cursor / Claude Code / Antigravity** để kiểm tra tính tương thích `SKILL.md`.
- [ ] **P4-05:** *(CDP Extension)* Thêm optional profile `cdp-full` với **Elasticsearch** (`search-projector`) và scenario kiểm chứng index replay / alias consistency.
- [ ] **P4-06:** *(CDP Extension)* Thêm **Qdrant** (`vector-projector`) và scenario kiểm chứng embedding upsert idempotency & stale-vector cleanup.

**Tiêu chí nghiệm thu Phase 4:** Giao 1 task thực tế cho AI agent (ví dụ *"tối ưu batch consumer mà không làm mất message hay tụt throughput"*), agent tự lập plan theo skill, sửa code và đính kèm `report.json` xanh.

---

### Phase 5 — Đóng gói & Mã nguồn mở
- [ ] **P5-01:** Đóng gói thin MCP server hoặc plugin wrapper (`defactory-mcp`) để agent gọi `run_scenario`, `get_report`, `diff_baseline` trực tiếp như tool.
- [ ] **P5-02:** Thêm `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, GitHub Issue & PR templates (bắt buộc dán proof bundle khi sửa pipeline).
- [ ] **P5-03:** Viết quickstart song ngữ (EN/VI) và quay demo ngắn minh họa: *Agent sửa code → Verifier tiêm lỗi `SIGKILL` → phát hiện bug → Agent tự sửa lại → PASS*.
- [ ] **P5-04:** Tag release `v0.1.0`.

---

## Nguyên tắc ưu tiên
1. **Chứng minh bắt được bug trước khi tối ưu nhiều tính năng:** Một Verifier nhỏ nhưng phát hiện chắc chắn lỗi `SIGKILL`/duplicate (P2-08) giá trị hơn hàng chục skill markdown chưa có môi trường kiểm chứng.
2. **Giữ Docker nhẹ:** Profile `core` chạy mượt trên laptop 16GB RAM; `elasticsearch` và `qdrant` tách riêng sang profile `cdp-full`.
3. **Không trộn perf benchmark với chaos test:** Luôn tách riêng kịch bản fault injection (`S01–S03`) và kịch bản đo hiệu năng (`S04`).
