# DPDP Shield

DPDP Shield is a proxy between Indian apps and LLMs that masks Aadhaar, PAN, phone, UPI ID, bank details and email in messy Hinglish messages before they reach the model, then restores them in the reply using a per-request in-memory map.

**End user vs user:** an "end user" is the person whose data is in the message (the company's customer). A "user" in the database is a platform developer/company that owns API keys. Every chat call names the end user; there is no anonymous or mask-only mode.

DPDP-aligned portfolio project with a synthetic bank-support-bot demo. It is not legal advice and does not make an app compliant.

## Architecture

```text
App (OpenAI client) / demo frontend
    |
    | POST /v1/chat/completions {model, messages}
    |   headers: X-End-User-Id, X-Purpose, X-Consent-Ref
    | or POST /api/chat {endUserId, message, purpose, consentRef}
    v
FastAPI route (deps -> registry)
    |
    v
[1] authenticate API key (dpk_...)
    |
    v
[2] check end user ID, purpose + consent ref
    |     missing field, unknown purpose or PII in an ID -> block (LLM not called)
    v
[3] detect PII (Aadhaar, PAN, phone, UPI, email, bank, IFSC)
    |
    v
[4] tokenize: real values -> in-memory token map (discarded after request)
    |
    v
[5] masked text/conversation -> LLM (Groq openai/gpt-oss-20b or FakeLLM)
    |
    v
[6] restore tokens using in-memory map
    |
    v
[7] append-only audit row (Postgres, metadata + PII counts only)
    |
    v
reply returned to the app (standard OpenAI response on /v1)

Separate path:
POST /auth/signup {email, password}       -> create internal user + session cookie
POST /auth/login {email, password}        -> verify credentials + session cookie
POST /auth/logout                         -> revoke session immediately + clear cookie
GET /auth/me                              -> current user info (session cookie required)
/api/api-keys*                            -> manage dpk_ API keys (session cookie required)
DELETE /api/end-users/{endUserId}         -> erase an end user's audit view (API key required)
```

API surface (public endpoints are `/health`, `/auth/signup` and `/auth/login`; account and API-key endpoints use the session cookie, while chat, audit and erasure use `Authorization: Bearer <dpk_...>`):

- `POST /auth/signup` — public; create user with email+password and set a session cookie
- `POST /auth/login` — public; verify email+password and set a session cookie (wrong email and wrong password return the same `401` message)
- `POST /auth/logout` — session cookie; delete the server-side session immediately and clear the cookie
- `GET /auth/me` — session cookie; returns `{userId, email}`; expired or idle sessions return `401`
- `POST/GET/DELETE /api/api-keys*` — session cookie; create, list and revoke `dpk_` API keys (raw key shown once); mutations reject untrusted `Origin` headers
- `POST /api/chat` — API key (`dpk_...`); demo route; body `{endUserId, purpose, consentRef, message}`; adds the bank-support system prompt and returns `{reply, decision, tokensCount, maskingMs, spans}` where each span has `{start, end, kind, token}` using UTF-16 code-unit offsets into the original message
- `POST /v1/chat/completions` — API key (`dpk_...`); OpenAI-compatible product route; headers `X-End-User-Id`, `X-Purpose`, `X-Consent-Ref`; masks every system, history and user message, returns a standard OpenAI response with values restored, and rejects streaming or unsupported message content/fields with 422 instead of passing them through
- `GET /api/audit?endUserId=...` — API key (`dpk_...`); newest-first audit metadata for the key's scope; optional `endUserId` filter; `endUserId` can be omitted to list all rows for the key
- `DELETE /api/end-users/{endUserId}` — API key (`dpk_...`); appends an `erased` audit row for the calling owner and hides that end user's earlier rows from `GET /api/audit` for that owner; returns `{deleted, retained, failed}` where retained records list `what`, `why` and `untilWhen`; audit rows are never edited or deleted
- `GET /health` — public health check

Literal token-shaped text typed by a caller (for example `<PAN_1>`) is reserved, so generated tokens skip those numbers and restoration never turns the caller's literal text into a real value. Only `/api/chat` adds the bank-support system prompt; `/v1/chat/completions` preserves the caller's messages as-is (masked).

Every authenticated chat call writes exactly one audit row with `ownerUserId`, `apiKeyId`, `endUserId`, `purpose`, `consentRef`, `provider`, `model`, `piiCounts`, `status` (`sent`, `blocked`, `failed` or `erased`), `reasonCode` and `timestamp`. Rows are append-only (a Postgres trigger rejects updates and deletes) and never store message text or raw PII. Erasure appends an `erased` marker row; earlier rows for that owner and end user are hidden from `GET /api/audit` but retained in the table per DPDP Rule 8(3), and new calls after erasure are recorded normally. Another owner's erase call does not affect this owner's rows. Blocked validation requests keep only the owner, key, target provider/model, status, safe reason code and time; rejected values are not stored. Operational failures return 5xx (`502` for model errors), validation blocks return 400, and malformed bodies return a sanitized 422. App logs are JSON lines on stdout with a per-request `X-Request-ID`, timings and safe event fields; no message text, bodies, query strings or exception messages are logged.

### Purpose and consent references (claimed basis, not verified)

`purpose` states what the data is being used for (e.g. `kyc_update`, `upi_issue`). DPDP ties the use of personal data to a stated purpose.

`consentRef` points to the company's own proof that the person agreed — e.g. `cr_2041`, the ID of a consent record in the company's database. DPDP Shield never verifies it.

An audit row reads: at 10:42, `u_8f3a`'s data (1 Aadhaar, 1 PAN masked) went to Groq for `kyc_update`, under consent `cr_2041`. If someone later asks why their data went to an AI company, the business can look up `cr_2041` and show when and how they agreed.

What DPDP Shield can't do: it doesn't check that `cr_2041` exists, covers that purpose, or hasn't been withdrawn. A caller could send any made-up value. It only refuses calls that leave these out, or use a purpose that isn't on your allowed list — so the company remains responsible for consent being real.

Allowed purposes come from `ALLOWED_PURPOSES` in settings (see `.env.example`). A missing field, unknown purpose, or PII in `endUserId`/`consentRef` (`X-End-User-Id`/`X-Consent-Ref`) returns 400 and the model is never called.

**Interview answer:** "The shield records the claimed basis for each call; verifying consent belongs to the company's consent system."

API keys start with `dpk_`, are generated with `secrets.token_urlsafe(32)`, stored as SHA-256 hashes in Postgres, and scoped by a unique UUID `api_key_id`. The key `name` is a non-unique label; the UUID is the data boundary. Audit rows carry `api_key_id`, so one key cannot read or audit another key's users. Vault storage has been removed -- token mapping is in-memory per request.

Passwords are hashed with Argon2id. Login sessions use a random opaque token in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` outside local development); only the token's SHA-256 hash is stored in the `sessions` table. Idle and maximum session lifetimes come from settings (`SESSION_IDLE_TIMEOUT_MINUTES`, `SESSION_MAX_LIFETIME_HOURS`). Login and signup are rate limited in memory per client IP, and cookie-authenticated mutations check `Origin` against `ALLOWED_ORIGINS`. There is no email verification or password reset flow.

Manage keys with the CLI:

```bash
cd backend
uv run python -m dpdp_shield.cli create-key --user-id <user-uuid> support-app
# prints apiKeyId and raw apiKey once — copy it

uv run python -m dpdp_shield.cli revoke-key <apiKeyId>
```

Storage/adapters: Postgres (Docker Compose + Alembic migrations) for users, sessions, hashed API keys and the audit log, and Groq or `FakeLLM` for the model. Frontend: React, Vite, TypeScript, Tailwind.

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
- Fail closed: missing fields, unknown purpose, PII in an ID, or detector/tokenizer errors block the request before the LLM is called.
- Keep raw PII only in per-request in-memory token maps; send tokens to the LLM and write only metadata and PII counts to the audit log. No persistent vault -- end customers manage their own data.
- Make the audit trail append-only with a Postgres trigger, and log structured JSON app events with request IDs and timings but no message text or raw PII.
- Serve one shared pipeline behind two thin routes: `/v1/chat/completions` for real apps using the OpenAI client and `/api/chat` for the demo screen that needs decision and token details.
- Keep adapters behind domain ports, built only through `registry.py` and injected into routes with FastAPI `Depends`. Store adapters share a request-scoped SQLAlchemy session yielded from `core/database.py`.
- API key authentication uses SHA-256 hashes with a unique index; revocation sets `revoked_at` and is immediate.
- Developer accounts use Argon2id passwords and server-side sessions (hashed random tokens in an `HttpOnly` cookie), not JWT or a hosted auth provider.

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
- Never call the LLM when the end user ID, purpose or consent reference is missing, the purpose is not allowed, an ID contains PII, or detection/tokenization fails.
- Never restore a token across requests (in-memory map is discarded).
- Never use real people's data; this project is synthetic-data only.
- Never open, print or tune against the held-out set.
- Never claim legal compliance; this project is **DPDP-aligned** only.

Auth limits: no email verification and no password reset. Out of scope for v1: names and addresses, trained NER, OAuth/SSO (email+password accounts only), Redis, Kubernetes, streaming (stream requests are rejected, not downgraded), multimodal message content.

## Run locally

Backend (Python, uv):

```bash
docker compose up -d db
cd backend
cp .env.example .env   # set LLM_PROVIDER (fake or groq), ALLOWED_PURPOSES and LOG_LEVEL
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

## CI and dev recall guard

GitHub Actions (`.github/workflows/ci.yml`) runs on pushes to `main` and pull requests:

- backend lint (`ruff`) and tests (`pytest`) against a Postgres 17 service with `LLM_PROVIDER=fake`
- frontend lint and build
- the dev eval recall guard

The guard runs:

```bash
cd backend
uv run python -m dpdp_shield.evals.run --set dev --check-recall
```

It compares each PII type's dev recall with the tracked baseline in `backend/baselines/dev_recall.json`. A drop in any type's recall fails the workflow. CI uses fake LLM settings only, loads no secrets and never reads the held-out set. Update the baseline only as a deliberate, reviewed change when detector behaviour is intentionally improved or changed.

## Project layout

```text
backend/
  src/dpdp_shield/
    core/            config.py, database.py, logging.py, normalizer.py
    domain/          models.py, ports/
    services/        pipeline.py, tokenizer.py, erasure.py, auth.py, user.py, session.py
    adapters/        detectors/, llm/, security/, rate_limit.py, stores/ (models/, audit.py, api_keys.py, sessions.py, users.py)
    evals/           run.py, metrics.py, presidio.py, recall_guard.py
    api/             app.py, deps.py, audit_recorder.py, chat_results.py, schemas/, routes/
    cli.py           CLI for creating and revoking hashed API keys
    registry.py      builds adapters from settings and the DB session
  migrations/        Alembic migrations (alembic.ini at backend root)
  data/              dev/, heldout/
  baselines/         tracked dev recall baseline
  reports/           saved reports (git-ignored)
  tests/
frontend/src/        App.tsx, api.ts, main.tsx, index.css
```
