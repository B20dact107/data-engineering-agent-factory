# 03. Đặc tả 6 bất biến & Hợp đồng kiểm chứng

Tài liệu này biến 6 mục tiêu trong sơ đồ kiến trúc thành **điều kiện Pass/Fail đo được bằng máy**, tránh đánh giá cảm tính.

---

## 1. Bảng tổng hợp 6 bất biến

| ID | Tên bất biến | Scenario mẫu | Điều kiện Pass |
|---|---|---|---|
| `INV-01` | Không mất dữ liệu khi worker crash | `S01-worker-crash-mid-batch` | `missing_count == 0` sau khi worker khởi động lại & lag drain về `0` |
| `INV-02` | Không tạo duplicate khi Kafka redelivery | `S02-kafka-redelivery-rebalance` | `duplicate_count == 0` ở cả ledger (`processed_events`) và sink (`event_facts`) |
| `INV-03` | Không sai statistics khi retry | `S03-db-timeout-retry-storm` | `abs(actual_sum - expected_sum) == 0` và `actual_count == expected_count` cho mọi bucket |
| `INV-04` | Không giảm throughput sau thay đổi code | `S04-load-baseline-regression` | `throughput_rps >= baseline_rps * (1 - 0.10)` (ngưỡng mặc định 10%) |
| `INV-05` | Tự phát hiện regression latency, CPU, RAM | `S04-load-baseline-regression` | `p95`, `p99`, `cpu_p95`, `mem_peak_mb` không vượt ngưỡng regression so với baseline |
| `INV-06` | Tự tạo môi trường kiểm thử distributed systems | `S00-env-bootstrap` | Một lệnh CLI dựng sạch stack, pass healthcheck trong ≤ 90s và teardown sạch |

> Ghi chú: Các ngưỡng số (10%, 15%, 30s…) là giá trị khởi điểm có thể cấu hình riêng trong từng `scenario.yaml` và hiệu chỉnh theo phần cứng chạy CI/máy dev.

---

## 2. Chi tiết từng bất biến

### `INV-01`: Không mất dữ liệu khi worker crash
- **Giả lập lỗi:**
  1. Publish `N = 10,000` unique events (có `event_id` định danh xác định theo seed).
  2. Chờ đến khi worker đã consume khoảng `30%–50%` batch (kiểm tra offset hoặc counter).
  3. Gửi `SIGKILL` vào container worker (không cho graceful shutdown để mô phỏng crash thật).
  4. Chờ `5s`, khởi động lại worker.
  5. Chờ cho đến khi consumer lag == `0` (SLA recovery ≤ `30s`).
- **Công thức kiểm tra:**
  - `expected_valid = ground_truth.valid_event_ids`
  - `expected_dlq = ground_truth.poison_event_ids`
  - `actual_pg = SELECT event_id FROM processed_events`
  - `actual_dlq = read_all(events.dlq)`
  - `missing_valid = expected_valid - actual_pg`
  - `missing_dlq = expected_dlq - actual_dlq`
  - **Pass khi:** `len(missing_valid) == 0` **AND** `len(missing_dlq) == 0`.
- **Kiểm tra phụ (ClickHouse eventual consistency):** Trong ≤ `30s` sau khi PG hoàn tất, `FINAL` query trên `event_facts` phải khớp `actual_pg`.

### `INV-02`: Không tạo duplicate khi Kafka redelivery
- **Giả lập lỗi:**
  1. Publish `N = 5,000` events mới, trong đó cố ý chèn `10%` event trùng `event_id`.
  2. Giữa chừng, **reset consumer offset** lùi lại để ép Kafka gửi lại `1,000` messages đã xử lý.
  3. (Biến thể nâng cao) Chạy 2 worker replica, dừng đột ngột 1 replica để ép rebalance storm.
- **Công thức kiểm tra:**
  - PostgreSQL: `SELECT COUNT(*) - COUNT(DISTINCT event_id) FROM processed_events` == `0`.
  - ClickHouse (dùng `ReplacingMergeTree` hoặc dedup query): `SELECT COUNT(*) - COUNT(DISTINCT event_id) FROM event_facts FINAL` == `0` (và kiểm tra `total_rows` thô không vượt ngưỡng cảnh báo để tránh dựa hoàn toàn vào `FINAL` chậm).
  - **Pass khi:** `pg_duplicates == 0` **AND** `ch_distinct_count == len(expected_valid)` **AND** không có bản ghi trùng trong `events.dlq` vượt ngưỡng mong đợi (hoặc nếu DLQ cho phép at-least-once thì kiểm tra theo unique `event_id`).

### `INV-03`: Không sai statistics khi retry
- **Giả lập lỗi:**
  1. Dùng Toxiproxy chèn độ trễ (`500ms–2000ms`) và ngắt kết nối TCP ngẫu nhiên (`timeout` / `reset_peer`) giữa worker ↔ PostgreSQL và worker ↔ ClickHouse.
  2. Gửi `N = 5,000` `purchase` events có `merchant_id` và `amount` (dùng số nguyên minor unit / `DECIMAL`, tránh floating point) từ seeded generator.
  3. Gỡ fault proxy sau `20s`, chờ hệ thống retry và lag về `0`.
