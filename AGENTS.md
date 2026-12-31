# DPDP Shield

## What is DPDP?

The Digital Personal Data Protection Act, 2023 is India's law on handling digital personal data, meaning data about an identifiable person. The DPDP Rules, 2025 set out how to apply it, and the main duties start on 13 May 2027. It covers, among other things, telling people why their data is used, consent and other lawful uses, security safeguards, breach reporting, and a person's right to have data corrected or erased. Some data must still be retained where the law requires it.

## What is this project?

A company collects personal data and sends it to an AI API. It stays responsible for that data under DPDP. DPDP Shield is the layer the company puts in between.

The company's users often type personal details in messy Hinglish ("bhai mera aadhar no ... hai, update kar do"). The shield:

- masks Aadhaar, PAN, phone, UPI ID, bank details and email before the model sees them, and restores them in the reply
- logs what went where, why, and on what consent reference
- erases an end user with one call, listing anything that must be retained
- measures its own recall and precision on synthetic Hinglish messages

**"End user" means the person whose data is in the message**, such as the company's customer. They may never see the shield. A "user" in the database is a developer or company that owns API keys. Because the product logs and erases per person, every chat call names the end user; there is no anonymous or mask-only mode.

It is a portfolio project using synthetic data only, with bank customer support as the demo scenario. It helps with a few DPDP duties. The project is **DPDP-aligned**. Never write "DPDP compliant" in code, UI or docs. This summary is not legal advice.

## Stack

- Backend: Python, FastAPI, Pydantic, pydantic-settings
- Storage: Postgres (Docker Compose), Alembic migrations, Fernet (`cryptography`) for the vault. No vector database.
- LLM: Groq (`openai/gpt-oss-20b`), plus `FakeLLM` for tests
- Baseline: Microsoft Presidio
- Frontend: React, Vite, TypeScript, Tailwind
- Tests: pytest (backend), Vitest (frontend) if needed
- Package managers: uv (backend), pnpm (frontend). Never use pip, npm or yarn. Commit `uv.lock` and `pnpm-lock.yaml`.

## Pipeline

`authenticate key -> check end user ID, purpose and consent reference -> detect -> tokenize -> LLM -> restore -> audit`


## Architecture rules

- A new adapter lives in its own module or package under `adapters/` and is added with one registration line in `registry.py`. Persisted adapters keep ORM models under `adapters/stores/models/`, one file per store or aggregate.
- Imports point inward. `domain/` imports no other project module and no FastAPI, Groq or database library. `services/` uses `domain/` only.
- Only `registry.py` creates concrete adapters. `api/deps.py` gets them from there.
- All config comes from `core/config.py`. No `os.getenv` elsewhere.
- Audit rows carry `owner_user_id` and `api_key_id`; accepted calls also carry `end_user_id`, `purpose` and `consent_ref`. Every API key belongs to an internal `users` table row (user_id FK).

## Privacy and security rules

- Raw PII never goes into logs, errors, the audit trail or an LLM request. Token mapping is in-memory and discarded after each request -- DPDP Shield does not store end customer PII.
- Fail closed: if detection or tokenizing errors, or purpose or consent (or other lawful basis) is missing or withdrawn, do not call the LLM.
- Tokens look like `<AADHAAR_1>`. Tokens are restored per-request using an in-memory map; no cross-request restoration.
- Mask a likely Aadhaar near words like "aadhar" even if the checksum fails.
- Normalizing text must keep a map to the original character positions.
- Erasure runs every registered user store and returns a receipt: deleted, retained, why, until when. Shield stores no end customer data, so erasure returns empty receipts.
- API keys are stored hashed (SHA-256). Each API key is scoped by its unique `api_key_id` UUID.
- Rate limit per API key, in memory, returning 429.
- Use synthetic data only. No real people's details anywhere in the repo.
- Secrets live in `.env` (git-ignored). Keep `.env.example` current. The frontend holds no built-in secrets: the user pastes an API key, kept in memory only.

## Audit and logs

