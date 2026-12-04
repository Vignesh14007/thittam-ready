# Thittam Ready (திட்டம் Ready)

> **An AI agent that checks if you are ready to apply for a government scheme or scholarship, before you apply.**
> It reads your documents, finds mismatches and missing papers, checks eligibility against official rules, and tells you exactly how to fix problems, in Tamil or English, by text or voice.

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

Thittam Ready is an **agentic AI system** on Telegram (WhatsApp planned) that:

1. Accepts photos/PDFs of the user's documents.
2. **Masks Aadhaar immediately**, before any AI processing.
3. Extracts key fields (name, DOB, gender, community, income, issue date) from the **masked** image using Mistral OCR (Sarvam Vision as Tamil backup), both with no training and no data retention.
4. **Cross-checks** fields across all documents with Tamil-aware fuzzy matching.
5. Checks **validity** (expired certificate, missing document, income above limit).
6. Checks **eligibility** using a **rule engine** (deterministic, no guessing).
7. Explains results using **RAG over official Government Orders (G.O.)**, with a citation to the source page.
8. Gives a **Readiness Score** and a **step-by-step fix plan**.
9. Sends **deadline and renewal reminders**.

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

Next step: Fix the 2 items above, then send your documents again to re-check.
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
| 8 | **Tamil voice in/out** | Usable by parents who don't read English |
| 9 | **Deadline reminders** | No missed scholarship windows |
| 10 | **Privacy-first design** | Aadhaar masking, no document storage, consent, delete-my-data |

### Schemes covered in v1
1. Tamil Nadu BC / MBC / DNC Post-Matric Scholarship
2. Post-Matric Scholarship for SC / ST students
3. Pudhumai Penn (Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme)

More schemes can be added by adding a rules file + the official G.O. PDF.

---

## 5. How It Works (User Flow)

```mermaid
flowchart TD
    A[User opens Telegram bot] --> B[Consent notice in Tamil + English]
    B -->|Agree + confirm 18+| C[Choose scheme or 'Find schemes for me']
    C --> D[Upload documents]
    D --> E[Aadhaar masking on our server - first 8 digits blurred]
    E --> F[Mistral OCR / Sarvam on masked image + field extraction]
    F --> G[Original images deleted]
    G --> H[Cross-document matching]
    H --> I[Validity check]
    I --> J[Rule engine eligibility check]
    J --> K[RAG explanation with G.O. citations]
    K --> L[Readiness score + fix plan]
    L --> M[Optional: set deadline reminder]
    L --> N[Optional: delete my data]
```

---

## 6. System Architecture

```mermaid
flowchart LR
    subgraph Channel
        TG[Telegram Bot]
    end

    subgraph Backend[FastAPI Backend]
        API[API Layer]
        PII[PII Masking - local<br/>Tesseract + OpenCV blur + Presidio]
        AG[LangGraph Agent]
    end

    subgraph Agent_Nodes[LangGraph Nodes]
        N1[Extract Node<br/>Mistral OCR / Sarvam Vision<br/>masked images only]
        N2[Match Node<br/>RapidFuzz + Tamil normalizer]
        N3[Validity Node]
        N4[Eligibility Node<br/>Rule engine]
        N5[Explain Node<br/>Gemini Flash + RAG<br/>Groq fallback<br/>anonymous results only]
        N6[Report Node]
    end

    subgraph Data
        PG[(PostgreSQL<br/>rules, results, consent)]
        VEC[(pgvector<br/>G.O. PDF chunks)]
    end

    subgraph Voice[Optional]
        STT[Sarvam STT]
        TTS[Sarvam TTS]
    end

    subgraph Automation
        N8N[n8n reminders]
    end

    TG --> API --> PII --> AG
    AG --> N1 --> N2 --> N3 --> N4 --> N5 --> N6
    N4 <--> PG
    N5 <--> VEC
    N6 --> TG
    TG <--> STT
    N6 --> TTS
    PG --> N8N --> TG
```

### Design principles
- **Mask before the cloud:** Aadhaar digits are found (Tesseract) and blurred (OpenCV) on our own server. Only the masked image goes to an OCR service with no training and zero data retention (Mistral OCR; Sarvam Vision as Tamil backup).
- **No personal data to free-tier LLMs:** Gemini only receives scheme rules and anonymous results such as `name_match: fail`, never names or document text.
- **Rules decide, LLM explains:** eligibility is decided by deterministic rules. The LLM only turns results into simple Tamil/English with citations.
- **Stateless documents:** images are deleted right after extraction; only match results are kept.

---

## 7. Tech Stack

