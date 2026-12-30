# DPDP Shield

DPDP Shield is a proxy between Indian apps and LLMs that masks Aadhaar, PAN, phone, UPI ID, bank details and email in messy Hinglish messages before they reach the model, then restores them only for the owning user.

DPDP-aligned portfolio project with a synthetic bank-support-bot demo. It is not legal advice and does not make an app compliant.

## Architecture

```text
App / frontend
    |
    | POST /api/chat {userId, message, purpose, consentRef}
    v
FastAPI route (deps -> registry)
    |
    v
[1] authenticate API key
    |
    v
[2] check purpose + consent ----- missing -----> block (LLM not called)
    |
    v
[3] detect PII (Aadhaar, PAN, phone, UPI, email, bank, IFSC)
    |
    v
[4] tokenize: real values -> in-memory token map (discarded after request)
    |
    v
[5] masked text -> LLM (Groq openai/gpt-oss-20b or FakeLLM)
    |
    v
[6] restore tokens using in-memory map
    |
    v
[7] audit log (Postgres, masked text only)
    |
    v
reply returned to the app

Separate path:
POST /api/users/signup {email}    -> create internal user + API key
POST /api/users/signin {email}    -> look up user, generate new API key
GET /api/users/me                  -> current user info (API key required)
```

API surface (all endpoints except `/health` and `/users/signup`/`/users/signin` require `Authorization: Bearer <key>`):

- `POST /api/users/signup` — public; create user with email, returns `{userId, email, apiKey}` (raw key shown once)
- `POST /api/users/signin` — public; look up user by email, revoke old keys, returns `{userId, email, apiKey}` (raw key shown once)
- `GET /api/users/me` — valid key; returns `{userId, email}`
- `POST /api/chat` — valid key; run the pipeline and return `{reply, decision, tokensCount}`
- `GET /api/audit?userId=...` — valid key; masked audit entries for one end customer in the key's scope
- `GET /health` — public health check

API keys are generated with `secrets.token_urlsafe(32)`, stored as SHA-256 hashes in Postgres, and scoped by a unique UUID `api_key_id`. The key `name` is a non-unique label; the UUID is the data boundary. Audit rows carry `api_key_id`, so one key cannot read or audit another key's users. Vault storage has been removed -- token mapping is in-memory per request.

Manage keys with the CLI:

```bash
cd backend
uv run python -m dpdp_shield.cli create-key --user-id <user-uuid> support-app
# prints apiKeyId and raw apiKey once — copy it

uv run python -m dpdp_shield.cli revoke-key <apiKeyId>
```

Storage/adapters: Postgres (Docker Compose + Alembic migrations) with Fernet for the encrypted vault and a Postgres audit log, and Groq or `FakeLLM` for the model. Frontend: React, Vite, TypeScript, Tailwind.

## Eval table (Before -> After)

All figures below come from saved reports. Before is the Microsoft Presidio baseline; after is DPDP Shield.

### Dev set (200 messages)

| PII type | Recall before (Presidio) | Recall after (Shield) | Precision before (Presidio) | Precision after (Shield) | F1 after (Shield) |
|----------|--------------------------|-----------------------|-----------------------------|--------------------------|-------------------|
| aadhaar | 0.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| bank | 0.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| email | 0.9643 | 1.0 | 1.0 | 1.0 | 1.0 |
| pan | 0.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| phone | 1.0 | 1.0 | 0.5294 | 1.0 | 1.0 |
| upi | 0.0 | 1.0 | 0.0 | 1.0 | 1.0 |

Presidio only natively covers `phone` and `email`; the other types show 0 recall because Presidio does not detect them.

### Held-out set (100 messages)

The saved held-out report contains Shield scores only (no baseline).

| PII type | TP | FP | FN | Recall | Precision | F1 |
|----------|---:|---:|---:|-------:|----------:|---:|
| aadhaar | 30 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| bank | 40 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| email | 28 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| pan | 28 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| phone | 27 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| upi | 31 | 0 | 0 | 1.0 | 1.0 | 1.0 |