- **Công thức kiểm tra:**
  - So sánh theo từng `(merchant_id, hour_bucket)`:
    - `pg_stats.event_count == expected_stats.event_count`
    - `pg_stats.total_amount == expected_stats.total_amount`
    - `ch_stats.event_count == expected_stats.event_count`
    - `ch_stats.total_amount == expected_stats.total_amount`
  - **Pass khi:** `mismatched_buckets == 0` ở cả PostgreSQL và ClickHouse.

### `INV-04` & `INV-05`: Throughput, Latency, CPU và RAM Regression
- **Điều kiện chạy:** Chạy trên cùng cấu hình tài nguyên giới hạn (CPU limit / memory limit trong Docker Compose) để số liệu so sánh giữa các commit có ý nghĩa.
- **Kịch bản tải chuẩn:**
  - Warm-up: `15s` (loại bỏ chi phí JIT/connection pool lạnh).
  - Đo chính thức: `60s` với tốc độ cố định hoặc ramp-up theo `scenario.yaml`.
  - Chỉ đo trên môi trường không chạy song song nhiều fault nặng để tránh nhiễu.
- **Metrics bắt buộc:**

| Metric | Nguồn đo | Ngưỡng cảnh báo regression (mặc định) |
|---|---|---|
| `throughput_msg_per_sec` | Verifier / Prometheus | Giảm > `10%` so với baseline |
| `e2e_latency_p50_ms` | Timestamp event → persisted | Tăng > `15%` (hoặc > `+10ms`) |
| `e2e_latency_p95_ms` | Timestamp event → persisted | Tăng > `15%` (hoặc > `+25ms`) |
| `e2e_latency_p99_ms` | Timestamp event → persisted | Tăng > `20%` (hoặc > `+50ms`) |
| `cpu_p95_percent` | cAdvisor / Docker stats | Tăng > `15%` |
| `memory_peak_mb` | cAdvisor / JVM Actuator | Tăng > `15%` (hoặc > `+64MB`) |
| `error_rate_percent` | Actuator / Worker metrics | > `0.1%` (ngoài các poison message chủ đích) |

> **Lưu ý chống flaky:** Trên máy dev hoặc shared CI runner, so sánh baseline nên chạy ít nhất `2–3` lượt (hoặc dùng median) trước khi kết luận regression thật.

### `INV-06`: Tự tạo môi trường kiểm thử distributed systems
- Một lệnh duy nhất (dự kiến): `defactory env up --profile core`
- Yêu cầu:
  - Không đụng tới port/volume của dự án khác (dùng dynamic/prefixed Compose project name).
  - Không phụ thuộc service ngoài Internet trong khi chạy test (pin image versions).
  - Clean teardown `defactory env down -v` xóa sạch state giữa các lần chạy.
  - Tự export logs nếu bất kỳ container nào unhealthy trong quá trình bootstrap.

---

## 3. Hợp đồng `scenario.yaml`

Mỗi thư mục `scenarios/<id>/scenario.yaml` khai báo kịch bản theo chuẩn thống nhất:

```yaml
id: S01-worker-crash-mid-batch
name: Worker crash mid-batch preserves zero data loss
invariants:
  - INV-01
  - INV-02
profile: core # kafka + postgres + clickhouse + toxiproxy + worker + prometheus
workload:
  seed: 20261226
  valid_events: 10000
  duplicate_ratio: 0.0
  poison_events: 20
faults:
  - type: container_kill
    target: pipeline-worker
    signal: SIGKILL
    trigger:
      consumed_ratio_gte: 0.35
    restart_after_seconds: 5
expectations:
  max_recovery_seconds: 30
  missing_valid_events: 0
  missing_dlq_events: 0
  pg_duplicates: 0
  ch_eventual_sync_seconds: 30
```

---

## 4. Schema Proof Bundle (`artifacts/<run-id>/report.json`)

Mọi lần chạy verification đều xuất file JSON chuẩn để CI và AI agent đọc trực tiếp:

```json
{
  "run_id": "20261226-111500-abc1234",
  "git_sha": "abc1234",
  "scenario_id": "S01-worker-crash-mid-batch",
  "profile": "core",
  "status": "PASS",
  "duration_seconds": 48.2,
  "invariants": [
    {
      "id": "INV-01",
      "status": "PASS",
      "expected": { "missing_valid": 0, "missing_dlq": 0 },
      "actual": { "missing_valid": 0, "missing_dlq": 0 }
    },
    {
      "id": "INV-02",
      "status": "PASS",
      "expected": { "pg_duplicates": 0 },
      "actual": { "pg_duplicates": 0 }
    }
  ],
  "metrics": {
    "recovery_seconds": 11.4,
    "throughput_msg_per_sec": 1820.5,
    "e2e_latency_p50_ms": 18.2,
    "e2e_latency_p95_ms": 47.6,
    "e2e_latency_p99_ms": 84.1,
    "cpu_p95_percent": 52.3,
    "memory_peak_mb": 412.0
  },
  "baseline_diff": null,
  "evidence_paths": {
    "summary_md": "artifacts/20261226-111500-abc1234/summary.md",
    "worker_log": "artifacts/20261226-111500-abc1234/logs/pipeline-worker.log"
  }
}
```
