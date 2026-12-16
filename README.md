# HCMUS Guide — Admission & Study Assistant

Team 05 · CSC10014 Computational Thinking · Final coursework submission

This is a student project, not the official HCMUS admissions website.

**Start here:** this branch contains the B9 product code. The tested application baseline is `5df481b136892e7c7f21ed6cbe9cf8660eaa213a`. The submission branch removes old setup notes and provides one clear entry point. The independent website acceptance results are recorded separately in the team's submitted testing evidence.

## Run the website (macOS or Windows)

Install Git and Docker Desktop. Start Docker Desktop (Windows: Linux containers / WSL 2).

```bash
git clone --branch release/final-submission --single-branch https://github.com/vinhdu1233-tech/hcmus-admission-assistant.git
cd hcmus-admission-assistant
```

Create the local configuration only if it does not already exist:

macOS: `test -f .env || cp .env.example .env`

Windows PowerShell: `if (-not (Test-Path .env)) { Copy-Item .env.example .env }`

```bash
docker compose -f compose.product.yml up -d --build
docker compose -f compose.product.yml ps
```

- Website: http://localhost:8080/
- Account: http://localhost:8080/portal.html#account
- Test email (OTP): http://localhost:8025/
- Version: http://localhost:8080/api/config

Create an administrator in the local database:

```bash
docker compose -f compose.product.yml exec guide python -m scripts.create_product_admin --email admin@example.test --username admin
```

Choose a password and enter it twice. There is no shared default password. Register a separate student account on the website using MailHog for the verification code.

For optional local AI, account setup and troubleshooting, see [Local installation guide](docs/DOCKER_LOCAL.md).

## Features

| Feature | What the website does |
|---|---|
| F1 — Verified Admissions Lookup | Searches the curated 2026 admissions data and returns official source links. |
| F2 — Major Exploration | Finds relevant majors from interests and stated conditions; optional local AI explains retrieved programs. |
| F3 — Smart Admissions Planning | Saves checklist progress, calendar events and reminders per account. Verified deadline changes require administrator review, and personal updates require student acceptance. |

## Source code

| Folder or file | Purpose |
|---|---|
| `ui/` | Website and Node.js server |
| `src/` | FastAPI, admissions lookup, recommendations, accounts and planning |
| `data/curated/` | Admissions data and program profiles |
| `scripts/` | Startup, admin setup and evaluation tools |
| `tests/` | Automated test cases |
| `docs/` | Installation and design documentation |
| `compose.product.yml`, `Dockerfile` | Local Docker setup |

The website uses Node.js, FastAPI, two SQLite databases, a background worker and optional Ollama. Account data stays in a local Docker volume. The default setup runs without a paid AI API.

## Testing

See the submitted report and B1–B9 evidence folder for test cases, results, screenshots and performance measurements. The B9 baseline recorded 644 Python tests passed (1 skipped), 12 JavaScript tests passed and 3,686/3,686 measured HTTP requests meeting the checks for those workloads. These results describe the recorded test runs, not every possible user action or the maximum system capacity.

To run automated tests locally with Python 3.13 and Node.js 22, install `requirements-backend-dev.txt` in a virtual environment. Set `AI_PROVIDER=none` and `AI_EMBEDDINGS=0`, then run `python -m pytest -q tests` and `node --test tests/*.mjs`. The live MailHog integration test requires the local SMTP service and its test configuration.

## Scope and references

- Official source: https://tuyensinh.hcmus.edu.vn/
- Admissions lookup: curated 2026 data; checklist configurations: 2025 and 2026.
- AI explanations use retrieved program information. Missing or unsupported information is not treated as verified.
- Earlier development notes and setup files remain available in the [original B9 source snapshot](https://github.com/vinhdu1233-tech/hcmus-admission-assistant/tree/5df481b136892e7c7f21ed6cbe9cf8660eaa213a).
