# CLAUDE.md – Thittam Ready project context

Read this first. It holds every decision made so far.

## About the developer
- V, 3rd-year B.Tech IT student, Kongu Engineering College, Erode, Tamil Nadu.
- Wants concise, direct, beginner-friendly answers, zero-cost tools, and narrow, surgical edits.
- Goal: a real-world LLM project that is strong for AI/ML / LLM internship and placement interviews.

## What the project is
**Thittam Ready (திட்டம் Ready):** a website + AI agent that checks a user's documents
*before* they apply for a Tamil Nadu scholarship/scheme. It finds mismatches (name, DOB, gender),
missing or expired certificates, checks eligibility with a rule engine, explains results in
Tamil/English with citations to official G.O. PDFs, and gives a readiness score + fix plan.

**Gap it fills:** myScheme, Jugalbandi and Haqdarshak say "you are eligible". None check the
user's actual documents before applying. Example: around 58,000 of 8.5 lakh+ applicants in one
scholarship drive were rejected for Aadhaar/application mismatch.

## Channel decision (4 Dec 2026)
- **Main channel = website, "check and forget":** no login, no account, uploads processed in memory,
  nothing personal stored. Consent + "I am 18+" checkboxes must be ticked before upload is enabled.
- **Telegram = v2 extra.** Code is kept in `app/bot/` but OFF by default: it starts only if
  `ENABLE_TELEGRAM=true` AND `TELEGRAM_BOT_TOKEN` is set. Its `/delete` + 30-day purge apply only to Telegram users.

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
5. **Fail closed: an image with `needs_review=true` never leaves the server.** Not to the browser, Telegram,
   Mistral OCR, Gemini or any other cloud service (Phase 2+ must check this flag first). Masking also fails
   closed: every 4-4-4 / 12-digit group is masked even if its Verhoeff checksum fails ("possible" vs
   "confirmed" is only a label), 16-digit VIDs lose their first 12 digits, and QR codes are fully blacked out.
6. **Aadhaar-type images NEVER go to any cloud service, even masked.** The cloud OCR fallback only gets
   masked community/income/marksheet images with `needs_review=false`. Fail closed: `unknown` documents and
   any page with an Aadhaar word (Aadhaar / ஆதார் / UIDAI / Government of India) are never sent either.
7. **OCR runs once per image.** `mask_image` does the only Tesseract run; its text lines (Aadhaar numbers
   already replaced by `XXXX`) are reused for doc-type detection and field extraction, then dropped.

## AI provider decision (final, 4 Dec 2026)
Rule: **zero cost**. Every tool below is free or a free tier.

| Step | Tool | Rule |
|---|---|---|
| Find + blur Aadhaar digits | **Tesseract (local) + OpenCV** | Full Aadhaar never leaves our server |
| Document OCR, Phase 2 (main) | **Tesseract local (`eng+tam`)** + template/regex field extraction | Runs on our server; nothing sent out |
| Document OCR (fallback) | **Mistral OCR free plan** | Only when local OCR fails or confidence is low. Send **masked images only** (Aadhaar already blurred) |
| Explanations in Tamil/English | **Gemini Flash free tier** | Send ONLY scheme rules + anonymous results (e.g. `name_match: fail`). NEVER names or any personal data: Gemini free tier trains on inputs and its terms forbid personal info |
| RAG embeddings over G.O. PDFs | **Gemini embeddings (free)** | Public government data only |
| Fallback LLM | **Groq** (free, turn ON Zero Data Retention) | Text only |
| App hosting | **Render free** web service | Sleeps when idle → **UptimeRobot** (free) pings `/health` every 5 min to keep it awake |
| Database | **Neon free Postgres** with `pgvector` | Stores only check results + G.O. embeddings (no images, Aadhaar or raw OCR text) |

**TODO from this decision:**
- [x] README tech stack, architecture, privacy, setup and roadmap updated (3 Dec 2026, earlier plan).
- [x] `.env.example` + `app/config.py`: added `MISTRAL_API_KEY`, `GROQ_API_KEY`.
- [ ] README + consent notice: drop Sarvam, describe local Tesseract main + Mistral fallback; bump `CONSENT_VERSION` to `"1.2"`.
- [ ] Remove any Sarvam vars/mentions from `.env.example`, `app/config.py`, README.
- [ ] Test Tamil OCR accuracy: 10 fake certificates through local Tesseract vs Mistral OCR; set the fallback confidence threshold (Phase 2).
- [ ] Deploy notes: Neon `DATABASE_URL` (with `sslmode=require`), `CREATE EXTENSION vector;`, UptimeRobot monitor on `/health`.

## Tech stack
Python 3.11+, FastAPI, python-telegram-bot 22, SQLAlchemy 2 + PostgreSQL (pgvector image),
LangGraph 1.2 (agent), RapidFuzz (name matching), Presidio (PII), n8n (reminders),
Docker Compose, Render free (deploy) + Neon free Postgres (pgvector) + UptimeRobot, pytest.