All 184 labelled spans in the held-out set were detected with zero misses and no false positives on traps (order IDs, UTR numbers, amounts). The held-out set is run once and never used for tuning.

## Decisions + next steps

Decisions:

- Use rule-based detectors with checksums and Hinglish normalization (Devanagari digits, whitespace, lowercase) plus an original-position map instead of a trained NER model.
- Fail closed: missing purpose/consent or detector/tokenizer errors block the request before the LLM is called.
- Keep raw PII only in per-request in-memory token maps; send tokens to the LLM and write only masked text to the audit log. No persistent vault -- end customers manage their own data.
- Keep adapters behind domain ports, built only through `registry.py` and injected into routes with FastAPI `Depends`. Store adapters share a request-scoped SQLAlchemy session yielded from `core/database.py`.
- API key authentication uses SHA-256 hashes with a unique index; revocation sets `revoked_at` and is immediate.

Three things to improve next:

1. Add trained NER for names, addresses and other unstructured PII.
2. Make detection conversation-aware so values split across multiple messages are masked.
3. Add production controls: Postgres storage, host-provided auth/consent integration, and latency/cost tuning with caching.

## Cost + Speed (Rs. per 1,000 runs)

Measured on the dev set with synthetic messages only; saved in `backend/reports/benchmark_report.json` (git-ignored).

| Metric | Value |
|--------|-------|
| Local pipeline (200 dev messages, FakeLLM) | mean 2.123 ms, p50 1.603 ms, p95 3.505 ms, p99 17.069 ms |
| Groq call (10 successful sample calls out of 20 attempts) | mean 945.368 ms, p50 534.168 ms, p95 4829.478 ms |
| Average tokens per run | 82.0 input + 192.0 output |
| Groq cost per 1,000 runs | $0.0831 (Rs. 7.7205) |

Groq list price checked on 27 Dec 2026: $0.17 per million input tokens and $0.36 per million output tokens for `openai/gpt-oss-20b`; USD/INR = 92.951312 on the same date. The 20-call sample hit HTTP 429 rate limits on 10 attempts, so token and latency figures above use the 10 successful calls. Excludes hosting and other infrastructure costs.

## Limits (what it must never do)

Hard limits:

- Never send raw PII to the LLM, logs, errors or audit log; real values belong only in per-request in-memory maps.
- Never call the LLM when purpose or consent reference is missing, or when detection/tokenization fails.
- Never restore a token across requests (in-memory map is discarded).
- Never use real people's data; this project is synthetic-data only.
- Never open, print or tune against the held-out set.
- Never claim legal compliance; this project is **DPDP-aligned** only.

Out of scope for v1: names and addresses, trained NER, login, Redis, Kubernetes, streaming.

## Run locally

Backend (Python, uv):

```bash
docker compose up -d db
cd backend
cp .env.example .env   # set VAULT_ENCRYPTION_KEY and LLM_PROVIDER (fake or groq)
uv sync
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run python -m dpdp_shield.cli create-key --user-id <user-uuid> support-app
uv run uvicorn dpdp_shield.api.app:app --reload
```

Frontend (React, Vite, pnpm):

```bash
cd frontend
cp .env.example .env   # VITE_API_URL=http://localhost:8000
pnpm install
pnpm dev
pnpm build
pnpm lint
```

The held-out set is not part of normal development runs; run it only when explicitly requested.

## Project layout

```text
backend/
  src/dpdp_shield/
    core/            config.py, database.py, normalizer.py
    domain/          models.py, ports/
    services/        pipeline.py, tokenizer.py, erasure.py, auth.py, user.py
    adapters/        detectors/, llm/, stores/ (models/, vault.py, audit.py, api_keys.py, users.py)
    evals/           run.py, metrics.py, presidio.py
    api/             app.py, deps.py, schemas.py, routes/
    cli.py           CLI for creating and revoking hashed API keys
    registry.py      builds adapters from settings and the DB session
  migrations/        Alembic migrations (alembic.ini at backend root)
  data/              dev/, heldout/
  reports/           saved reports (git-ignored)
  tests/
frontend/src/        App.tsx, api.ts, main.tsx, index.css
```
