# 02. Kiến trúc hệ thống — Data Engineering Agent Factory

Tài liệu này mô tả kiến trúc 4 tầng, ranh giới cơ học theo **Dune-for-Data**, ma trận quyền ghi dữ liệu (single-writer ownership) và thiết kế chi tiết của **Automated Verification Engine**.

---

## 1. Kiến trúc 4 tầng

```mermaid
flowchart TB
    subgraph L1["Tầng 1: AI Coding Agent Hosts"]
        H1["Codex"]
        H2["Cursor"]
        H3["Claude Code"]
        H4["Antigravity"]
    end

    subgraph L2["Tầng 2: Backend & Data Agent Skills"]
        O["de-factory-mode (Orchestrator)"]
        S1["architecture"]
        S2["sql"]
        S3["kafka"]
        S4["reliability"]
        S5["verify"]
        O --> S1
        O --> S2
        O --> S3
        O --> S4
        O --> S5
    end

    subgraph L3["Tầng 3: Reference Target Stack"]
        K["Kafka (KRaft)"]
        W["Spring Boot Worker & API"]
        P[("PostgreSQL (State / Outbox / Dedup)")]
        CH[("ClickHouse (Analytics / Stats)")]
        OPT["Optional Phase 4 Adapters: Elasticsearch · Qdrant"]
        K --> W
        W --> P
        W --> CH
        W -.-> OPT
    end

    subgraph L4["Tầng 4: Automated Verification Engine"]
        ENV["Env Provisioner (Docker Compose / Testcontainers)"]
        FI["Fault Injector (Kill · Pause · Toxiproxy · Rebalance)"]
        LOAD["Load Generator (k6 / Producer Bench)"]
        CHK["Consistency & Recovery Verifier"]
        PERF["Performance & Resource Regression Gate"]
        RPT["Proof Bundle Writer (report.json · summary.md)"]
    end

    L1 --> L2
    L2 -->|"Edit & Enforce"| L3
    S5 --> L4
    ENV --> L3
    FI --> L3
    LOAD --> K
    L3 --> CHK
    L3 --> PERF
    CHK --> RPT
    PERF --> RPT
    RPT -.->|"Evidence & Pass/Fail"| L1
```

### Nguyên tắc tách biệt giữa các tầng
- **Tầng 1 & 2** không phụ thuộc cứng vào một IDE hay model cụ thể; toàn bộ skill viết theo chuẩn `SKILL.md` để dùng lại xuyên suốt Codex, Cursor, Claude Code, Antigravity.
- **Tầng 3** là hệ thống đích thực tế (reference pipeline) để **kiểm chứng thật**, không dùng mock giả. Đồng thời thiết kế đủ gọn để ai clone repo cũng dựng được trên laptop cá nhân (Docker).
- **Tầng 4** độc lập với logic nghiệp vụ của worker: verifier đối chiếu bằng **ground-truth ledger** riêng do load generator tạo ra, đảm bảo worker không thể "tự chấm điểm" cho chính mình.

---

## 2. Luồng dữ liệu của Reference Pipeline (Bài toán mẫu: CDP Event Pipeline)

Chọn một nghiệp vụ quen thuộc nhưng đủ "xương" để lộ mọi lỗi distributed systems: **Customer Event Ingestion & Real-time Aggregation** (ví dụ: `view`, `click`, `purchase` events từ CDP).

```mermaid
sequenceDiagram
    participant Gen as Load / Event Producer
    participant K as Kafka (events.raw)
    participant W as Spring Boot Worker
    participant PG as PostgreSQL (processed_events + stats_ledger + outbox)
    participant CH as ClickHouse (event_facts + hourly_stats)
    participant DLQ as Kafka (events.dlq)

    Gen->>K: Publish Event(event_id, user_id, type, amount, ts)
    K->>W: Deliver batch (manual ack)
    alt Transient error / Retry exhausted
        W->>W: Retry with exponential backoff + jitter
        W->>DLQ: Route poison message (if non-retryable / max attempts)
    else Valid event
        W->>PG: Tx: INSERT processed_events(event_id) ON CONFLICT DO NOTHING
        Note over W,PG: Chỉ cập nhật aggregates & outbox khi INSERT thành công (idempotent)
        PG-->>W: Commit OK
        W->>CH: Async / batch sink from outbox (dedup key: event_id / ReplacingMergeTree)
        W->>K: Manual commit offset (chỉ sau khi PG commit thành công)
    end
```