## Current code state (Week 1 / Phase 0 code done)
- `app/main.py`: FastAPI, `/health`, web routes; Telegram (polling/webhook, `/telegram/webhook`) only if enabled
- `app/web/`: `routes.py` (`GET /`, `GET /privacy`, `?lang=en|ta`, `POST /api/mask`), `texts.py` (EN + TA),
  `templates/` (Jinja2 + Tailwind Play CDN, mobile-first). Footer + privacy page show `GRIEVANCE_EMAIL` (placeholder)
- `POST /api/mask`: needs `consent=yes` + `adult=yes`; ≤5 JPG/PNG (checked by file bytes), ≤5 MB each; returns
  base64 masked JPEGs + counts. Uploads stay in RAM: `MultiPartParser.spool_max_size` is raised (Starlette's
  default writes >1 MB uploads to disk) and a test fails if anything spills to disk. Max 2 OCR jobs at once
- `app/bot/telegram_handler.py`: `/start` → language → consent → 18+ → ready; `/lang`, `/help`,
  `/check` (placeholder), `/delete`; photos/image files (≤10 MB) are downloaded to RAM, Aadhaar-masked,
  sent back, then dropped (Phase 1)
- `app/privacy/aadhaar_mask.py`: Verhoeff `is_valid_aadhaar`, `mask_text`, `mask_image` -> `MaskResult`
  (image, confirmed, possible, vids, qr_codes, needs_review; image is None when needs_review). Tesseract
  `eng+tam` (+`hin` if installed) for Aadhaar keywords + OpenCV QR detector, all in memory
- `app/privacy/consent.py`: Tamil + English texts, `CONSENT_VERSION`, salted HMAC hash of Telegram ID
- `app/db/models.py`: users, schemes, scheme_rules, checks, check_items, reminders, audit_log
- `app/db/users.py`: create, consent, age, delete (keeps anonymous audit row), purge inactive
- `app/purge.py`: daily cleanup (`python -m app.purge`)
- Phase 2 (document reading, started 4 Dec 2026):
  - `app/extract/doctype.py`: weighted EN + TA keywords → `aadhaar | community | income | marksheet | unknown`
    (a tie goes to `aadhaar`, so it is never sent to the cloud)
  - `app/extract/fields.py`: regex templates per type; each field is `{value, confidence, source}`; dates →
    `YYYY-MM-DD`, income → int. Aadhaar gives only name/dob/gender (never the number)
  - `app/extract/pipeline.py`: `read_document(bytes)` = mask (one OCR) → doc type → fields → drop OCR text
  - `app/extract/cloud_ocr.py`: Mistral OCR fallback, OFF by default (`ENABLE_CLOUD_OCR` + `MISTRAL_API_KEY`);
    `LOW_CONFIDENCE = 0.6` is a placeholder until the Tamil OCR test. Always mocked in tests
  - `POST /api/extract`: same upload checks as `/api/mask`; returns mask info + `doc_type` + `fields`. The page
    shows an editable "Please check these details" form (human-in-the-loop); edits stay in the browser
  - `mask_image` now OCRs a grey copy taken *before* the QR blackout (the QR detector sometimes boxes text)
  - `eval/generate_fakes.py` → 24 fake docs + `answers.json` in `eval/test_cases/`;
    `python -m eval.run_extract_eval` prints accuracy (4 Dec 2026: doc type 100%, fields 98.6% on the fakes)
- `tests/`: 206 tests, run on SQLite (`pytest`); all passing. Image tests need the `tesseract` binary (skipped if missing)
- Local dev: project lives in `~/PROJECTS/thittam-ready`. System Postgres already uses 5432 on V's laptop,
  so local `.env` sets `DB_PORT=5433` and `DATABASE_URL=...@localhost:5433/thittam` (compose reads `DB_PORT`)

## Phases
0. Setup on laptop: `.env`, `docker compose up -d db`, `uvicorn app.main:app --reload`, website opens at `http://localhost:8000`, push to GitHub
1. Privacy shield: download photo in memory, find Aadhaar (12 digits + Verhoeff checksum) with Tesseract, blur first 8 digits, delete photo
2. Document reading: local Tesseract (`eng+tam`) + template/regex (Mistral OCR fallback on masked images) → JSON fields (name, DOB, gender, community, income, issue date) + auto doc-type detection
3. Mismatch detection ⭐: Tamil name normalizer ("S. Vignesh" = "Vignesh S"), RapidFuzz, DOB/gender compare, expiry + missing-doc checks
4. Eligibility + RAG: YAML rules from official G.O.s, rule engine, pgvector RAG, Gemini explanation with page citation
5. Full report: readiness score + fix plan, LangGraph wiring, n8n reminders + daily purge
6. Test + deploy + real users: 50 synthetic test cases, `eval/run_eval.py`, Render, pilot with 20–50 students, results in README

## Working rules for Claude in this repo
- Make small, focused changes; explain each in plain simple English.
- Run `pytest` after every change; add tests for new logic.
- Never commit `.env` or any real personal document; test only with synthetic/fake documents.
- Never send personal data to Gemini free tier.
- Never add "Co-Authored-By", "Claude-Session" or "Generated with Claude Code" lines to commit messages or PRs.
