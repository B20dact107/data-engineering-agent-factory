# AGENTS.md — Hướng dẫn cho AI Coding Agent

Repo này tuân theo triết lý **Dune-for-Data** (cách sửa rõ ràng nhất ở cục bộ cũng phải đúng về kiến trúc toàn cục) và **Verification-First** (lấy cảm hứng từ `pstack`).

## Quy tắc cốt lõi

1. **Không tuyên bố "hoàn tất" chỉ vì code build pass hoặc unit test xanh.** Mọi thay đổi ảnh hưởng đến pipeline, SQL, Kafka config, retry, hoặc hiệu năng phải kèm bằng chứng từ Automated Verification Engine (khi các scenario tương ứng đã sẵn sàng).
2. **Đọc trước khi sửa:** Trước khi thay đổi kiến trúc hoặc contract, đọc [docs/02-architecture.md](./docs/02-architecture.md) và [docs/03-invariants-and-verification-spec.md](./docs/03-invariants-and-verification-spec.md).
3. **Single Writer:** Mỗi dữ liệu bền vững (bảng, topic, index, collection) chỉ có duy nhất một module/service được quyền ghi. Không thêm đường ghi song song vào shared table/store.
4. **Thêm mới bằng thư mục cô lập:**
   - Skill mới: tạo `skills/<skill-name>/SKILL.md` (không sửa file điều phối trung tâm bằng `if/else` dài).
   - Scenario kiểm chứng mới: tạo `scenarios/<scenario-id>/scenario.yaml` + assertions riêng.
   - Quyết định kiến trúc lớn: thêm ADR mới trong `docs/adr/`.
5. **Thất bại cơ học (Mechanical Enforcement):** Khi có thể chặn bằng ArchUnit, schema validation, linter, hoặc integration invariant test, hãy mã hóa thành kiểm tra tự động thay vì chỉ ghi chú bằng văn bản.
6. **Không tự hạ ngưỡng kiểm chứng:** Không sửa file trong `baselines/` hoặc nới threshold trong `scenarios/` chỉ để làm xanh CI nếu chưa có lý do kỹ thuật và phê duyệt rõ ràng.
7. **Tối thiểu hóa thay đổi (Subtract before you add):** Không tạo wrapper hoặc abstraction mới khi cấu trúc chuẩn đã đủ dùng.

## Trạng thái repo hiện tại

Repo hiện đang ở **Phase 0 (Documentation & Architecture)**. Khi người dùng yêu cầu triển khai code, bám sát thứ tự trong [docs/04-roadmap-and-task-plan.md](./docs/04-roadmap-and-task-plan.md).