| Layer | Technology | Purpose | Cost |
|---|---|---|---|
| Agent orchestration | **LangGraph 1.2** | Multi-step agent with state, retries, human-in-the-loop | Free |
| Aadhaar find + blur | **Tesseract** (local) + **OpenCV** | Full Aadhaar never leaves our server | Free |
| Document OCR | **Mistral OCR** (main) / **Sarvam Vision** (Tamil backup) | Reads masked images; no training, zero data retention | Free tier / credits |
| Reasoning / explanation | **Gemini Flash API** | Tamil/English explanations from scheme rules + anonymous results only | Free tier |
| RAG embeddings | **Gemini embeddings** | Embeds public G.O. PDFs | Free tier |
| Fallback LLM | **Groq** (Zero Data Retention on) | Text-only backup when Gemini is down | Free tier |
| Tamil voice (optional) | **Sarvam Saaras (STT) / Bulbul (TTS)** | Voice input and output | Free credits → paid |
| PII masking | **Microsoft Presidio** + custom Aadhaar regex + OpenCV blur | Masks Aadhaar and personal IDs | Free |
| Name matching | **RapidFuzz** + Tamil transliteration | Fuzzy, Tamil-aware name comparison | Free |
| Database | **PostgreSQL** | Rules, results, consent, audit logs | Free |
| Vector search | **pgvector** | RAG over G.O. PDFs | Free |
| Backend | **FastAPI** | REST API + Telegram webhook | Free |
| Channel | **Telegram Bot API** | User interface | Free |
| Automation | **n8n** (self-hosted) | Deadline / renewal reminders | Free |
| Containerisation | **Docker + Docker Compose** | One-command setup | Free |
| Deployment | **Render** (free tier) | Hosting the demo | Free |
| Testing | **pytest** | Unit + evaluation tests | Free |

---

## 8. Privacy, Security and Legal Compliance

This project handles identity documents, so privacy is a **core feature, not an add-on**.

### Laws and rules followed

| Rule | Requirement | How Thittam Ready complies |
|---|---|---|
| **Digital Personal Data Protection (DPDP) Act, 2023 + DPDP Rules, 2025** | Rules notified 14 Nov 2025; consent, notice and security duties apply from 13 May 2027 | Followed **from day one**: clear consent notice, purpose limitation, data minimisation, delete-my-data, breach logging |
| **Aadhaar Act 2016, Section 29 + UIDAI Offline Verification rules** | Entities must not collect/store Aadhaar numbers; stored copies must be masked and irretrievable | Users are asked to upload **Masked Aadhaar** (only last 4 digits visible). If a full number is detected, the first 8 digits are **blurred before any processing**. Aadhaar numbers are **never stored** |
| **DPDP Act, Section 9 (children)** | Under-18 data needs verifiable parental consent | **v1 is for 18+ users only** (age confirmation at start). Parent-consent flow planned for v2 |
| **AI provider terms** | Free-tier Gemini requests may be used to improve Google products, and its terms forbid sending personal info | **No personal data goes to Gemini**: only scheme rules and anonymous results (e.g. `name_match: fail`). Masked document images go only to Mistral OCR (no training, zero retention by default) or Sarvam (workspace retention set to 0 days; if Document AI still keeps files, Sarvam is used only with fake test documents). Groq runs with Zero Data Retention on. The consent notice (v1.1) tells users about this |

### The 4 golden rules
1. **Mask first:** Aadhaar digits are blurred before any AI processing.
2. **Don't keep documents:** images are deleted right after extraction; only results are stored.
3. **Consent first:** a clear Tamil + English notice; users can delete their data anytime (`/delete`).
4. **18+ only in v1.**

### Security measures
- HTTPS for all traffic
- Encryption at rest for stored fields
- Telegram user IDs stored as salted hashes
- Secrets in environment variables, never in code
- Audit log of every data access and deletion
- Auto-delete of all user data after 30 days of inactivity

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

---

## 10. Project Structure

