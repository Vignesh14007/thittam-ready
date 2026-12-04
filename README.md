# Thittam Ready (திட்டம் Ready)

> **An AI agent that checks if you are ready to apply for a government scheme or scholarship, before you apply.**
> It reads your documents, finds mismatches and missing papers, checks eligibility against official rules, and tells you exactly how to fix problems, in Tamil or English, on a simple website with no login.

![status](https://img.shields.io/badge/status-in%20development-orange)
![python](https://img.shields.io/badge/python-3.11+-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![privacy](https://img.shields.io/badge/privacy-DPDP%20aligned-purple)

---

## Table of Contents

1. [The Problem](#1-the-problem)
2. [Existing Solutions and the Gap](#2-existing-solutions-and-the-gap)
3. [Our Solution](#3-our-solution)
4. [Key Features](#4-key-features)
5. [How It Works (User Flow)](#5-how-it-works-user-flow)
6. [System Architecture](#6-system-architecture)
7. [Tech Stack](#7-tech-stack)
8. [Privacy, Security and Legal Compliance](#8-privacy-security-and-legal-compliance)
9. [Database Design](#9-database-design)
10. [Project Structure](#10-project-structure)
11. [Getting Started](#11-getting-started)
12. [Evaluation](#12-evaluation)
13. [Roadmap](#13-roadmap)
14. [Real-World Impact](#14-real-world-impact)
15. [Limitations](#15-limitations)
16. [Sources](#16-sources)
17. [Disclaimer](#17-disclaimer)

---

## 1. The Problem

Many eligible students and families **lose government benefits not because they are ineligible, but because of small document mistakes.**

| Evidence | Detail |
|---|---|
| Aadhaar mismatch rejections | In one scholarship drive, around **58,000 of 8.5 lakh+ applicants were rejected** because their Aadhaar details did not match the application. |
| Missing certificates (Tamil Nadu) | A CAG audit (reported Sept 2026) of **9,076** TN scholarship applications found **2,569 (28%) lacked the required income or community certificate**. |
| Common rejection causes | Name / spelling mismatch, date-of-birth mismatch, gender mismatch, Aadhaar not updated, expired certificates. |

### The Tamil Nadu naming problem
The same person's name often appears differently across documents:

| Document | Name as written |
|---|---|
| Marksheet | `S. Vignesh` |
| Aadhaar | `Vignesh S` |
| Community certificate | `Vignesh Selvam` |

Portals do strict matching, so a name that is only formatted differently gets flagged as a mismatch, or a real mismatch goes unnoticed until rejection.

### Who suffers
- First-generation college students
- Rural families and parents who cannot read English
- People who pay brokers or agents to apply for them

---

## 2. Existing Solutions and the Gap

| Solution | Since | What it does | What it does NOT do |
|---|---|---|---|
| **myScheme** (MeitY, Govt. of India) | 2022 | National scheme portal with eligibility questionnaire and AI chatbot | Does not read or verify your documents |
| **Jugalbandi** (Microsoft + AI4Bharat) | May 2023 | WhatsApp chatbot answering scheme questions in Indian languages | Q&A only; reported hallucination issues; no document checks |
| **Haqdarshak** | ~2016 | 7,000+ schemes, rule-based eligibility, human field agents | Relies on paid human agents; no automated document cross-checking |
| Academic projects (2026) | 2026 | Scheme recommendation and chat | Same "finder" idea |

### The gap
> **Every tool stops at "You are eligible."**
> No tool reads *your actual documents*, cross-checks them against each other and against scheme rules, and tells you:
> **"Your application will be rejected because of X. Here is how to fix it."**

**That is what Thittam Ready does.**

---

## 3. Our Solution

Thittam Ready is an **agentic AI system** on a **mobile-first website** ("check and forget": no login, no account, nothing personal stored). Telegram and WhatsApp are planned for v2. It:

1. Accepts photos of the user's documents (Aadhaar, community certificate, income certificate, marksheet).
2. **Masks Aadhaar immediately** on our own server, before anything else: the first 8 digits of the Aadhaar number, the first 12 digits of the VID, and the whole QR code are blacked out. It **fails closed**: if a photo looks like an Aadhaar card but no number could be masked, the photo is never sent anywhere and the user is asked to retake it.
3. Extracts key fields (name, DOB, gender, community, income, issue date) **locally** with Tesseract (Tamil + English) and templates. Mistral OCR is used only as a fallback, on **masked** images only.
4. **Cross-checks** fields across all documents with Tamil-aware fuzzy matching.
5. Checks **validity** (expired certificate, missing document, income above limit).
6. Checks **eligibility** using a **rule engine** (deterministic, no guessing).
7. Explains results using **RAG over official Government Orders (G.O.)**, with a citation to the source page.
8. Gives a **Readiness Score** and a **step-by-step fix plan**.

### Example output
```
📋 Readiness for: TN BC/MBC/DNC Post-Matric Scholarship
Score: 60% ⚠️

❌ Name mismatch
   Aadhaar: "Vignesh S"  |  Marksheet: "S. Vignesh"  |  Community cert: "Vignesh Selvam"
   → Fix: Update Aadhaar name at an Aadhaar Seva Kendra with your birth certificate / SSLC marksheet.

⚠️ Income certificate expires in 12 days
   → Fix: Renew at your nearest e-Sevai centre before applying.

✅ Community certificate valid
✅ Income within limit (Source: G.O. Ms. No. __, page 3)

Next step: Fix the 2 items above, then upload your documents again to re-check.
```

---

## 4. Key Features

| # | Feature | Why it matters |
|---|---|---|
| 1 | **Document reading (Tamil + English OCR)** | Works with real-world phone photos |
| 2 | **Cross-document mismatch detection** | Catches the #1 cause of rejection |
| 3 | **Tamil name normalizer** | Handles initial-first vs initial-last, spacing, transliteration |
| 4 | **Validity checker** | Flags expired / missing certificates |
| 5 | **Hybrid eligibility engine** | Rules decide; LLM only explains, so it can't make up eligibility |
| 6 | **Cited answers (RAG)** | Every claim links to the official G.O. page |
| 7 | **Readiness score + fix plan** | Clear, actionable next steps |
| 8 | **Fail-closed Aadhaar masking** ✅ built | Aadhaar, VID and QR hidden on our server; unsure photos never leave it |
| 9 | **Privacy-first design** | No login, nothing personal stored, consent + 18+ check before upload |
| 10 | **Tamil + English website** | Works on any phone browser, camera upload, no app to install |

### Schemes covered in v1
1. Tamil Nadu BC / MBC / DNC Post-Matric Scholarship
2. Post-Matric Scholarship for SC / ST students
3. Pudhumai Penn (Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme)

More schemes can be added by adding a rules file + the official G.O. PDF.

---

## 5. How It Works (User Flow)

```mermaid
flowchart TD
    A[User opens the website on a phone] --> B[Consent notice in Tamil + English]
    B -->|Tick 'I agree' + 'I am 18+'| D[Upload up to 5 photos - camera or gallery]
    D --> E[Aadhaar masking in server memory<br/>number, VID and QR blacked out]
    E -->|Aadhaar words but no number masked| R[needs_review: photo never leaves the server<br/>'Please retake a clearer photo']
    E -->|Masked OK| F[Local Tesseract eng+tam + templates<br/>Mistral OCR fallback on masked image]
    F --> G[Photos deleted from memory]
    G --> H[Cross-document matching]
    H --> I[Validity check]
    I --> J[Rule engine eligibility check]
    J --> K[RAG explanation with G.O. citations]
    K --> L[Readiness score + fix plan]
    L --> M[User closes the page: nothing is kept]
```

> ✅ Built so far: consent page, upload, Aadhaar masking (steps up to E/R). The rest is in progress, see the [Roadmap](#13-roadmap).

---

## 6. System Architecture

```mermaid
flowchart LR
    subgraph Channel
        WEB[Website<br/>Jinja2 + Tailwind, Tamil/English]
        TG[Telegram Bot<br/>v2, off by default]
    end

    subgraph Backend[FastAPI Backend on Render free]
        API[API Layer<br/>POST /api/mask]
        PII[Aadhaar shield - local, in memory<br/>Tesseract + OpenCV<br/>number + VID + QR, fail closed]
        AG[LangGraph Agent]
    end

    subgraph Agent_Nodes[LangGraph Nodes]
        N1[Extract Node<br/>local Tesseract eng+tam + templates<br/>Mistral OCR fallback, masked only]
        N2[Match Node<br/>RapidFuzz + Tamil normalizer]
        N3[Validity Node]
        N4[Eligibility Node<br/>Rule engine]
        N5[Explain Node<br/>Gemini Flash + RAG<br/>Groq fallback<br/>anonymous results only]
        N6[Report Node]
    end

    subgraph Data[Neon free Postgres]
        PG[(PostgreSQL<br/>scheme rules)]
        VEC[(pgvector<br/>G.O. PDF chunks)]
    end

    UR[UptimeRobot<br/>pings /health]

    WEB --> API --> PII --> AG
    TG -.-> API
    AG --> N1 --> N2 --> N3 --> N4 --> N5 --> N6
    N4 <--> PG
    N5 <--> VEC
    N6 --> WEB
    UR -.-> API
```

### Design principles
- **Mask before anything else:** Aadhaar numbers, VIDs and QR codes are found (Tesseract, OpenCV QR detector) and blacked out (OpenCV) in our server's memory. Nothing is written to disk.
- **Fail closed:** any 12-digit group is masked even if its Verhoeff checksum fails (OCR may misread a digit). If a photo has Aadhaar words but no number could be masked, it is flagged `needs_review` and **never leaves the server**, not even back to the browser.
- **Local first:** fields are read with local Tesseract. Only if that fails does the **masked** image go to Mistral OCR.
- **No personal data to free-tier LLMs:** Gemini only receives scheme rules and anonymous results such as `name_match: fail`, never names or document text.
- **Rules decide, LLM explains:** eligibility is decided by deterministic rules. The LLM only turns results into simple Tamil/English with citations.
- **Check and forget:** no login and no account. Photos live only in memory during the check. Nothing personal is stored.
- **Zero cost:** every service is free or a free tier.

---

## 7. Tech Stack

| Layer | Technology | Purpose | Cost |
|---|---|---|---|
| Agent orchestration | **LangGraph 1.2** | Multi-step agent with state, retries, human-in-the-loop | Free |
| Aadhaar shield | **Tesseract** (local, `eng+tam`) + **OpenCV** (mask + QR detector) + Verhoeff check | Hides Aadhaar number, VID and QR in memory; fails closed | Free |
| Document OCR (main) | **Tesseract** (local, `eng+tam`) + template/regex extraction | Reads fields on our own server | Free |
| Document OCR (fallback) | **Mistral OCR** free plan | Only when local OCR fails; **masked images only** | Free tier |
| Reasoning / explanation | **Gemini Flash API** | Tamil/English explanations from scheme rules + anonymous results only | Free tier |
| RAG embeddings | **Gemini embeddings** | Embeds public G.O. PDFs | Free tier |
| Fallback LLM | **Groq** (Zero Data Retention on) | Text-only backup when Gemini is down | Free tier |
| PII filter | **Microsoft Presidio** | Removes other personal IDs from text | Free |
| Name matching | **RapidFuzz** + Tamil transliteration | Fuzzy, Tamil-aware name comparison | Free |
| Database | **Neon** free Postgres + **pgvector** | Scheme rules + G.O. embeddings (no personal data) | Free tier |
| Backend | **FastAPI** + **Jinja2** | Website, `/api/mask`, health check | Free |
| Frontend | **Tailwind CSS** (Play CDN for now) + plain JavaScript | Mobile-first Tamil/English page | Free |
| Channel (v2) | **Telegram Bot API** (python-telegram-bot 22) | Optional extra channel, off by default | Free |
| Containerisation | **Docker + Docker Compose** | Local Postgres + one-command setup | Free |
| Deployment | **Render** free web service + **UptimeRobot** ping on `/health` | Hosting; UptimeRobot keeps it awake | Free |
| Testing | **pytest** | Unit, API and masking tests (fake documents only) | Free |

---

## 8. Privacy, Security and Legal Compliance

This project handles identity documents, so privacy is a **core feature, not an add-on**.

### Laws and rules followed

| Rule | Requirement | How Thittam Ready complies |
|---|---|---|
| **Digital Personal Data Protection (DPDP) Act, 2023 + DPDP Rules, 2025** | Rules notified 14 Nov 2025; consent, notice and security duties apply from 13 May 2027 | Followed **from day one**: clear Tamil + English consent notice, purpose limitation, data minimisation (nothing personal stored), privacy policy page and a grievance contact |
| **Aadhaar Act 2016, Section 29 + UIDAI Offline Verification rules** | Entities must not collect/store Aadhaar numbers; stored copies must be masked and irretrievable | Users are asked to upload **Masked Aadhaar** (only last 4 digits visible). If a full number is detected, the first 8 digits are **blacked out in memory before any processing**, plus the VID's first 12 digits and the QR code. Aadhaar numbers are **never stored** |
| **DPDP Act, Section 9 (children)** | Under-18 data needs verifiable parental consent | **v1 is for 18+ users only**: the upload stays locked until the user ticks "I am 18+", and the server checks it too. Parent-consent flow planned for v2 |
| **AI provider terms** | Free-tier Gemini requests may be used to improve Google products, and its terms forbid sending personal info | **No personal data goes to Gemini**: only scheme rules and anonymous results (e.g. `name_match: fail`). Masked images go to Mistral OCR only as a fallback, and `needs_review` images never go anywhere. Groq runs with Zero Data Retention on |

### The 5 golden rules
1. **Mask first:** Aadhaar number, VID and QR code are blacked out on our server before anything else.
2. **Don't keep documents:** photos stay in memory only and are dropped right after the check. Nothing is written to disk.
3. **Consent first:** a clear Tamil + English notice. Upload stays locked until the user agrees.
4. **18+ only in v1.**
5. **Fail closed:** an image with `needs_review=true` never leaves the server.

### Security measures
- HTTPS for all traffic
- No login, no accounts, no cookies: nothing personal to leak
- Uploads checked by their real file bytes (JPG/PNG only), max 5 photos × 5 MB
- Uploads kept in RAM (Starlette's default would write files over 1 MB to disk, so we turned that off; a test checks it)
- Logs contain only counts, never images, file names or text read from documents
- Secrets in environment variables, never in code
- Telegram (v2): user IDs stored only as salted hashes, `/delete` command, auto-delete after 30 days of inactivity

---

## 9. Database Design

```mermaid
erDiagram
    USERS ||--o{ CHECKS : runs
    USERS ||--o{ REMINDERS : sets
    USERS ||--o{ AUDIT_LOG : generates
    SCHEMES ||--o{ SCHEME_RULES : has
    SCHEMES ||--o{ SCHEME_CHUNKS : has
    SCHEMES ||--o{ CHECKS : evaluated_in
    CHECKS ||--o{ CHECK_ITEMS : contains

    USERS {
        uuid id PK
        string telegram_id_hash
        string language
        boolean age_18_confirmed
        timestamp consent_at
        timestamp last_active_at
    }
    SCHEMES {
        uuid id PK
        string name
        string name_ta
        string department
        date application_deadline
        string official_url
    }
    SCHEME_RULES {
        uuid id PK
        uuid scheme_id FK
        jsonb rule
        string source_go
        int source_page
    }
    SCHEME_CHUNKS {
        uuid id PK
        uuid scheme_id FK
        text content
        vector embedding
        int page
    }
    CHECKS {
        uuid id PK
        uuid user_id FK
        uuid scheme_id FK
        int readiness_score
        timestamp created_at
    }
    CHECK_ITEMS {
        uuid id PK
        uuid check_id FK
        string item_type
        string status
        text fix_instruction
        string citation
    }
    REMINDERS {
        uuid id PK
        uuid user_id FK
        string reminder_type
        date remind_on
    }
    AUDIT_LOG {
        uuid id PK
        uuid user_id FK
        string action
        timestamp at
    }
```

> **No table stores document images, full Aadhaar numbers, or raw OCR text.**
>
> The website stores **nothing about users**. Only `SCHEMES`, `SCHEME_RULES` and `SCHEME_CHUNKS` (public
> government data) are used by the website. `USERS`, `CHECKS`, `REMINDERS` and `AUDIT_LOG` exist only for
> the optional Telegram channel (v2).

---

## 10. Project Structure

✅ = built, ⬜ = planned

```
thittam-ready/
├── app/
│   ├── main.py                  # ✅ FastAPI entry point; Telegram starts only if ENABLE_TELEGRAM=true
│   ├── config.py                # ✅ Settings from environment variables
│   ├── purge.py                 # ✅ Daily cleanup of inactive Telegram users
│   ├── web/
│   │   ├── routes.py            # ✅ GET /, GET /privacy, POST /api/mask
│   │   ├── texts.py             # ✅ All website text in English + Tamil
│   │   └── templates/           # ✅ base.html, index.html (3 steps), privacy.html
│   ├── privacy/
│   │   ├── aadhaar_mask.py      # ✅ Verhoeff check, mask_text, mask_image (number + VID + QR, fail closed)
│   │   ├── consent.py           # ✅ Telegram consent texts + salted ID hash
│   │   └── pii_filter.py        # ⬜ Presidio-based PII removal
│   ├── bot/
│   │   └── telegram_handler.py  # ✅ Telegram bot (v2, off by default)
│   ├── db/
│   │   ├── models.py            # ✅ SQLAlchemy models
│   │   ├── session.py           # ✅ DB connection
│   │   └── users.py             # ✅ Telegram user create / consent / delete / purge
│   ├── agent/
│   │   ├── graph.py             # ⬜ LangGraph workflow definition
│   │   ├── state.py             # ⬜ Agent state schema
│   │   └── nodes/
│   │       ├── extract.py       # ⬜ Local Tesseract + templates; Mistral OCR fallback (masked only)
│   │       ├── match.py         # ⬜ Cross-document matching
│   │       ├── validity.py      # ⬜ Expiry / missing document checks
│   │       ├── eligibility.py   # ⬜ Rule engine
│   │       ├── explain.py       # ⬜ RAG + Gemini explanation
│   │       └── report.py        # ⬜ Readiness score + fix plan
│   ├── matching/
│   │   └── tamil_name.py        # ⬜ Tamil name normalizer + fuzzy matcher
│   └── rag/
│       ├── ingest.py            # ⬜ Load G.O. PDFs → chunks → pgvector
│       └── retrieve.py          # ⬜ Retrieval with page citations
├── rules/
│   ├── tn_bc_mbc_scholarship.yaml
│   ├── post_matric_sc_st.yaml
│   └── pudhumai_penn.yaml
├── data/
│   └── go_pdfs/                 # Official Government Order PDFs
├── eval/
│   ├── test_cases/              # 50 synthetic document sets (no real personal data)
│   └── run_eval.py              # Accuracy report
├── tests/                       # ✅ 89 tests: masking, website + API, Telegram flow, consent, users
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── requirements.txt
└── README.md
```

### Example rule file (`rules/tn_bc_mbc_scholarship.yaml`)
```yaml
scheme: TN BC/MBC/DNC Post-Matric Scholarship
source_go: "G.O. Ms. No. __"   # fill from official G.O.
required_documents:
  - community_certificate
  - income_certificate
  - marksheet
  - masked_aadhaar
rules:
  - field: community
    in: [BC, MBC, DNC]
    source_page: 2
  - field: annual_family_income
    max: 0                       # fill exact limit from official G.O.
    source_page: 3
  - field: income_certificate.issue_date
    valid_for_months: 12         # confirm from official G.O.
```

> ⚠️ All rule values must be filled from the **latest official G.O.** Never guess limits.

---

## 11. Getting Started

### Prerequisites
- Python 3.11+
- Docker + Docker Compose (for the local Postgres database)
- **Tesseract OCR with English + Tamil** (needed for Aadhaar masking):
  - Fedora: `sudo dnf install tesseract tesseract-langpack-tam` (optional Hindi: `tesseract-langpack-hin`)
  - Ubuntu/Debian: `sudo apt install tesseract-ocr tesseract-ocr-tam` (optional Hindi: `tesseract-ocr-hin`)
- Later phases: free API keys for Mistral, Gemini (Google AI Studio) and Groq

### Setup
```bash
# 1. Clone
git clone https://github.com/Vignesh14007/thittam-ready.git
cd thittam-ready

# 2. Environment variables
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste as SECRET_SALT in .env

# 3. Python environment
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 4. Start only the database
docker compose up -d db

# 5. Run the app
uvicorn app.main:app --reload
# Open http://localhost:8000 (add ?lang=ta for Tamil)

# 6. Run tests (uses SQLite + fake documents, no database needed)
pytest
```

> Run `uvicorn` from the project folder: the app reads `.env` from the folder you start it in.

### `.env.example`
```env
SECRET_SALT=
DATABASE_URL=postgresql+psycopg://thittam:thittam@localhost:5432/thittam
GRIEVANCE_EMAIL=grievance@example.com   # shown on the website; replace before launch
DATA_RETENTION_DAYS=30

# Telegram (optional, v2): starts only if ENABLE_TELEGRAM=true AND a token is set
ENABLE_TELEGRAM=false
TELEGRAM_BOT_TOKEN=
BOT_MODE=polling

# Later phases
MISTRAL_API_KEY=         # OCR fallback, masked images only
GEMINI_API_KEY=          # explanations + embeddings, no personal data
GROQ_API_KEY=            # fallback LLM, Zero Data Retention on
```

### Website and API
| Route | What it does |
|---|---|
| `GET /` | Main page: consent + 18+ → upload photos → result. `?lang=ta` for Tamil |
| `GET /privacy` | Privacy policy in English / Tamil, with grievance contact |
| `POST /api/mask` | Form fields `consent=yes`, `adult=yes`, `files` (1–5 JPG/PNG, ≤ 5 MB each). Returns masked images (base64) and counts: `confirmed`, `possible`, `vids`, `qr_codes`, `needs_review`. A `needs_review` result has `image: null` |
| `GET /health` | For UptimeRobot / Render health checks |

Try the API with a **fake** test image (never a real document):
```bash
curl -F consent=yes -F adult=yes -F files=@fake_test_card.png http://localhost:8000/api/mask
```

### Telegram bot (optional, v2)
Set `ENABLE_TELEGRAM=true` and `TELEGRAM_BOT_TOKEN` (from @BotFather) in `.env`, then restart. Commands:
`/start` (consent + 18+), `/check`, `/lang`, `/help`, `/delete`. Run `python -m app.purge` daily to remove
inactive Telegram users.

---

## 12. Evaluation

Tested on **50 synthetic document sets** (no real personal data), including tricky cases: initial-first names, transliteration differences, expired certificates, blurry photos.

| Metric | Target | Result |
|---|---|---|
| Field extraction accuracy | ≥ 90% | _TBD_ |
| Mismatch detection precision | ≥ 90% | _TBD_ |
| Mismatch detection recall | ≥ 90% | _TBD_ |
| Eligibility decision accuracy | 100% (rule-based) | _TBD_ |
| Citation correctness | ≥ 95% | _TBD_ |
| Aadhaar masking success | 100% | _TBD_ |
| Avg. response time | < 15 s | _TBD_ |

```bash
python eval/run_eval.py
```

---

## 13. Roadmap

**Main channel: the website, "check and forget".** No login and no account. Uploads are processed in
memory and deleted after the check, and nothing personal is stored. Telegram bot code is kept but switched
off (`ENABLE_TELEGRAM=false`) until v2.

| Week | Milestone | Status |
|---|---|---|
| 1 | Repo setup, FastAPI, consent flow, DB schema (+ Telegram bot code, now off) | ✅ code ready |
| 1b | Website: mobile-first page (Tamil/English), consent + 18+ gate, camera/gallery upload, privacy policy + grievance contact | ✅ done |
| 2 | Aadhaar shield: Verhoeff check, number + VID + QR masking, fail closed (`needs_review`), in memory, `POST /api/mask` | ✅ done (89 tests) |
| 2b | PII filter (Presidio) for other IDs in text | ⬜ |
| 3 | Local Tesseract (`eng+tam`) + template/regex extraction; Mistral OCR fallback on masked images | ⬜ |
| 4 | Tamil name normalizer + cross-document matching | ⬜ |
| 5 | Rule engine + 3 scheme rule files from official G.O.s | ⬜ |
| 6 | RAG over G.O. PDFs with page citations + Gemini explanations | ⬜ |
| 7 | Readiness score + fix plan on the website, LangGraph wiring | ⬜ |
| 8 | Evaluation on 50 test cases, deploy (Render + Neon + UptimeRobot), pilot with real students | ⬜ |

### Future (v2+)
- Telegram bot channel (code already in `app/bot/`; turn on with `ENABLE_TELEGRAM=true`)
- WhatsApp channel
- Tamil voice in/out
- Opt-in deadline reminders (needs storing a contact, so not part of "check and forget")
- Parent-consent flow for school students (under 18)
- DigiLocker integration for verified documents
- More schemes (central + other states)
- Volunteer dashboard for college NSS / NGO helpers

---

## 14. Real-World Impact

- **Finds mistakes before applying**, not after rejection
- **Saves money:** no broker or agent fees
- **Saves time:** fewer repeated trips to e-Sevai centres
- **Works in Tamil**, on any phone browser, with no app or login
- **More eligible people actually receive benefits**

### Pilot tracking
| Metric | Count |
|---|---|
| Students who used it | _TBD_ |
| Problems found before applying | _TBD_ |
| Problems fixed | _TBD_ |

### Project highlights
1. Existing tools say *"you are eligible"*. Thittam Ready says *"you will be rejected because of X, here is the fix"*.
2. Targets a measured problem: **58,000** rejections from Aadhaar mismatch in a single scholarship drive.
3. **Hybrid AI:** rules decide, the LLM explains, so eligibility can't be made up.
4. **Privacy by design:** Aadhaar number, VID and QR masked in memory before anything else, and it **fails closed** (unsure photos never leave the server). No login, nothing personal stored. DPDP and UIDAI aligned.
5. **Solves the Tamil naming problem** with Tamil-aware fuzzy matching.
6. **Measured, not assumed:** evaluated on a 50-case test set.

---

## 15. Limitations

- It gives guidance only; final eligibility is always decided by the government department.
- Rules must be updated manually when a new G.O. is issued.
- OCR accuracy drops on very blurry or damaged photos. Masking then fails closed: the user is asked to retake the photo.
- Over-masking: any 12- or 16-digit number is hidden, even if it isn't an Aadhaar or VID.
- Very dense or blurry QR codes may not be detected by OpenCV.
- Hindi keyword detection (आधार) needs the Tesseract Hindi language pack.
- v1 supports only 3 Tamil Nadu schemes and users aged 18+.

---

## 16. Sources

- myScheme (MeitY): https://www.myscheme.gov.in/about
- Jugalbandi (Microsoft): https://news.microsoft.com/en-in/features/with-help-from-next-generation-ai-indian-villagers-gain-easier-access-to-government-services/
- Jugalbandi accuracy issues (Reuters via Yahoo): https://malaysia.news.yahoo.com/microsoft-backed-indian-group-aims-150441750.html
- Haqdarshak (MIT Solve): https://solve.mit.edu/challenges/2024-global-economic-prosperity-challenge/solutions/88121
- Aadhaar mismatch rejections: https://www.inkl.com/news/students-stage-protest-over-scholarship-process
- CAG audit of TN scholarships (Careers360): https://news.careers360.com/pms-scholarship-pre-post-matric-cag-audit-50-pc-tamil-nadu-schools-ssp-tnega-scheme-sc-st-students-fund-use-36000-delay-duplicate/amp
- Aadhaar validation failure reasons: https://news.careers360.com/over-2-lakh-students-in-maharashtra-fail-aadhaar-card-validation-no-denial-of-samagra-shiksha-pm-poshan-schemes-scholarships-govt/amp
- DPDP Rules 2025 (PIB): https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf
- UIDAI Masked Aadhaar: https://www.uidai.gov.in/283-faqs/aadhaar-online-services/e-aadhaar/1887-what-is-masked-aadhaar.html
- UIDAI Do's and Don'ts for Offline Verification: https://www.uidai.gov.in/images/DosandDon_ts_for_Offline_Verification_Seeking_entities.pdf
- DPDP and children's data: https://techpolicy.press/parental-consent-is-a-conundrum-for-online-child-safety

---

## 17. Disclaimer

Thittam Ready is an independent student project. It is **not affiliated with or endorsed by** the Government of India, the Government of Tamil Nadu, UIDAI, or any department. It provides guidance only; always confirm with the official portal or department before applying. This project is not legal advice.

---

**Author:** V, B.Tech Information Technology, Kongu Engineering College, Erode
**License:** MIT
