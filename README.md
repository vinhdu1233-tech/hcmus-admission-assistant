# HCMUS Guide — Admission & Study Assistant

CSC10014 Computational Thinking | Team 05 | University of Science, VNU-HCM

HCMUS Guide is a student project that helps applicants find verified admissions information, explore academic majors and prepare their application plans. It is not the official HCMUS admissions portal.

## 1. Run the website

Install Git and Docker Desktop. Start Docker Desktop (use Linux containers on Windows). Open Terminal (macOS) or PowerShell (Windows).

Download this branch, or extract the submitted source folder and open a terminal inside it:

```bash
git clone --branch submission/final --single-branch https://github.com/vinhdu1233-tech/hcmus-admission-assistant.git
cd hcmus-admission-assistant
```

Create the local configuration only if it does not already exist.

macOS:

```bash
test -f .env || cp .env.example .env
```

Windows PowerShell:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Start the website:

```bash
docker compose -f compose.product.yml up -d --build
docker compose -f compose.product.yml ps
```

| Page | Address |
| --- | --- |
| Website | http://localhost:8080/ |
| Account | http://localhost:8080/portal.html#account |
| Calendar | http://localhost:8080/portal.html#calendar |
| Admin dashboard | http://localhost:8080/portal.html#dashboard |
| Test email inbox (OTP) | http://localhost:8025/ |
| Application version | http://localhost:8080/api/config |

### Demo accounts

Register a Student account using a test email, such as studentdemo@example.test. Read the confirmation code in the local email inbox and choose a password.

Create an Admin account once on each new local database:

```bash
docker compose -f compose.product.yml exec guide python -m scripts.create_product_admin --email admin@example.test --username admin
```

Enter your own password twice (at least 7 characters, including an uppercase letter, a digit and a special character; no spaces). There is no shared default password.

### Optional local AI

Install and start Ollama, then run:

```bash
ollama pull qwen3:4b
ollama pull bge-m3
docker compose -f compose.product.yml -f compose.ollama-native.yml up -d --build --force-recreate
```

To enable search by meaning, set AI_EMBEDDINGS=1 in .env before running the last command. The default Docker setup works without Ollama. Use the same Compose files when stopping or restarting a stack.

## 2. Main features

| Feature | What to try |
| --- | --- |
| F1 — Verified Admissions Lookup | Ask which programs accept A01 in 2026. Open the cited source. |
| F2 — Major Exploration | Ask for majors related to programming and mathematics, then ask about a suggested major. |
| F3 — Smart Admissions Planning | Complete checklist items, create a calendar event, reload and check saved progress. |
| Admin | Review official-source changes and proposed deadlines in a separate test account. |

Admissions lookup uses the curated 2026 dataset. Checklist configurations cover 2025 and 2026. Official deadline changes require Admin review; changes to a student's personal plan require the student's acceptance.

## 3. Implementation

The browser communicates with Node.js and FastAPI. SQLite stores admissions information and account-specific data. A background worker checks sources and sends reminders. F2 uses keyword ranking, optional search by meaning and optional AI explanations. If AI is unavailable, the system can use database results instead.

| Folder | Contents |
| --- | --- |
| [src/](src/) | Python backend, authentication, conversation, F1–F3 and database |
| [ui/](ui/) | Website interface and Node.js server |
| [data/](data/) | Curated admissions records and program profiles |
| [scripts/](scripts/) | Startup, Admin creation and evaluation tools |
| [tests/](tests/) | Automated tests and test cases |
| [docs/](docs/) | Design, setup and development records |
| [.github/workflows/](.github/workflows/) | Automated checks |

## 4. Testing and evidence

The application code, data, scripts and automated tests in this submission branch are unchanged from the B9 tested commit [5df481b](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/commit/5df481b136892e7c7f21ed6cbe9cf8660eaa213a). This branch organizes documentation for review; it does not represent an additional test run.

The submitted report and the 05_Testing_and_Evaluation folder contain quality targets, test results, screenshots, performance measurements and bug-fix records. Refer to the recorded version and test scope for each result.

To run automated tests independently, use an isolated local development environment with Python 3.13 and Node.js 22. Install the dependencies in requirements-backend-dev.txt, set AI_PROVIDER=none and AI_EMBEDDINGS=0, then run:

```bash
python -m pytest -q tests
node --test tests/*.mjs
```

The separate MailHog integration test requires a running test SMTP service and its documented environment settings. Live AI and browser checks require the corresponding services. Do not use real student data.

## 5. Other documentation

- [Detailed local setup](docs/DOCKER_LOCAL.md) — earlier development guide; use the branch and quick-start steps above for this submission.
- [Original design records](docs/design/) and [project brief](docs/brief/).
- [Earlier development guides](docs/history/) — database/router, retrieval, conversations and initial MVP.
- Official admissions source: https://tuyensinh.hcmus.edu.vn/

Stop the default stack with `docker compose -f compose.product.yml stop`. Do not use `down -v` unless you intend to remove local data. Accounts created on one computer are not automatically shared with another. Keep local secrets, test email, AI services and databases private.