- **Audit trail:** append-only table: owner user, API key, end user, purpose, consent reference, provider, model, PII counts (JSON object by type), status (`sent`/`blocked`/`failed`), safe reason code and timestamp. Never store message text or rejected values. Rejected requests with a valid key get a row with no caller-supplied context fields; validation rejections are `blocked`, operational failures are `failed`. Also record erasures and consent changes. A DB trigger rejects UPDATE/DELETE; no cascade deletes.
- **App logs:** JSON lines to stdout with request ID (`X-Request-ID`), errors and timings. No message text, bodies, query strings, IDs, keys or exception messages.

## API

JSON, camelCase. Auth: `Authorization: Bearer <key>`.

| Endpoint                                                                                    | Access |
| ------------------------------------------------------------------------------------------- | ------ |
| `GET /health`                                                                               | none   |
| `POST /users/signup` `{email, password}`                                                    | none   |
| `POST /users/signin` `{email, password}`                                                    | none   |
| `GET /users/me`                                                                             | key    |
| `POST /chat` `{endUserId, purpose, consentRef, message}`                                    | key    |
| `POST /v1/chat/completions` `{model, messages}` + `X-End-User-Id`, `X-Purpose`, `X-Consent-Ref` headers | key |
| `GET /audit?endUserId=` (optional filter)                                                   | key    |

- `/chat` is the demo route: it takes `endUserId` (end customer), `purpose`, `consentRef`, `message` and returns `{reply, decision, tokensCount}`.
- `/v1/chat/completions` is the product route: OpenAI-compatible, accepts the full conversation, and returns a standard OpenAI response with real values restored.
- Allowed purposes come from settings (`ALLOWED_PURPOSES`). A missing field, unknown purpose or PII in `endUserId` / `consentRef` returns 400. Consent is only stored as a reference; it is never verified.
- `/audit` returns newest-first audit metadata and PII counts scoped to the calling API key; optional `endUserId` query param filters by end customer.
- `/users/me` returns the calling user's `userId` and `email`.
- All data endpoints are scoped to the authenticated API key's `api_key_id`. One key cannot read another key's users or audit entries.
- Errors: `{error: {code, message}, sentToModel}`.

## Eval rules

- 300 labelled synthetic Hinglish messages: 200 development, 100 held out, in `data/*/messages.jsonl` with `id, text, spans, kind, messy`.
- Do not open, print or tune against the held-out set. Run it only when the user asks.
- Include traps (order IDs, UTR numbers, amounts) and messy input (spaces, `O` for `0`, Devanagari digits, number words, values split across messages).
- Report recall and precision per PII type, with counts, for ours and Presidio.
- Never edit a label or delete a hard case to improve a score.
- Never invent or round up a number. Every figure in the README comes from a saved report.
- State in the README who or what wrote each dataset.

## Working rules

- Never commit without asking. Use short, plain conventional commit messages (`feat:`, `fix:`, `chore:`, `test:`, `docs:`).
- Ask before adding a dependency or changing an interface.
- Out of scope for v1: user login and OAuth (beyond API keys), Redis, Kubernetes, streaming, trained NER, names and addresses. List the last three as known limitations.

## Commands

```
docker compose up -d db
cd backend
uv sync
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run python -m dpdp_shield.cli create-key --user-id <user-uuid> support-app
uv run uvicorn dpdp_shield.api.app:app --reload

cd frontend
pnpm install
pnpm dev
pnpm build
```

## Done means

### For any change

- [ ] Tests added for the new behaviour, including a failing or messy input
- [ ] Tests and lint pass (and the frontend build, if touched)
- [ ] No raw PII in logs or outgoing requests
- [ ] Detector changes: dev eval rerun, before and after scores reported
- [ ] README and `.env.example` updated if behaviour or config changed
- [ ] Summary says what changed, what was not done and what still fails

### For the project

- [ ] A test proves no labelled raw value from the dev set reaches the LLM, apart from listed known misses
- [ ] Erasure test: user X is gone from every active store, retained records are listed, user Y is untouched
- [ ] Auth test: one API key can't read or audit another key's users
- [ ] Revoked key fails closed immediately
- [ ] Signup creates a user and returns an API key
- [ ] Signin looks up user by email and returns a new API key
- [ ] Held-out eval run once, report saved, misses documented
- [ ] All four screens work
- [ ] README has an architecture diagram, eval results, decisions, limits, speed, cost and three next improvements
- [ ] A fresh clone runs by following the README