### Vì sao thiết kế luồng này?
- **At-least-once từ Kafka + Idempotent consumer tại PostgreSQL** là mẫu chuẩn thực tế, vừa đơn giản vừa kiểm chứng được chính xác behavior khi crash trước/sau `commit offset`.
- **PostgreSQL làm Transactional Source of Truth** cho deduplication & exact statistics ledger; **ClickHouse làm OLAP sink** đọc theo lô từ outbox/relay (giúp kiểm chứng cả độ trễ đồng bộ lẫn xử lý trùng lặp ở tầng analytics).
- **DLQ bắt buộc** cho poison pill, giúp phân biệt giữa *mất dữ liệu* và *cách ly dữ liệu lỗi có kiểm soát*.

---

## 3. Quy tắc `Dune-for-Data` (Cưỡng chế cơ học)

Thay vì viết hàng trăm dòng dặn dò, repo áp dụng 5 quy tắc cơ học:

1. **Ranh giới package trong Spring Boot bằng ArchUnit:**
   - `domain` không được import `kafka`, `jdbc`, `spring.web`.
   - `consumer` chỉ được gọi `application` use cases, không gọi trực tiếp `repository` hay `clickhouse`.
   - `analytics` không được ghi ngược vào bảng transactional của `postgres`.
2. **Single-Writer Ownership Matrix (`ownership.yaml`):**
   - Mỗi Kafka topic, PostgreSQL table, ClickHouse table (và sau này ES index / Qdrant collection) khai báo đúng 1 owner service + 1 writer module.
   - CI kiểm tra không có module khác chứa SQL `INSERT/UPDATE/DELETE` hoặc producer trỏ vào resource không thuộc quyền sở hữu.

| Resource | Loại | Single Writer | Readers | Vai trò |
|---|---|---|---|---|
| `events.raw` | Kafka topic | `load-generator` / `ingestion-api` | `pipeline-worker` | Nguồn sự kiện đầu vào |
| `events.dlq` | Kafka topic | `pipeline-worker` | `verifier`, ops tool | Lưu poison message sau khi hết retry |
| `processed_events` | PostgreSQL table | `pipeline-worker (ledger)` | `verifier` | Chốt chặn idempotency (`event_id` PK) |
| `merchant_stats` | PostgreSQL table | `pipeline-worker (ledger)` | `api`, `verifier` | Thống kê chính xác (exact aggregates) |
| `outbox_events` | PostgreSQL table | `pipeline-worker (ledger)` | `outbox-relay` | Cầu nối đáng tin cậy sang ClickHouse/ES/Qdrant |
| `event_facts` | ClickHouse table | `outbox-relay` | `analytics-api`, `verifier` | Bảng fact phục vụ OLAP |
| `cdp_profiles` *(Phase 4)* | Elasticsearch index | `search-projector` | `api`, `verifier` | Tìm kiếm profile/event CDP |
| `user_embeddings` *(Phase 4)* | Qdrant collection | `vector-projector` | `api`, `verifier` | Vector search / recommendation |

3. **Schema & Migration an toàn:**
   - PostgreSQL quản lý bằng Flyway (`db/migration/V__*.sql`), cấm sửa migration đã commit.
   - ClickHouse quản lý bằng file migration đánh số riêng (`clickhouse/migrations/`).
   - Payload Kafka định nghĩa bằng JSON Schema / Avro trong `contracts/` (có kiểm tra backward compatibility).
4. **Scenario cô lập tự discovery:**
   - Mỗi bài test sự cố nằm trong `scenarios/<id>/scenario.yaml`. Runner tự quét thư mục, không phải sửa code runner trung tâm khi thêm scenario mới.
5. **Skill cô lập tự discovery:**
   - Mỗi skill nằm trong `skills/<name>/SKILL.md` theo chuẩn chung (frontmatter + checklist + lệnh verify).

---

## 4. Kiến trúc Automated Verification Engine (`verifier/`)

Đây là "trái tim" tạo nên sự khác biệt của dự án. Verifier chạy như một CLI độc lập (ví dụ `defactory verify --scenario all` — ngôn ngữ đề xuất Go hoặc Python cho orchestration nhẹ, gọi k6 + Docker API + SQL clients + Prometheus HTTP API).

### Các module của Verifier

1. **Environment Provisioner**
   - Đọc profile từ `infra/docker-compose.yml` (hoặc Testcontainers cho fast CI).
   - Khởi tạo cụm sạch với project/network cô lập, đợi healthcheck cho Kafka, PostgreSQL, ClickHouse, Toxiproxy, worker và Prometheus.
   - Thu thập version/image digest và git SHA để gắn vào proof bundle.
