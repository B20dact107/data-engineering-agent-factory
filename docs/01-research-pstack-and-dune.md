# 01. Nghiên cứu nền tảng: `pstack` và kiến trúc `Dune`

Tài liệu này phân tích hai mô hình tham chiếu tạo cảm hứng cho **Data Engineering Agent Factory** (đều gắn với quy trình agent engineering của Lauren Tan / `@poteto`), chỉ ra những gì có thể kế thừa trực tiếp và những gì phải xây mới cho bài toán **Backend & Data Engineering**.

---

## 1. Tổng quan `pstack`

**`pstack`** là bộ **skills, playbooks và engineering principles** mã nguồn mở cho AI coding agent (khởi nguồn từ plugin trên Cursor, sau đó được port sang Claude Code và các định dạng skill chuẩn cho Codex/CLI agent).

### Mục tiêu
Giải quyết hiện tượng **"AI slop"**: agent sinh code rất nhanh nhưng không kiểm chứng kỹ, bỏ qua nguyên nhân gốc rễ, tạo diff cồng kềnh và buộc kỹ sư phải "trông trẻ" (babysit) liên tục.

### Các thành phần chính
1. **Central Orchestrator (`poteto-mode`):**
   - Thay vì prompt mơ hồ kiểu *"fix bug này đi"*, người dùng gọi một chế độ điều phối duy nhất.
   - Agent ánh xạ mục tiêu vào playbook phù hợp (bugfix, refactor, feature, performance investigation…), lập danh sách bước rõ ràng trước khi sửa code và gọi đúng skill cần thiết.
2. **Modular Workflow Skills:**
   - Các skill chuyên biệt cho điều tra và thiết kế trước khi code (`how`, `why`, `architect`, `arena`, `interrogate`, `unslop`).
   - Giúp agent hiểu luồng thực tế thay vì đoán từ tên file.
3. **Engineering Principles Library:**
   - Codify nguyên tắc kỹ thuật cụ thể (ví dụ: *subtract before you add*, *encode lessons in structure*) để agent viện dẫn khi ra quyết định thiết kế.
4. **Verification-First Loop:**
   - Agent **không được phép** kết thúc task chỉ vì compile pass hoặc unit test xanh.
   - Phải có "done check" rõ ràng và **bằng chứng thực tế** (artifact từ script kiểm chứng cục bộ, output CLI, ảnh chụp UI hoặc log chạy end-to-end).

### Khả năng tái sử dụng
Kiến trúc skill dạng file markdown cô lập (`SKILL.md`) rất dễ mở rộng và tương thích đa nền tảng (**Codex**, **Cursor**, **Claude Code**, **Antigravity**).

---

## 2. Tổng quan kiến trúc `Dune`

**`Dune`** là phương pháp thiết kế codebase **thân thiện với AI agent** (agent-friendly architecture). Xuất phát điểm rất thực tế:

> Phần lớn AI agent (và cả kỹ sư đang vội) bước vào task với **ngữ cảnh hẹp**: một prompt ngắn, vài file mở gần đó, và không có mental model đầy đủ của toàn hệ thống.

Nếu chỉ viết *"xin đừng import X từ Y"* trong `AGENTS.md`, agent vẫn sẽ đi đường tắt: copy pattern gần nhất, nhét code vào file đang mở, tránh xóa code cũ vì sợ hỏng, hoặc tạo nhánh `if/else` mới trong file gốc.

### Triết lý cốt lõi
> **"Make the locally obvious change the globally correct change."**  
> *(Biến thay đổi dễ thấy nhất ở cục bộ thành thay đổi đúng nhất trên toàn hệ thống.)*

### 5 nguyên tắc cơ học của `Dune`
1. **Đường chuẩn ít phải ra quyết định hơn đường tắt:** Không khuyến khích layout tự chế hay wrapper tùy tiện.
2. **Dependency cấm phải fail cơ học:** Dùng compiler, linter, dependency-cruiser / ArchUnit thay vì chỉ nhắc nhở bằng văn bản.
3. **Mỗi dữ liệu bền vững chỉ có một chủ sở hữu ghi rõ ràng (Single Writer):** Ngăn nhiều tính năng cùng ghi vào một store, flag hoặc cache.
4. **Tính năng mới thêm file/thư mục cô lập thay vì rẽ nhánh trong file gốc dùng chung:** Giảm conflict và giảm nguy cơ agent sửa hỏng logic đang chạy.
5. **Ngoại lệ phải hẹp, tường minh và được review như thay đổi kiến trúc:** Không để "tạm thời lần này" biến thành chuẩn ngầm.

Đi kèm là cơ chế **reserved files & autonomous discovery**: module mới tự khai báo qua tên file quy ước trong thư mục riêng, thay vì phải sửa một danh sách đăng ký khổng lồ ở trung tâm.

