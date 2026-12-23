# DPDP Shield

## What is DPDP?
The Digital Personal Data Protection Act, 2023 is India's law on handling digital personal data, meaning data about an identifiable person. The DPDP Rules, 2025 set out how to apply it, and the main duties start on 13 May 2027. It covers, among other things, telling people why their data is used, consent and other lawful uses, security safeguards, breach reporting, and a person's right to have data corrected or erased. Some data must still be retained where the law requires it.

## What is this project?
Users of Indian apps type personal details into chats, often in messy Hinglish ("bhai mera aadhar no ... hai, update kar do"). If the app sends that to an AI model as it is, the data leaves the app unprotected.

DPDP Shield is a proxy between the app and the model. It:
- masks Aadhaar, PAN, phone, UPI ID, bank details and email before the model sees them
- logs what went where, why, and on what consent
- erases a user's data with one call, listing anything that must be retained
- measures its own recall and precision on synthetic Hinglish messages

It is a portfolio project with a bank support bot as the demo, using synthetic data only. It helps with a few DPDP duties and does not make an app compliant. The project is **DPDP-aligned**. Never write "DPDP compliant" in code, UI or docs. This summary is not legal advice.

## Stack
- Backend: Python, FastAPI, Pydantic, pydantic-settings
- Storage: SQLite, Chroma, Fernet (`cryptography`) for the vault
- LLM: Groq (`openai/gpt-oss-20b`), plus `FakeLLM` for tests
- Baseline: Microsoft Presidio
- Frontend: React, Vite, TypeScript, Tailwind
- Tests: pytest (backend), Vitest (frontend) if needed
- Package managers: uv (backend), pnpm (frontend). Never use pip, npm or yarn. Commit `uv.lock` and `pnpm-lock.yaml`.

## Structure
```
backend/
  pyproject.toml
  src/dpdp_shield/
    core/            config.py
    domain/          models.py, ports.py (the interfaces)
    services/        pipeline.py, erasure.py
    adapters/
      detectors/     one file per PII type
      llm/           groq.py, fake.py
      stores/        sqlite.py or postgres.py, vault.py, chroma.py
    evals/           run.py, metrics.py, presidio.py
    api/             app.py, deps.py, schemas.py, routes/
    registry.py      builds adapters from settings
  data/              dev/, heldout/
  reports/           saved eval results
  tests/             unit/, integration/
frontend/src/        pages, components, api
```

## Pipeline
`check purpose -> detect -> tokenize -> LLM -> restore -> audit`

## Architecture rules
- A new adapter is one new file plus one registration line.
- Imports point inward. `domain/` imports no other project module and no FastAPI, Groq or Chroma. `services/` uses `domain/` only.
- Only `registry.py` creates concrete adapters. `api/deps.py` gets them from there.
- All config comes from `core/config.py`. No `os.getenv` elsewhere.
- Every stored record and vector entry has a `user_id`.

## Privacy rules
- Raw PII never goes into logs, errors, the audit log, the vector store or an LLM request. Only the encrypted vault holds real values.
- Fail closed: if detection or tokenizing errors, or purpose or consent reference (or other lawful basis) is missing, do not call the LLM.
- Tokens look like `<AADHAAR_1>`. A token is only restored for the user who owns it.
- Mask a likely Aadhaar near words like "aadhar" even if the checksum fails.
- Normalizing text must keep a map to the original character positions.
- Erasure runs every registered user store and returns a receipt: deleted, retained, why, until when. Records that must be retained (DPDP Rule 8(3), at least one year) move to restricted storage. If any store fails, report it; never report success.
- Use synthetic data only. No real people's details anywhere in the repo.
- Secrets live in `.env` (git-ignored). Keep `.env.example` current. No secrets in the frontend except for maybe like api url.

## Eval rules
- 300 labelled synthetic Hinglish messages: 200 development, 100 held out.
- Do not open, print or tune against the held-out set. Run it only when the user asks.
- Include traps (order IDs, UTR numbers, amounts) and messy input (spaces, `O` for `0`, Devanagari digits, number words, values split across messages).
- Report recall and precision per PII type, for ours and Presidio.
- Never edit a label or delete a hard case to improve a score.
- Never invent or round up a number. Every figure in the README comes from a saved report.

## Working rules
- Never commit without asking. The commit should be meaningful and standardize like chore, feat, fix, etc. Also don't make it sound complex, should be easily understandable what it's doing.
- Ask before adding a dependency or changing an interface.
- Out of scope for v1: login, Docker, Postgres, trained NER, names and addresses. List the last two as known limitations.

## Commands
Set these up in stage 1 and keep them working.
```
cd backend
uv sync
uv run pytest
uv run ruff check .
uv run python -m dpdp_shield.evals.run --set dev
uv run uvicorn dpdp_shield.api.app:app --reload

cd frontend
pnpm install
pnpm dev
pnpm test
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
- [ ] Held-out eval run once, report saved, misses documented
- [ ] All four screens work: Playground, Audit log, Erasure, Evals
- [ ] A fresh clone runs by following the README
