# 06. Tích hợp `SKILL.md` trên các AI Coding Agent

Toàn bộ skill trong repo được chuẩn hóa theo thư mục cô lập `skills/<name>/SKILL.md` (YAML frontmatter gồm `name` và `description`, cộng 3 mục bắt buộc `## When to use`, `## Checklist`, `## Required Verification`) và được kiểm tra cơ học bởi `scripts/validate_skills.py` trên mỗi PR.

---

## 1. Danh sách skills hiện có

| Skill | Đường dẫn | Vai trò |
|---|---|---|
| `de-factory-mode` | `skills/de-factory-mode/SKILL.md` | Orchestrator chính (tương tự `poteto-mode` của `pstack`) |
| `architecture` | `skills/architecture/SKILL.md` | Ranh giới Dune-for-Data, single-writer, ArchUnit |
| `sql` | `skills/sql/SKILL.md` | PostgreSQL Flyway, ClickHouse `ReplacingMergeTree`, exact money math |
| `kafka` | `skills/kafka/SKILL.md` | At-least-once, manual ack, idempotency, rebalance, DLQ |
| `reliability` | `skills/reliability/SKILL.md` | Retry/backoff/jitter, timeout, outbox relay, observability |
| `verify` | `skills/verify/SKILL.md` | Chạy Automated Verification Engine và đọc `report.json` |

---

## 2. Cách dùng theo từng nền tảng

### Antigravity
* Đặt repo làm workspace hiện tại.
* Hoặc trỏ/copy các thư mục trong `skills/` vào `.agents/skills/` (theo chuẩn discovery của Antigravity).
* Bắt đầu task bằng chỉ dẫn: *"Đọc `AGENTS.md` và `skills/de-factory-mode/SKILL.md` rồi thực hiện task ..."*.

### Cursor
* `AGENTS.md` ở root được đọc tự động làm ngữ cảnh dự án.
* Có thể mention trực tiếp `@skills/de-factory-mode/SKILL.md` (hoặc tạo symlink `.cursor/rules` trỏ vào `skills/`).

### Claude Code
* Claude Code hỗ trợ định dạng `SKILL.md` theo từng thư mục cô lập.
* Có thể copy/symlink `skills/*` sang `.claude/skills/`, hoặc gọi trực tiếp: *"Follow `skills/de-factory-mode/SKILL.md` and `skills/verify/SKILL.md` for this change."*

### OpenAI Codex CLI
* Codex tự động đọc `AGENTS.md` tại root repository.
* Khi giao task về Kafka, SQL hoặc performance, chỉ định rõ skill cần tuân thủ (ví dụ `skills/kafka/SKILL.md` + `skills/verify/SKILL.md`).

---

## 3. Kiểm tra tính hợp lệ cơ học

```bash
python scripts/validate_skills.py
```

Script này được chạy tự động trong GitHub Actions workflow `.github/workflows/pr-check.yml`.

> **Lưu ý kiểm thử:** Định dạng `SKILL.md` đã được validate tự động qua `scripts/validate_skills.py`; các hướng dẫn tích hợp từng host dựa trên tài liệu/quy ước discovery chuẩn của từng công cụ (chưa chạy benchmark tự động hóa trên cả 4 IDE cùng lúc trong CI).