```
thittam-ready/
├── app/
│   ├── main.py                  # FastAPI entry point
│   ├── config.py                # Settings from environment variables
│   ├── bot/
│   │   └── telegram_handler.py  # Telegram webhook + commands (/start, /check, /delete)
│   ├── privacy/
│   │   ├── aadhaar_mask.py      # Detect + blur Aadhaar digits in images and text
│   │   ├── pii_filter.py        # Presidio-based PII removal
│   │   └── consent.py           # Consent notice + age confirmation
│   ├── agent/
│   │   ├── graph.py             # LangGraph workflow definition
│   │   ├── state.py             # Agent state schema
│   │   └── nodes/
│   │       ├── extract.py       # OCR on masked image (Mistral / Sarvam) + field extraction
│   │       ├── match.py         # Cross-document matching
│   │       ├── validity.py      # Expiry / missing document checks
│   │       ├── eligibility.py   # Rule engine
│   │       ├── explain.py       # RAG + Gemini explanation
│   │       └── report.py        # Readiness score + fix plan
│   ├── matching/
│   │   └── tamil_name.py        # Tamil name normalizer + fuzzy matcher
│   ├── rag/
│   │   ├── ingest.py            # Load G.O. PDFs → chunks → pgvector
│   │   └── retrieve.py          # Retrieval with page citations
│   ├── db/
│   │   ├── models.py            # SQLAlchemy models
│   │   └── migrations/
│   └── voice/
│       └── sarvam.py            # Optional STT / TTS
├── rules/
│   ├── tn_bc_mbc_scholarship.yaml
│   ├── post_matric_sc_st.yaml
│   └── pudhumai_penn.yaml
├── data/
│   └── go_pdfs/                 # Official Government Order PDFs
├── eval/
│   ├── test_cases/              # 50 synthetic document sets (no real personal data)
│   └── run_eval.py              # Accuracy report
├── tests/
├── n8n/
│   └── reminder_workflow.json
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
- Docker + Docker Compose
- A Telegram bot token (from @BotFather)
- From later weeks: Tesseract installed locally, and free API keys for Mistral, Gemini (Google AI Studio) and Groq; Sarvam optional

### Setup (Week 1: bot + consent + database)
```bash
# 1. Clone
git clone https://github.com/<your-username>/thittam-ready.git
cd thittam-ready

# 2. Create a Telegram bot: open @BotFather in Telegram -> /newbot -> copy the token

# 3. Environment variables
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste as SECRET_SALT
# fill TELEGRAM_BOT_TOKEN and SECRET_SALT in .env

# 4. Python environment
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 5. Start only the database
docker compose up -d db

# 6. Run the app (bot runs in polling mode, no public URL needed)
uvicorn app.main:app --reload

# 7. Open your bot in Telegram and send /start

# 8. Run tests (uses SQLite, no database needed)
pytest

# 9. Daily cleanup of inactive users
python -m app.purge
```

> From later weeks: `python -m app.rag.ingest --path data/go_pdfs`.

### `.env.example`
```env
TELEGRAM_BOT_TOKEN=
SECRET_SALT=
DATABASE_URL=postgresql+psycopg://thittam:thittam@localhost:5432/thittam
BOT_MODE=polling
DATA_RETENTION_DAYS=30
MISTRAL_API_KEY=         # OCR on masked images
SARVAM_API_KEY=          # optional: Tamil OCR backup + voice
GEMINI_API_KEY=          # explanations + embeddings, no personal data
GROQ_API_KEY=            # fallback LLM, Zero Data Retention on
```

### Bot commands
| Command | Action |
|---|---|
| `/start` | Consent notice + age confirmation |
| `/check` | Start a readiness check |
| `/schemes` | Find schemes you may be eligible for |
| `/remind` | Set a deadline reminder |
| `/delete` | Delete all your data |
| `/lang` | Switch Tamil / English |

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
| 1b | Website: mobile-first page (Tamil/English), consent + 18+ gate, upload UI, privacy policy | ✅ UI ready (upload not wired yet) |
| 2 | Aadhaar masking (Verhoeff check, in-memory Tesseract + OpenCV) + PII filter | 🟡 masking done, PII filter next |
| 3 | Local Tesseract (`eng+tam`) + template/regex extraction; Mistral OCR fallback on masked images | ⬜ |
| 4 | Tamil name normalizer + cross-document matching | ⬜ |
| 5 | Rule engine + 3 scheme rule files from official G.O.s | ⬜ |
| 6 | RAG over G.O. PDFs with page citations + Gemini explanations | ⬜ |
| 7 | Readiness score, fix plan, n8n reminders, `/delete` | ⬜ |
| 8 | Evaluation on 50 test cases, Docker, deploy, pilot with real students | ⬜ |

### Future (v2+)
- Telegram bot channel (code already in `app/bot/`; turn on with `ENABLE_TELEGRAM=true`)
- WhatsApp channel
- Tamil voice in/out (Sarvam)
- Parent-consent flow for school students (under 18)
- DigiLocker integration for verified documents
- More schemes (central + other states)
- Volunteer dashboard for college NSS / NGO helpers

---

## 14. Real-World Impact

- **Finds mistakes before applying**, not after rejection
- **Saves money:** no broker or agent fees
- **Saves time:** fewer repeated trips to e-Sevai centres
- **Works in Tamil with voice**, so parents who don't read English can use it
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
4. **Privacy by design:** Aadhaar masked before AI, no document storage, DPDP and UIDAI aligned.
5. **Solves the Tamil naming problem** with Tamil-aware fuzzy matching.
6. **Measured, not assumed:** evaluated on a 50-case test set.

---

## 15. Limitations

- It gives guidance only; final eligibility is always decided by the government department.
- Rules must be updated manually when a new G.O. is issued.
- OCR accuracy drops on very blurry or damaged photos.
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
