# Local installation guide

HCMUS Guide · Team 05 · CSC10014

## 1. Install and start Docker Desktop

- macOS: https://docs.docker.com/desktop/setup/install/mac-install/
- Windows: https://docs.docker.com/desktop/setup/install/windows-install/ (WSL 2, Linux containers)
- Install Git if cloning from GitHub. If the submitted source folder is already downloaded, open that folder instead.

Check that Docker is running with `docker compose version` and `docker info`. Internet is needed for the first image build and optional model downloads.

## 2. Open the source folder

```bash
git clone --branch release/final-submission --single-branch https://github.com/vinhdu1233-tech/hcmus-admission-assistant.git
cd hcmus-admission-assistant
```

Create .env only if missing. macOS:

```bash
test -f .env || cp .env.example .env
```

Windows PowerShell:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

For local use, leave SMTP_USERNAME and SMTP_PASSWORD empty. The local bootstrap creates persistent development OTP and Web Push keys if not configured. Keep .env private.

## 3. Start the website

```bash
docker compose -f compose.product.yml up -d --build
docker compose -f compose.product.yml ps
```

Wait until guide is healthy. Open http://localhost:8080/. MailHog is at http://localhost:8025/. Version information: http://localhost:8080/api/config.

## 4. Create test accounts

Admin (once for each local database):

```bash
docker compose -f compose.product.yml exec guide python -m scripts.create_product_admin --email admin@example.test --username admin
```

Choose a password with at least 7 characters, an uppercase letter, a number and a special character, no spaces, and at most 72 UTF-8 bytes. Enter it twice. Sign in at http://localhost:8080/portal.html#account. Admin dashboard: http://localhost:8080/portal.html#dashboard. There is no shared default password. If the account already exists, use the existing password or the website's OTP password reset.

Student: open the account page and register using a test email such as studentdemo@example.test. Open MailHog, copy the verification code, complete registration and log in. Use separate browser profiles for simultaneous student and administrator tests.

## 5. Optional local AI

Install and start Ollama on the host (https://ollama.com/download). Run:

```bash
ollama pull qwen3:4b
ollama pull bge-m3
```

macOS:

```bash
AI_EMBEDDINGS=1 docker compose -f compose.product.yml -f compose.ollama-native.yml up -d --force-recreate guide
```

Windows PowerShell:

```powershell
$env:AI_EMBEDDINGS="1"
docker compose -f compose.product.yml -f compose.ollama-native.yml up -d --force-recreate guide
```

Use `ollama ps` during a recommendation request to check model activity. The first request may be slower. The website works in its default retrieval mode without Ollama. To return to default mode, stop the native stack without deleting volumes, then recreate the base stack:

```bash
docker compose -f compose.product.yml -f compose.ollama-native.yml down
docker compose -f compose.product.yml up -d --force-recreate
```

## 6. Quick product check

- F1: ask which programs accept A01 in 2026; check the source link.
- F2: ask for programs related to programming and mathematics, then ask a follow-up.
- F3: mark checklist tasks, refresh the page, create a personal event and check that data stays saved.
- Admin: open the dashboard and review account management and deadline verification.
- Web Push is optional and requires browser and operating-system notification permission.

## 7. Stop or troubleshoot

```bash
docker compose -f compose.product.yml stop
docker compose -f compose.product.yml logs --tail 100 guide
```

Use the same Compose files as when starting the website. Do not use down -v; it deletes the local database volume. If a port is occupied, identify the existing service before stopping anything. On Apple Silicon, MailHog uses an amd64 image and requires Docker's emulation support.

Each computer has its own local database and accounts. This setup is for local coursework testing only. Do not expose MailHog, Ollama or the database publicly. Do not share real passwords, OTPs or .env files.

[Earlier detailed technical notes](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/blob/5df481b136892e7c7f21ed6cbe9cf8660eaa213a/docs/DOCKER_LOCAL.md) are retained for historical reference.
