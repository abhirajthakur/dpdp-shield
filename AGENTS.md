# DPDP Shield

## What is DPDP?

The Digital Personal Data Protection Act, 2023 is India's law on handling digital personal data, meaning data about an identifiable person. The DPDP Rules, 2025 set out how to apply it, and the main duties start on 13 May 2027. It covers, among other things, telling people why their data is used, consent and other lawful uses, security safeguards, breach reporting, and a person's right to have data corrected or erased. Some data must still be retained where the law requires it.

## What is this project?

Users of Indian apps type personal details into chats, often in messy Hinglish ("bhai mera aadhar no ... hai, update kar do"). If the app sends that to an AI model as it is, the data leaves the app unprotected.

DPDP Shield is a proxy between any app and the model. It:

- masks Aadhaar, PAN, phone, UPI ID, bank details and email before the model sees them
- logs what went where, why, and on what consent
- erases a user's data with one call, listing anything that must be retained
- measures its own recall and precision on synthetic Hinglish messages

It is a portfolio project using synthetic data only. The demo scenario is bank customer support; this is only a short system prompt and sample messages, not a separate bot. It helps with a few DPDP duties. The project is **DPDP-aligned**. Never write "DPDP compliant" in code, UI or docs. This summary is not legal advice.

## Stack

- Backend: Python, FastAPI, Pydantic, pydantic-settings
- Storage: Postgres (Docker Compose), Alembic migrations, Fernet (`cryptography`) for the vault. No vector database.
- LLM: Groq (`openai/gpt-oss-20b`), plus `FakeLLM` for tests
- Baseline: Microsoft Presidio
- Frontend: React, Vite, TypeScript, Tailwind
- Tests: pytest (backend), Vitest (frontend) if needed
- Package managers: uv (backend), pnpm (frontend). Never use pip, npm or yarn. Commit `uv.lock` and `pnpm-lock.yaml`.

## Pipeline

`authenticate -> rate limit -> check purpose and consent -> detect -> tokenize -> LLM -> restore -> audit`

## Architecture rules

- A new adapter lives in its own module or package under `adapters/` and is added with one registration line in `registry.py`. Persisted adapters keep ORM models under `adapters/stores/models/`, one file per store or aggregate.
- Imports point inward. `domain/` imports no other project module and no FastAPI, Groq or database library. `services/` uses `domain/` only.
- Only `registry.py` creates concrete adapters. `api/deps.py` gets them from there.
- All config comes from `core/config.py`. No `os.getenv` elsewhere.
- Every stored record has an `app_id` and a `user_id`.

## Privacy and security rules

- Raw PII never goes into logs, errors, the audit trail or an LLM request. Only the encrypted vault holds real values.
- Fail closed: if detection or tokenizing errors, or purpose or consent (or other lawful basis) is missing or withdrawn, do not call the LLM.
- Tokens look like `<AADHAAR_1>`. A token is only restored for the app and user that own it.
- Mask a likely Aadhaar near words like "aadhar" even if the checksum fails.
- Normalizing text must keep a map to the original character positions.
- Erasure runs every registered user store and returns a receipt: deleted, retained, why, until when. Records that must be retained (DPDP Rule 8(3), at least one year) move to restricted storage. If any store fails, report it; never report success.
- API keys are stored hashed. An app key can only reach its own users. Erasure, audit and evals need the admin role.
- Rate limit per API key, in memory, returning 429.
- Use synthetic data only. No real people's details anywhere in the repo.
- Secrets live in `.env` (git-ignored). Keep `.env.example` current. The frontend holds no built-in secrets: the user pastes an API key, kept in memory only.

## Audit and logs

- **Audit trail:** append-only table: app, user, purpose, consent, provider, model, masked text, PII counts, sent/blocked/failed. Also record erasures, consent changes and admin access. Each row stores a hash of the previous row.
- **App logs:** JSON lines with request ID, errors and timings. No message text.

## API

JSON, camelCase. Auth: `Authorization: Bearer <key>`.

| Endpoint                                                           | Role  |
| ------------------------------------------------------------------ | ----- |
| `GET /health`                                                      | none  |
| `POST /v1/chat/completions` (OpenAI format, no streaming)          | app   |
| `POST /chat` `{userId, purpose, consentRef, message}` (Playground) | app   |
| `POST /consents`, `GET /consents`, `POST /consents/{ref}/withdraw` | app   |
| `GET /users`, `GET /users/{userId}/data`, `DELETE /users/{userId}` | admin |
| `GET /audit`, `GET /audit/verify`, `GET /evals/latest`             | admin |

- `/v1/chat/completions` takes `X-User-Id`, `X-Purpose`, `X-Consent-Ref` headers and masks every message, including history.
- `/chat` returns `{typed, sent, modelReply, shownReply, spans: [{type, start, end, rule}], maskingMs}`. Offsets are UTF-16 so the browser highlights correctly.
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
- Out of scope for v1: user login and OAuth, Redis, Kubernetes, streaming, trained NER, names and addresses. List the last three as known limitations.

## Commands

```
docker compose up -d db
cd backend
uv sync
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run python -m dpdp_shield.evals.run --set dev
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
- [ ] Auth test: one app can't read, restore or erase another app's users
- [ ] Withdrawn consent blocks the call
- [ ] Held-out eval run once, report saved, misses documented
- [ ] All four screens work
- [ ] README has an architecture diagram, eval results, decisions, limits, speed, cost and three next improvements
- [ ] A fresh clone runs by following the README