2. **Workload & Ground-Truth Generator**
   - Bắn tập event có kiểm soát (seeded deterministic generator) gồm cả normal events, duplicate events có chủ đích, và optional poison messages.
   - Ghi lại **ground-truth manifest** (tổng số unique `event_id`, tổng tiền/count theo `merchant_id` và khung giờ, danh sách expected DLQ IDs) **trước và trong** khi chạy.
3. **Fault Injector**
   - **Process crash:** `docker kill --signal SIGKILL <worker>` giữa lúc consumer lag > 0, chờ một khoảng `t`, khởi động lại worker.
   - **Kafka redelivery / rebalance:** Reset offset có kiểm soát hoặc spawn/kill worker replica thứ 2 để kích hoạt group rebalance.
   - **Network & dependency faults (Toxiproxy):** Inject latency spike, bandwidth limit, TCP reset hoặc ngắt kết nối PostgreSQL / ClickHouse tạm thời để ép retry path hoạt động.
4. **Consistency, Idempotency & Recovery Checker**
   - Đợi consumer lag về `0` (có timeout SLA recovery, ví dụ ≤ 30s).
   - Query trực tiếp PostgreSQL, ClickHouse và `events.dlq`.
   - Đối chiếu 6 công thức bất biến (xem [03-invariants-and-verification-spec.md](./03-invariants-and-verification-spec.md)).
5. **Load Test & Resource Regression Gate**
   - Chạy profile tải ổn định (ví dụ warm-up 15s + đo 60s bằng k6 hoặc producer benchmark).
   - Thu thập `throughput (msg/s)`, `latency (p50, p95, p99)`, `CPU (%)`, `RAM / JVM heap (MB)`, `GC pause`, `error rate` qua Prometheus/cAdvisor/Actuator.
   - So sánh với `baselines/<scenario>.json`; fail nếu vượt ngưỡng cho phép.
6. **Proof Bundle Writer**
   - Xuất kết quả vào `artifacts/<run-id>/`:
     - `report.json` (kết quả máy đọc được cho CI và AI agent)
     - `summary.md` (tóm tắt người đọc được, gắn vào PR comment)
     - `metrics.json` & `logs/` (snapshot phục vụ debug khi fail)

---

## 5. Vòng lặp làm việc của AI Agent với hệ thống

```mermaid
flowchart LR
    T["Task (vd: tối ưu batch size consumer)"] --> P["de-factory-mode chọn Skill & Plan"]
    P --> E["AI sửa code trong phạm vi Dune"]
    E --> M["Mechanical Gates (Compile · ArchUnit · Schema Lint)"]
    M -->|"Fail"| E
    M -->|"Pass"| V["Automated Verification Engine"]
    V -->|"Fail (mất msg / dup / chậm / RAM tăng)"| R["Đọc report.json & logs"]
    R --> E
    V -->|"Pass"| B["Xuất Proof Bundle & mở PR"]
```

Khi đạt được vòng lặp này, AI agent chuyển từ **"viết code rồi hi vọng chạy đúng"** sang **"đề xuất thay đổi, tự chứng minh bằng bằng chứng đo được, rồi mới bàn giao"**.

---

## 6. Lựa chọn công nghệ đề xuất (MVP)

| Lớp | Công nghệ | Lý do chọn |
|---|---|---|
| Target Worker & API | **Java 21 + Spring Boot 3** | Khớp trực tiếp sơ đồ kiến trúc, hệ sinh thái Kafka/ArchUnit/Micrometer mạnh |
| Architecture Guard | **ArchUnit** | Chặn dependency sai ngay khi chạy `./gradlew test` / `mvn test` |
| Broker | **Apache Kafka (KRaft mode)** | Gọn hơn (không cần ZooKeeper), sát production |
| OLTP / Ledger DB | **PostgreSQL 16** | ACID mạnh, `ON CONFLICT DO NOTHING` cho idempotency & outbox |
| OLAP / Analytics DB | **ClickHouse** | Phù hợp CDP analytics, hỗ trợ kiểm chứng async sink & dedup merge |
| Fault Injection | **Docker Engine + Toxiproxy** | Tái hiện kill/restart, latency, packet drop, partition lỗi lặp lại được |
| Load Test | **k6** (hoặc custom Go/Java producer cho Kafka raw) | Nhẹ, cấu hình script rõ ràng, xuất JSON dễ so baseline |
| Observability | **Micrometer + Prometheus + cAdvisor** | Thu thập p50/p95/p99, throughput, CPU, RAM chuẩn xác |
| Verifier CLI | **Python 3.11+ hoặc Go** | Gọn nhẹ, quản lý Docker/SQL/JSON tốt; chốt ở ADR-0001 |
| Phase 4 Adapters | **Elasticsearch + Qdrant** | Mở rộng kiểm chứng search indexing & vector pipeline cho CDP |
