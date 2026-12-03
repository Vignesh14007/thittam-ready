# CLAUDE.md – Thittam Ready project context

Read this first. It holds every decision made so far.

## About the developer
- V, 3rd-year B.Tech IT student, Kongu Engineering College, Erode, Tamil Nadu.
- Wants concise, direct, beginner-friendly answers, zero-cost tools, and narrow, surgical edits.
- Goal: a real-world LLM project that is strong for AI/ML / LLM internship and placement interviews.

## What the project is
**Thittam Ready (திட்டம் Ready):** a Telegram bot + AI agent that checks a user's documents
*before* they apply for a Tamil Nadu scholarship/scheme. It finds mismatches (name, DOB, gender),
missing or expired certificates, checks eligibility with a rule engine, explains results in
Tamil/English with citations to official G.O. PDFs, and gives a readiness score + fix plan.

**Gap it fills:** myScheme, Jugalbandi and Haqdarshak say "you are eligible". None check the
user's actual documents before applying. Example: around 58,000 of 8.5 lakh+ applicants in one
scholarship drive were rejected for Aadhaar/application mismatch.

v1 schemes: TN BC/MBC/DNC Post-Matric Scholarship, Post-Matric SC/ST, Pudhumai Penn.
All rule values (income limits, validity) must come from the latest official G.O. Never guess.

## Privacy rules (non-negotiable)
1. **Mask first:** Aadhaar first 8 digits are blurred locally before any AI/cloud call.
   Never store full Aadhaar numbers (Aadhaar Act Sec. 29, UIDAI offline verification rules).
2. **Don't keep documents:** images are processed in memory and deleted right after extraction.
   Only check results are stored. No table stores images, Aadhaar numbers or raw OCR text.
3. **Consent first:** DPDP Act 2023 + DPDP Rules 2025 (main duties apply from 13 May 2027; we
   follow them now). Consent notice in Tamil + English, `/delete` erases everything,
   auto-purge after 30 days of inactivity.
4. **18+ only in v1** (DPDP Sec. 9: under-18 needs parent consent → v2).

## AI provider decision (updated 3 Dec 2026; replaces the earlier "local Ollama" plan)
| Step | Tool | Rule |
|---|---|---|
| Find + blur Aadhaar digits | **Tesseract (local) + OpenCV** | Full Aadhaar never leaves our server |
| Document OCR (masked images) | **Mistral OCR** (main) / **Sarvam Vision** (Tamil backup) | Mistral OCR: no training, zero data retention by default. Sarvam: set workspace data retention to 0 days; if Document AI still keeps files (45-day default), use Sarvam only with fake test docs |
| Explanations in Tamil/English | **Gemini Flash free tier** | Send ONLY scheme rules + anonymous results (e.g. `name_match: fail`). NEVER names or any personal data: Gemini free tier trains on inputs and its terms forbid personal info |
| RAG embeddings over G.O. PDFs | **Gemini embeddings (free)** | Public government data only |
| Fallback LLM | **Groq** (free, turn ON Zero Data Retention) | Text only |
| Ollama | Removed | Render free tier can't run it |

**TODO from this decision:**
- [x] README tech stack, architecture, privacy, setup and roadmap updated to this table (3 Dec 2026).
- [x] Consent notice v1.1 (`en` + `ta`) names Mistral (France) / Sarvam (India); `CONSENT_VERSION = "1.1"`.
- [x] `.env.example` + `app/config.py`: added `MISTRAL_API_KEY`, `GROQ_API_KEY`; removed Ollama vars.
- [ ] Test Tamil OCR accuracy: 10 fake certificates through Mistral OCR vs Sarvam, keep the better one (Phase 2, needs API keys).

## Tech stack
Python 3.11+, FastAPI, python-telegram-bot 22, SQLAlchemy 2 + PostgreSQL (pgvector image),
LangGraph 1.2 (agent), RapidFuzz (name matching), Presidio (PII), n8n (reminders),
Docker Compose, Render (deploy), pytest.

## Current code state (Week 1 / Phase 0 code done)
- `app/main.py`: FastAPI, polling (local) or webhook (deploy) mode, `/health`, `/telegram/webhook`
- `app/bot/telegram_handler.py`: `/start` → language → consent → 18+ → ready; `/lang`, `/help`,
  `/check` (placeholder), `/delete`; photos are NOT downloaded yet
- `app/privacy/consent.py`: Tamil + English texts, `CONSENT_VERSION`, salted HMAC hash of Telegram ID
- `app/db/models.py`: users, schemes, scheme_rules, checks, check_items, reminders, audit_log
- `app/db/users.py`: create, consent, age, delete (keeps anonymous audit row), purge inactive
- `app/purge.py`: daily cleanup (`python -m app.purge`)
- `tests/`: 17 tests, run on SQLite (`pytest`); all passing
- Local dev: project lives in `~/PROJECTS/thittam-ready`. System Postgres already uses 5432 on V's laptop,
  so local `.env` sets `DB_PORT=5433` and `DATABASE_URL=...@localhost:5433/thittam` (compose reads `DB_PORT`)

## Phases
0. Setup on laptop: `.env`, `docker compose up -d db`, `uvicorn app.main:app --reload`, `/start` works, push to GitHub
1. Privacy shield: download photo in memory, find Aadhaar (12 digits + Verhoeff checksum) with Tesseract, blur first 8 digits, delete photo
2. Document reading: Mistral OCR / Sarvam → JSON fields (name, DOB, gender, community, income, issue date) + auto doc-type detection
3. Mismatch detection ⭐: Tamil name normalizer ("S. Vignesh" = "Vignesh S"), RapidFuzz, DOB/gender compare, expiry + missing-doc checks
4. Eligibility + RAG: YAML rules from official G.O.s, rule engine, pgvector RAG, Gemini explanation with page citation
5. Full report: readiness score + fix plan, LangGraph wiring, n8n reminders + daily purge
6. Test + deploy + real users: 50 synthetic test cases, `eval/run_eval.py`, Render, pilot with 20–50 students, results in README

## Working rules for Claude in this repo
- Make small, focused changes; explain each in plain simple English.
- Run `pytest` after every change; add tests for new logic.
- Never commit `.env` or any real personal document; test only with synthetic/fake documents.
- Never send personal data to Gemini free tier.
