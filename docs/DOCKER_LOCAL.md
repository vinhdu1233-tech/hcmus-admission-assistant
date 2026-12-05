# Hướng dẫn cài đặt HCMUS Guide bằng Docker — macOS & Windows

CSC10014 · Team 05 · Môi trường phát triển / demo local

Hướng dẫn này dành cho thành viên mới, kể cả chưa cài Python hay Node.js. Các lệnh được đối chiếu với `compose.product.yml`, `compose.ollama-native.yml`, `compose.ollama.yml`, Dockerfile và script tạo Admin trong branch sản phẩm. Đây không phải hướng dẫn deploy public.

## 1. Chuẩn bị

| macOS | Windows |
| --- | --- |
| [Docker Desktop cho Mac](https://docs.docker.com/desktop/setup/install/mac-install/) (chọn Apple Silicon hoặc Intel đúng với máy) | [Docker Desktop cho Windows](https://docs.docker.com/desktop/setup/install/windows-install/) (khuyến nghị WSL 2, Linux containers) |
| Git (kiểm tra bằng `git --version`; nếu thiếu, cài Command Line Tools với `xcode-select --install`) | [Git for Windows](https://git-scm.com/download/win) |
| Terminal | PowerShell (không phải Command Prompt) |
| [Ollama cho Mac](https://ollama.com/download/mac) — tùy chọn | [Ollama cho Windows](https://ollama.com/download/windows) — tùy chọn |

Windows: nếu chưa có WSL 2, kiểm tra `wsl --status`, làm theo [hướng dẫn WSL 2 của Docker](https://docs.docker.com/desktop/features/wsl/); nếu cần, mở PowerShell quyền Administrator chạy `wsl --install` rồi khởi động lại máy, hoặc `wsl --update` khi WSL đã có. Bật virtualization theo hướng dẫn Docker nếu chưa bật. Mở Docker Desktop và bảo đảm đang dùng Linux containers.

Mac Apple Silicon: MailHog hiện dùng image linux/amd64, cần Docker Desktop hỗ trợ emulation x86; nếu không chạy, kiểm tra cấu hình emulation của Docker Desktop. Không cần tự tải một image MailHog khác.

Cả hai: mở Docker Desktop, kiểm tra:

```bash
git --version
docker --version
docker compose version
docker info
```

Nếu Docker báo không kết nối được engine, mở Docker Desktop và kiểm tra engine trước. Cần Internet để tải image/dependencies và model AI nếu sử dụng. Không cần cài Python/Node.js/SQLite trên host.

## 2. Tải code đúng branch và tạo .env

**Lần đầu** (chọn thư mục lưu dự án trong Terminal/PowerShell; các lệnh sau giống nhau):

```bash
git clone --branch feat/week1-auth-calendar-monitoring --single-branch https://github.com/vinhdu1233-tech/hcmus-admission-assistant.git
cd hcmus-admission-assistant
git branch --show-current
git log -1 --oneline
```

Branch sản phẩm đang ở [PR #14](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/pull/14), chưa merge vào main tại thời điểm viết tài liệu. Nếu GitHub yêu cầu quyền truy cập, đăng nhập bằng tài khoản đã được cấp quyền. Không gửi token hoặc mật khẩu lên nhóm.

**Đã có repo:** không clone thêm và không xóa thư mục cũ. Mở Terminal tại thư mục chứa Dockerfile. Kiểm tra `git status`; giữ lại công việc đang làm (commit/stash có chủ đích) trước khi đổi branch. Sau đó:

```bash
git fetch origin feat/week1-auth-calendar-monitoring
git switch feat/week1-auth-calendar-monitoring
git pull --ff-only
git log -1 --oneline
```

Nếu clone cũ chỉ theo dõi main và chưa có local branch, dùng `git switch -c feat/week1-auth-calendar-monitoring FETCH_HEAD` ngay sau lệnh fetch, rồi `git branch --set-upstream-to=origin/feat/week1-auth-calendar-monitoring` nếu remote-tracking ref đã tồn tại. Nếu không tồn tại, dùng `git fetch origin feat/week1-auth-calendar-monitoring:refs/remotes/origin/feat/week1-auth-calendar-monitoring` trước khi đặt upstream. Không dùng reset --hard để chữa lỗi pull.

**Tạo .env từ mẫu, chỉ khi chưa có:**

macOS:
```bash
test -f .env || cp .env.example .env
```

Windows PowerShell:
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Không ghi đè .env cũ. Trong môi trường MailHog, để SMTP_USERNAME và SMTP_PASSWORD trống; bỏ cấu hình PUBLIC_ORIGIN production cũ hoặc dùng đúng `http://localhost:8080`. Để các khóa OTP/VAPID trống cho cơ chế bootstrap local tự tạo và lưu trong volume; không đặt API key thật nếu không cần. Docker mặc định lấy AI_PROVIDER từ DOCKER_AI_PROVIDER (mặc định none), không phải giá trị AI_PROVIDER=ollama trong .env.example.

## 3. Chạy website bằng Docker (khuyến nghị kiểm tra trước khi bật AI)

Các lệnh Docker sau đều chạy được trong Terminal macOS và PowerShell Windows từ thư mục gốc repo. Copy từng dòng, không copy dấu nhắc terminal.

```bash
docker compose -f compose.product.yml up -d --build
docker compose -f compose.product.yml ps
```

Compose tạo hai dịch vụ:

| Service | Chức năng | Port |
| --- | --- | --- |
| guide | Node.js, FastAPI, SQLite, worker | localhost:8080 |
| mailhog | Email OTP thử nghiệm | localhost:8025 (web), 1025 (SMTP nội bộ) |

FastAPI port 8000 chỉ dùng trong guide; không cần mở port ra host. Khi guide đã healthy, mở:

| Trang | URL |
| --- | --- |
| Homepage | http://localhost:8080/ |
| Tài khoản | http://localhost:8080/portal.html#account |
| Calendar / Thông báo | http://localhost:8080/portal.html#calendar |
| Admin Dashboard (cần Admin) | http://localhost:8080/portal.html#dashboard |
| MailHog | http://localhost:8025/ |
| Version | http://localhost:8080/api/config |

Dùng nhất quán hostname localhost:8080 để tránh nhầm cookie với 127.0.0.1.

Kiểm tra version bằng trình duyệt hoặc Terminal (Windows dùng curl.exe thay curl):

```json
{"mode":"api","version":"1.1.1","release":"workspace-r3"}
```

Đây là giá trị của đợt sửa bug workspace-r3; phiên bản tương lai có thể thay đổi. Nếu hiện 1.0.0 không có release, xem mục 8.

## 4. Chạy AI với Ollama (tùy chọn)

Chọn **một** cấu hình: A (native, khuyến nghị cho Mac và có thể dùng trên Windows), B (Ollama trong Docker), hoặc chế độ mặc định không AI ở mục 3. Không chạy cả hai overlay AI cùng lúc. AI hiện tập trung F2; F1 ưu tiên dữ liệu SQL đã xác minh.

### A. Ollama native + Docker website

1. Cài và mở ứng dụng Ollama trên hệ điều hành tương ứng. Mở Terminal / PowerShell trên máy thật.
2. Kiểm tra và tải model local (cần vài GB dung lượng):

```bash
ollama --version
ollama pull qwen3:4b
ollama list
```

macOS:
```bash
curl http://127.0.0.1:11434/api/tags
```

Windows PowerShell:
```powershell
curl.exe http://127.0.0.1:11434/api/tags
```

3. Nếu trước đó chạy Ollama trong Docker, dừng đúng stack containerized trước bằng `docker compose -f compose.product.yml -f compose.ollama.yml down`. Không thêm -v. Sau đó chạy:

```bash
docker compose -f compose.product.yml -f compose.ollama-native.yml up -d --build --force-recreate --remove-orphans
docker compose -f compose.product.yml -f compose.ollama-native.yml ps
docker compose -f compose.product.yml -f compose.ollama-native.yml exec guide printenv AI_PROVIDER
docker compose -f compose.product.yml -f compose.ollama-native.yml exec guide python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags',timeout=5).read().decode())"
```

Kết quả provider là ollama, danh sách model có qwen3:4b. Docker Desktop dùng [host.docker.internal](https://docs.docker.com/desktop/features/networking/networking-how-tos/) để truy cập host. Kết nối native còn phụ thuộc mạng, firewall, Ollama listener và phần cứng của từng máy; phải xác nhận bằng lệnh trên, đặc biệt Windows chưa được nhóm kiểm thử trực tiếp trong lần cập nhật tài liệu này. Không tự mở API Ollama ra Internet hoặc tắt firewall để chữa lỗi. Nếu không kết nối được, dùng B hoặc chế độ không AI.

4. Đăng nhập Student, hỏi "Em thích lập trình và toán học, nên chọn ngành gì tại HCMUS năm 2026?". Trong lúc website xử lý, chạy `ollama ps` trên host để xem model có được nạp và CPU/GPU. Đừng coi API MODE là bằng chứng Ollama được gọi. Lần đầu load model có thể chậm.

### B. Ollama chạy hoàn toàn trong Docker

Nếu không muốn cài Ollama trên host, có thể dùng overlay containerized. Nếu đang chạy A, dừng A trước với `docker compose -f compose.product.yml -f compose.ollama-native.yml down`.

```bash
docker compose -f compose.product.yml -f compose.ollama.yml up -d --build --force-recreate --remove-orphans
docker compose -f compose.product.yml -f compose.ollama.yml exec ollama ollama pull qwen3:4b
docker compose -f compose.product.yml -f compose.ollama.yml exec ollama ollama list
docker compose -f compose.product.yml -f compose.ollama.yml exec guide python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:11434/api/tags',timeout=5).read().decode())"
```

Ollama chia sẻ network namespace của guide, không publish port 11434. Model lưu trong volume ollama_models. Compose hiện không cấu hình GPU passthrough; tốc độ có thể thấp hơn native. Tùy chọn này không nằm trong Docker smoke test mặc định.

### C. Quay về retrieval không AI

Dùng `down` với đúng overlay đang chạy, sau đó `docker compose -f compose.product.yml up -d --build --force-recreate --remove-orphans`. Để DOCKER_AI_PROVIDER=none (hoặc không khai báo). Không xóa volume.

## 5. Tạo tài khoản và kiểm thử nhanh

Các ví dụ bên dưới dùng base Compose. Nếu chạy native, thay tiền tố `docker compose -f compose.product.yml` bằng `docker compose -f compose.product.yml -f compose.ollama-native.yml`; nếu chạy Ollama container thì thêm `-f compose.ollama.yml` thay thế. Luôn dùng đúng stack và project directory ban đầu.

### Admin (chỉ tạo một lần cho mỗi database local)

```bash
docker compose -f compose.product.yml exec guide python -m scripts.create_product_admin --email admin@example.test --username admin
```

Nhập mật khẩu tự chọn hai lần; Terminal không hiện ký tự là bình thường. Mật khẩu ít nhất 7 ký tự, có chữ hoa, số, ký tự đặc biệt, không có khoảng trắng, tối đa 72 byte UTF-8. Không có mật khẩu Admin dùng chung trong repo. Tạo tài khoản mới không tự ghi đè tài khoản đã tồn tại. Nếu quên mật khẩu, sử dụng chức năng đặt lại mật khẩu bằng OTP với email Admin đã tạo; nếu bị khóa, đổi mật khẩu không tự bỏ khóa.

### Student

1. Mở trang Tài khoản, chọn Đăng ký, nhập username/email thử nghiệm.
2. Gửi OTP và mở MailHog port 8025, lấy mã 6 chữ số (hết hạn sau 10 phút).
3. Xác minh, hoàn thành đăng ký, đăng nhập.
4. Dùng hai browser profiles khác nhau cho Student và Admin khi kiểm thử đồng thời. Sau đó thử đổi hai tài khoản Student trong cùng trình duyệt để kiểm tra không lẫn dữ liệu.

MailHog chỉ nhận thư local, không gửi email thật ra ngoài. Không dùng dữ liệu học sinh thật hoặc chia sẻ OTP/password hash.

### Checklist demo (kết quả mong đợi, phải tự xác nhận)

- Guest mở Chat: yêu cầu đăng nhập; sau đăng nhập trở về Homepage.
- F1: hỏi "Ngành nào xét A01 năm 2026?" và kiểm tra nguồn; hỏi năm chưa có dữ liệu để kiểm tra không bịa.
- F2: hỏi theo sở thích, kiểm tra Ollama nếu bật; mở lại lịch sử trò chuyện và thử retrieval khi Ollama không hoạt động.
- F3: đánh dấu Checklist, đợi báo đã lưu, reload và thử tài khoản khác; liên kết lịch; kiểm tra Month/Week/Day/Agenda, tìm kiếm và +n mốc.
- Admin: vào Dashboard, kiểm tra sáu khu vực; công bố sự kiện TEST (chỉ trong môi trường test riêng) và kiểm tra Student nhận tin trong hộp thư. Theo dõi phương thức để nhận đề xuất lịch cá nhân, chấp nhận/để sau/từ chối; kiểm tra lời nhắc.
- Restart Docker và xác nhận dữ liệu theo tài khoản được giữ. Browser regression trước đây còn lỗi tại luồng logout; ghi lại nếu gặp, không tuyên bố đã PASS trước khi chạy.

### Web Push

Hộp thư trong web không cần quyền hệ thống. Banner macOS/Windows cần bật thông báo trong website, trình duyệt và hệ điều hành. Dùng Chrome thường (không incognito) để thử localhost. Nếu lỡ từ chối, vào site settings / notifications đổi quyền Allow, reload và bật lại trên website. Đối với cập nhật lịch, tin chung trong app khác với đề xuất cá nhân/Web Push (cần theo dõi phương thức hoặc có kế hoạch liên quan). Thử sự kiện cá nhân vài phút tới, chọn nhắc đúng thời điểm, giữ Docker và trình duyệt hoạt động. Ghi nhận banner thật nếu nhận được, không coi inbox là bằng chứng Web Push đã gửi thành công.

## 6. DBeaver — xem database (tùy chọn)

Hai SQLite database nằm trong guide container: `/data/admissions.sqlite3` (dữ liệu tuyển sinh), `/data/product.sqlite3` (tài khoản, lịch, chat, checklist...). Dùng SQLite online backup để lấy bản sao nhất quán thay vì copy trực tiếp file đang ghi WAL.

```bash
docker compose -f compose.product.yml exec -T guide python -c "import sqlite3; s=sqlite3.connect('/data/product.sqlite3'); d=sqlite3.connect('/tmp/product-inspect.sqlite3'); s.backup(d); d.close(); s.close()"
docker compose -f compose.product.yml cp guide:/tmp/product-inspect.sqlite3 ./product-inspect.sqlite3
docker compose -f compose.product.yml exec guide rm -f /tmp/product-inspect.sqlite3
```

Mở DBeaver → New Database Connection → SQLite → chọn product-inspect.sqlite3 → Test Connection → Finish. Xem bảng users, chat_threads, chat_turns, checklist_progress, events. Bản sao không phải database live; xuất lại để xem cập nhật. Không commit hoặc chia sẻ snapshot. Mật khẩu lưu bcrypt hash, không phải plaintext.

## 7. Chạy lại, cập nhật và tắt dự án

**Nếu không đổi code**, mở Docker Desktop (và Ollama native nếu dùng A), cd vào đúng thư mục dự án rồi dùng lệnh up với đúng cấu hình:

```bash
docker compose -f compose.product.yml up -d
```

**Khi có code mới:**
```bash
git status
git pull --ff-only
docker compose -f compose.product.yml up -d --build --force-recreate --remove-orphans
```

**Tắt / xem log / restart:**
```bash
docker compose -f compose.product.yml stop
docker compose -f compose.product.yml logs --tail 100 guide
docker compose -f compose.product.yml logs -f guide
docker compose -f compose.product.yml restart guide
```

Ctrl+C chỉ thoát xem log. `down` xóa container/network nhưng giữ named volume; `down -v` xóa dữ liệu, **không dùng** nếu muốn giữ tài khoản, checklist, chat và khóa local. Cùng thư mục/project name để dùng đúng volume. Mỗi thành viên có dữ liệu local riêng, Git không đồng bộ database.

## 8. Troubleshooting

| Hiện tượng | Kiểm tra / xử lý |
| --- | --- |
| cd: no such file | Đang ở sai thư mục; dùng pwd (Mac), Get-Location (PowerShell), ls hoặc Get-ChildItem để kiểm tra. Có thể kéo thư mục vào Terminal hoặc mở PowerShell tại thư mục repo. |
| Docker daemon unavailable | Mở Docker Desktop; trên Windows kiểm tra WSL 2 / Linux containers. |
| .env not found | Tạo file .env ở thư mục gốc theo mục 2; chú ý Windows không đặt tên .env.txt. |
| Port 8080 hoặc 8025 đã dùng | Chạy docker ps --filter publish=8080 (hoặc 8025) và docker compose ls; chỉ dừng project/container đã xác định là bản cũ của mình. Không dừng dịch vụ không liên quan. |
| MailHog không vào được | docker compose -f compose.product.yml ps; docker compose -f compose.product.yml logs --tail 50 mailhog; khởi động lại stack đúng. |
| OTP không đến | Kiểm tra MailHog, guide logs, email thử nghiệm, SMTP_USERNAME/PASSWORD trống; không spam gửi mã (cooldown 60 giây). SMTP nội bộ là mailhog:1025. |
| API/config vẫn 1.0.0 | Kiểm tra repo/branch, source và container bằng các lệnh bên dưới; rebuild. |
| AI chậm hoặc không hiểu | Kiểm tra AI_PROVIDER và model endpoint; F1 chạy SQL và nhiều intent chưa gọi AI. Lần đầu load model có thể chậm. |
| Web Push bị từ chối | Bật lại quyền site trong Chrome/Safari và OS; nhấn Bật thông báo trên web. |
| Dashboard cũ / dữ liệu sai | Xác nhận release, reload cứng, kiểm tra đúng tài khoản và báo lỗi kèm bước tái hiện. Không xóa DB để che lỗi. |

Kiểm tra bản chạy:

```bash
git branch --show-current
git log -1 --oneline
docker ps --filter publish=8080
docker compose ls
docker compose -f compose.product.yml exec guide grep -n workspace-r3 /app/ui/server.mjs
```

Nếu đã pull đúng nhưng container cũ, dùng đúng overlay nếu có:

```bash
docker compose -f compose.product.yml down --remove-orphans
docker compose -f compose.product.yml build --no-cache
docker compose -f compose.product.yml up -d --force-recreate --remove-orphans
```

Chỉ thực hiện build --no-cache khi thực sự cần chẩn đoán; kiểm tra lỗi build trước khi chạy tiếp. Mở /api/config, tải lại trang bằng Cmd+Shift+R (Chrome Mac), Option+Cmd+R (Safari), Ctrl+Shift+R (Chrome Windows).

## 9. Giới hạn và báo cáo lỗi cho nhóm

- Local Compose chỉ bind loopback. Điện thoại không truy cập localhost của máy tính. Không public MailHog, Ollama API hay database; triển khai production cần HTTPS, Secure cookies, SMTP thật, VAPID ổn định, worker chạy liên tục và kiểm tra bảo mật riêng.
- Trạng thái tại baseline f6c299af: [Docker smoke PASS](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/actions/runs/45990037211), [MVP checks PASS](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/actions/runs/45990036655), [Product integration còn FAIL](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/actions/runs/45990036706) ở browser regression. Các kết quả này không phải kiểm thử native Windows/macOS. Bản nâng cấp AI 500 cases chưa thực hiện.
- Khi báo lỗi, gửi hệ điều hành + chip/CPU, commit (git log -1 --oneline), /api/config, compose ps, đoạn log lỗi đã che thông tin nhạy cảm, bước tái hiện, expected/actual. Không gửi .env, API key, OTP, database hoặc dữ liệu cá nhân.

Tài liệu tham khảo chính thức: [Docker macOS](https://docs.docker.com/desktop/setup/install/mac-install/) · [Docker Windows](https://docs.docker.com/desktop/setup/install/windows-install/) · [WSL 2](https://docs.docker.com/desktop/features/wsl/) · [Ollama downloads](https://ollama.com/download).
