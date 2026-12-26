# ADR-0001: Lựa chọn Tech Stack MVP và Ranh giới Dune-for-Data

- **Trạng thái:** Proposed
- **Ngày:** 2026-12-26

## Bối cảnh

Dự án **Data Engineering Agent Factory** cần vừa chứng minh được triết lý *verification-first* (tương tự `pstack`) và *agent-friendly boundaries* (tương tự `Dune`), vừa chạy mượt trên môi trường dev cá nhân lẫn CI mà không bị quá tải hạ tầng ngay từ đầu.

## Quyết định

1. **Tập trung MVP vào bộ cốt lõi:**
   - **Broker:** Apache Kafka (KRaft mode — không dùng ZooKeeper).
   - **Worker & API:** Java 21 + Spring Boot 3 (khớp trực tiếp với kiến trúc tham chiếu).
   - **OLTP / Idempotency Ledger:** PostgreSQL 16 (Flyway migrations).
   - **OLAP / Analytics Sink:** ClickHouse.
   - **Fault Injection:** Docker Engine + Toxiproxy.
   - **Observability:** Micrometer + Prometheus + cAdvisor.
2. **Tách Elasticsearch và Qdrant sang Phase 4 (profile `cdp-full`):**
   - Giữ profile `core` gọn nhẹ để mọi contributor chạy được trên máy 16GB RAM.
   - Vẫn giữ thiết kế `outbox_events` và `ownership.yaml` sẵn sàng cắm thêm `search-projector` (ES) và `vector-projector` (Qdrant).
3. **Cưỡng chế ranh giới cơ học ngay từ Phase 1:**
   - Dùng **ArchUnit** trong `services/pipeline-worker` để chặn cross-layer imports.
   - Dùng `ownership.yaml` để khóa single-writer ownership.
4. **Ngôn ngữ cho Automated Verification Engine (`verifier/`):**
   - Chốt cụ thể giữa **Go** và **Python 3.11+** khi bắt đầu Phase 2 (ưu tiên công cụ giúp contributor cài đặt nhanh, tương tác tốt với Docker SDK, Kafka client, SQL client, Toxiproxy HTTP API và xuất JSON/Markdown gọn).
5. **Skill format phổ quát:**
   - Sử dụng `skills/<name>/SKILL.md` với YAML frontmatter để tái sử dụng trên Codex, Cursor, Claude Code và Antigravity.

## Hệ quả

- **Tích cực:** Phạm vi MVP sắc nét, dễ hoàn thiện vòng lặp end-to-end trong vài tuần; dễ chứng minh cả 6 bất biến thật trên máy cá nhân.
- **Đánh đổi:** Tạm hoãn kịch bản kiểm chứng đặc thù của Elasticsearch (refresh/alias/mapping) và Qdrant (vector upsert/deletion) sang Phase 4.
- **Rủi ro cần theo dõi:** Số đo hiệu năng trên máy dev có thể dao động — giải quyết bằng giới hạn CPU/RAM cho container, warm-up phase và chạy median nhiều lượt ở Phase 3.