---

## 3. Khoảng trống khi áp dụng thẳng vào Backend & Data Engineering

`pstack` và `Dune` làm rất tốt cho ứng dụng client/web (UI verification, React/Electron module boundaries). Tuy nhiên, khi chuyển sang **Backend & Data Engineering** (đặc biệt với hệ thống phân tán kiểu CDP), xuất hiện các rủi ro mà UI test hay unit test không bắt được:

| Rủi ro phân tán | Vì sao unit test / compile check bỏ lọt? |
|---|---|
| Worker crash giữa lúc consume & commit offset | Mock consumer không có `SIGKILL` hay state dở dang giữa DB và Kafka offset |
| Kafka redelivery / rebalance storm | Test tuần tự chỉ gửi mỗi event đúng 1 lần |
| Retry làm nhân đôi số liệu thống kê (stats inflation) | Logic cộng dồn `count = count + 1` nhìn "đúng" ở happy path nhưng sai khi retry |
| Outbox / Dual-write lệch giữa PostgreSQL & Kafka / ClickHouse | Lỗi chỉ xảy ra khi một bên chết đúng cửa sổ thời gian giữa 2 lần ghi |
| Sụt throughput hoặc phình latency/CPU/RAM | Unit test không đo tải, backpressure, GC pause, kích thước batch hay query plan |
| Lệch schema / merge key ở OLAP (ClickHouse), Search (ES), Vector (Qdrant) | Khác biệt ngữ nghĩa giữa transactional upsert và eventual consistency / async merge |

**Kết luận nghiên cứu:**  
Để cạnh tranh bằng sản phẩm thực tế trong mảng Backend & Data, không thể chỉ sao chép bộ markdown skills. Giá trị cốt lõi phải nằm ở sự kết hợp **3 trụ cột**:
1. **Playbooks & Skills** (kế thừa `pstack`) — dạy agent *cách thiết kế & điều tra*.
2. **Dune-for-Data Boundaries** (kế thừa `Dune`) — buộc agent *không thể đi đường tắt* bằng ArchUnit, schema/contract validation, single-writer rules.
3. **Automated Verification Engine** (phần sáng tạo riêng cho Data Engineering) — buộc agent *phải chứng minh* tính đúng đắn & hiệu năng dưới điều kiện sự cố thật.

---

## 4. Bảng ánh xạ thiết kế

| Thành phần `pstack` / `Dune` | Phiên bản trong `Data Engineering Agent Factory` |
|---|---|
| `poteto-mode` orchestrator | `skills/de-factory-mode/SKILL.md` — phân loại task (pipeline, SQL, Kafka, reliability, perf) & gắn done check |
| Investigation skills (`how`, `why`, `architect`) | `skills/architecture/`, `skills/sql/`, `skills/kafka/`, `skills/reliability/` |
| UI / CLI verification script | `verifier/` — Automated Verification Engine chạy scenario sự cố thật trên stack Docker/Testcontainers |
| Screenshot / CLI artifact proof | `artifacts/<run-id>/report.json` + `summary.md` + baseline diff |
| Dependency cruiser (TS/Electron) | ArchUnit (Spring Boot) + SQL/Schema lint + topic/table ownership manifest |
| Feature folder + reserved file | `skills/<name>/SKILL.md` & `scenarios/<id>/scenario.yaml` tự động discovery |
| Single writer store (client state) | Single-writer ownership matrix cho Kafka topic, PostgreSQL table, ClickHouse table, ES index, Qdrant collection |

---

## 5. Định hướng phạm vi thực tế

Để tránh sa đà vào lý thuyết hoặc dựng quá nhiều hạ tầng ngay từ đầu:
- **MVP (Phase 1–3):** Tập trung vào cụm cốt lõi **Kafka + Spring Boot + PostgreSQL + ClickHouse** cùng Automated Verification Engine chứng minh trọn vẹn 6 bất biến.
- **Mở rộng (Phase 4):** Bổ sung adapter cho **Elasticsearch** (search indexing & alias/replay consistency) và **Qdrant** (embedding upsert idempotency & stale-vector cleanup) — bám sát bài toán CDP thực tế.
- **Đóng gói hệ sinh thái (Phase 5):** Đóng gói skill/plugin/MCP server để gọi thẳng từ Codex, Cursor, Claude Code và Antigravity.

---

## Tham khảo nguồn
- `pstack` by Lauren Tan (`@poteto`): <https://github.com/backnotprop/pstack> (mirror) và plugin gốc trên hệ sinh thái Cursor.
- `Dune` architecture pattern (Lauren Tan / `@poteto`): triết lý *agent-friendly architecture* — *make the locally obvious change the globally correct change*, mechanical boundaries, single writer, isolated feature folders.
