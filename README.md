# HCMUS Guide — Admission & Study Assistant

> Đồ án sinh viên CSC10014 — Team 05. Không phải website tuyển sinh chính thức của HCMUS.

## Bắt đầu tại đây (macOS / Windows)

**[Hướng dẫn cài đặt và chạy bằng Docker Desktop — từng bước cho macOS và Windows](docs/DOCKER_LOCAL.md)**

Bản sản phẩm có tài khoản, lịch và thông báo hiện nằm trên branch `feat/week1-auth-calendar-monitoring` ([PR #14](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/pull/14)), chưa merge vào main tại thời điểm cập nhật tài liệu. Các thành viên cần clone đúng branch, không chạy hướng dẫn MVP cũ ở port 5501.

### Quick start — Docker, chưa cần Ollama

Cài Git và Docker Desktop, mở Docker Desktop (Windows dùng Linux containers với WSL 2). Mở Terminal trên macOS hoặc PowerShell trên Windows:

```bash
git clone --branch feat/week1-auth-calendar-monitoring --single-branch https://github.com/vinhdu1233-tech/hcmus-admission-assistant.git
cd hcmus-admission-assistant
```

Tạo file môi trường nếu chưa có:

**macOS**
```bash
test -f .env || cp .env.example .env
```

**Windows PowerShell**
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Cả hai hệ điều hành:

```bash
docker compose -f compose.product.yml up -d --build
docker compose -f compose.product.yml ps
```

- Website: http://localhost:8080/
- Đăng ký / đăng nhập: http://localhost:8080/portal.html#account
- Calendar: http://localhost:8080/portal.html#calendar
- MailHog (OTP): http://localhost:8025/
- Kiểm tra phiên bản: http://localhost:8080/api/config

Để dùng AI local, cài Ollama và chọn **một** trong hai cấu hình AI trong [hướng dẫn đầy đủ](docs/DOCKER_LOCAL.md#4-chạy-ai-với-ollama-tùy-chọn). Không cần cài Python, Node.js hoặc SQLite trên máy nếu chạy Docker. Không cần API key để chạy chế độ mặc định hoặc Ollama local.

## Ba tính năng chính

| Feature | Phạm vi hiện tại trên development branch |
| --- | --- |
| **F1 — Verified Admissions Lookup** | Tra cứu dữ liệu tuyển sinh đã xác minh qua SQLite, trả về nguồn chính thức. Dataset cấu trúc gồm 39 ngành/nhóm ngành năm 2026. |
| **F2 — AI Major Exploration** | Nhận diện ý định, truy xuất theo từ khóa, gợi ý ngành, hỗ trợ ngữ cảnh có giới hạn và giải thích bằng Ollama tùy chọn. |
| **F3 — Smart Admissions Planning & Progress Tracking** | Checklist theo tài khoản, lịch chính thức/cá nhân, giám sát nguồn tuyển sinh, đề xuất deadline để Admin xác minh, cập nhật lịch cá nhân có xác nhận, lời nhắc và thông báo. |

Authentication, OTP, RBAC, lịch sử chat và Admin Dashboard là dịch vụ hỗ trợ chung, không phải Feature 4 độc lập. F3 hỗ trợ chuẩn bị hồ sơ, **không nộp hồ sơ thật vào hệ thống HCMUS**.

## Kiến trúc chạy local

```text
Browser (localhost:8080)
  -> guide container: Node.js proxy -> FastAPI (internal :8000)
       |-- SQLite: admissions.sqlite3 + product.sqlite3
       |-- Worker: source monitoring, reminders, notifications
       |-- SMTP -> mailhog container (:1025; web UI localhost:8025)
       |-- Optional Ollama -> native host (:11434) OR ollama container
  -> Browser notification permission / Web Push (optional)
```

Docker dùng volume `guide_data` để lưu dữ liệu và khóa phát triển. Tài khoản, lịch sử chat và checklist được thiết kế lưu theo tài khoản; ngữ cảnh suy luận của chatbot vẫn chủ yếu nằm trong RAM và có giới hạn. Không dùng `down -v` nếu muốn giữ dữ liệu.

## Phạm vi và trạng thái

- Chế độ mặc định không gọi model AI trả phí; retrieval vẫn hoạt động. Ollama local hỗ trợ F2 và một số câu tiếp nối, không phải tất cả câu hỏi đều gọi AI.
- Chưa triển khai nâng cấp semantic intent, hybrid RAG, persistent reasoning context và benchmark 500 cases; đây là kế hoạch phát triển.
- 39 bản tóm tắt chương trình do nhóm biên soạn dựa trên các nguồn HCMUS; không phải toàn văn chương trình đào tạo. Mã xét tuyển lấy theo bảng chính thức; chênh lệch mã trong nguồn giới thiệu ngành AI được ghi ở `data/curated/program_profiles_2026.json`.
- Không suy đoán điểm chuẩn, học phí hay dữ liệu năm chưa xác minh. Calendar chỉ công bố mốc đã được Admin xác minh; các mốc TEST chỉ dùng local.
- Docker smoke và MVP checks trên commit `f6c299af` đã PASS; Product week 1 integration còn FAIL ở browser regression. [CI](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/actions/runs/45990036706). Không coi branch là bản phát hành production. Web Push thật, trải nghiệm macOS/Windows và usability với người dùng vẫn cần xác nhận.

## Tài liệu

- [Docker Desktop: macOS / Windows, Admin, OTP, Ollama, DBeaver, troubleshooting](docs/DOCKER_LOCAL.md)
- [Week 1 product setup and acceptance](docs/WEEK1_PRODUCT_SETUP.md) — tài liệu kỹ thuật giai đoạn trước; ưu tiên hướng dẫn Docker hiện tại khi chạy full stack.
- [SQLite và Router](README_DATABASE_ROUTER.md)
- [Retrieval và Ollama](README_RAG.md)
- [Multi-turn conversation](README_MULTITURN.md)
- [Kiểm tra MVP 3 Features](README_MVP_3_TASKS.md)

Nguồn chính: https://tuyensinh.hcmus.edu.vn/ và website các khoa trực thuộc HCMUS.
