# 07. End-to-End Demo Walkthrough (Proof-First Loop)

Tài liệu này mô tả kịch bản demo thực tế dựa trên các lần chạy **live verification thật** của dự án (run IDs từ Phase 1–2 trên Docker Desktop `26.1.4`), minh họa đúng vòng lặp: **sửa code → tiêm lỗi → phát hiện bug → sửa nguyên nhân gốc → PASS kèm proof bundle**.

---

## 1. Bước 1 — Agent nhận task & kích hoạt skill
* Đọc `AGENTS.md` + `skills/de-factory-mode/SKILL.md`.
* Chọn skill chuyên biệt (ví dụ `skills/kafka/SKILL.md` + `skills/verify/SKILL.md`).
* Khai báo trước invariant bắt buộc pass (`INV-01`, `INV-02`, `INV-03`).

## 2. Bước 2 — Chạy Verification Engine bắt lỗi thật
Khi chạy `python verifier/defactory.py verify --scenario all` lần đầu trên cụm Docker thật, Engine đã tự động phát hiện và ghi lại bằng chứng trong `artifacts/`:
1. **Alpine IPv6 healthcheck trap:** ClickHouse `localhost:8123` trả `Connection refused` → đổi sang `127.0.0.1` (PR #34, commit `f060fa1`).
2. **Toxiproxy distroless image:** không có `/bin/sh` và `wget` → đổi sang `["CMD", "/toxiproxy-cli", "list"]`.
3. **Kafka JVM starvation & offset bleed:** polling `kafka-consumer-groups.sh` mỗi giây + không reset `--to-latest` trước mỗi scenario → chuyển sang polling nhẹ bằng `psql` + atomic snapshot + reset offset an toàn (PR #34, commit `1e01435`).

## 3. Bước 3 — Xác nhận Proof Bundle PASS (số đo thật)

| Scenario | Run ID | Status | Bằng chứng chính |
|---|---|---|---|
| `S00-env-bootstrap` | `20261226-052130-32afb42` | **PASS** | `INV-06`: 7/7 healthy, `bootstrap_seconds: 80.3s ≤ 90.0s` |
| `S01-worker-crash-mid-batch` | `20261226-054100-32afb42` | **PASS** | `INV-01`/`INV-02`: `missing_valid: 0`, `missing_dlq: 0`, `pg_duplicates: 0`, `ch_duplicates: 0`, `500/500`, `recovery_seconds: 67.48s` |
| `S02-kafka-redelivery-rebalance` | `20261226-053606-32afb42` | **PASS** | `INV-01`/`INV-02`: `missing_valid: 0`, `missing_dlq: 0`, `pg_duplicates: 0`, `ch_duplicates: 0`, `500/500`, `recovery_seconds: 38.92s` |
| `S03-db-timeout-retry-storm` | `20261226-053903-32afb42` | **PASS** | `INV-01`/`INV-02`/`INV-03`: `missing_valid: 0`, `pg_duplicates: 0`, `ch_duplicates: 0`, `pg_mismatched_buckets: 0`, `ch_mismatched_buckets: 0`, `300/300`, `recovery_seconds: 27.94s` |

## 4. Bước 4 — Chứng minh bắt được bug (Sabotage Tests)
Chạy:
```bash
python -m unittest discover -s verifier/tests -v
```
* **Sabotage `INV-01`:** commit Kafka offset trước PG write → `missing_valid == 1` → **FAIL**.
* **Sabotage `INV-02`/`INV-03`:** bỏ `ON CONFLICT DO NOTHING` → `pg_duplicates == 1`, `ch_duplicates == 1`, `pg_mismatched_buckets == 1` → **FAIL**.
* **Sabotage `INV-04`:** giảm batch size làm throughput tụt `-25%` → **FAIL**.
* **Sabotage `INV-05`:** N+1 latency / CPU spin / RAM leak / error rate `0.5%` → **FAIL** kèm danh sách chính xác các metric bị regression.

## 5. Bước 5 — Dọn môi trường trả lại RAM
```bash
python verifier/defactory.py env down -v
```

> **Ghi chú:** Kịch bản GIF/video screencast minh họa trực quan có thể quay bổ sung sau trên issue `#30`.
