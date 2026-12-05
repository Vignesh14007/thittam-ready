# Thittam Ready (திட்டம் Ready)

🌐 **Live demo:** https://thittam-ready.onrender.com

> **Note:** Free hosting: the first load may take up to a minute if the server was idle. Use only fake/sample documents to try it.

**Deployment:** Render (free) + Neon Postgres (Singapore) + UptimeRobot monitoring.

> **Check your documents before you apply for a Tamil Nadu scholarship.**
> Upload photos of your Aadhaar, community certificate, income certificate and marksheet. Thittam Ready finds
> name / date-of-birth / gender mismatches and missing papers, checks eligibility against official government
> rules, and gives a readiness score with a step-by-step fix plan in Tamil or English. No login, nothing stored.

![status](https://img.shields.io/badge/status-pilot%20ready-blue)
![python](https://img.shields.io/badge/python-3.11+-blue)
![tests](https://img.shields.io/badge/tests-437%20passing-brightgreen)
![cost](https://img.shields.io/badge/running%20cost-%E2%82%B90-brightgreen)
![license](https://img.shields.io/badge/license-MIT-green)

## Screenshots

Phone (360 px wide), with fake sample documents only:

<p>
  <img src="docs/screenshots/phone-start-en.png" alt="First screen in English: one-line promise, trust badges and the 4-step progress bar" width="240">
  <img src="docs/screenshots/phone-start-ta.png" alt="First screen in Tamil" width="240">
  <img src="docs/screenshots/phone-report-en.png" alt="Report: status card with readiness score, then numbered fix-plan cards" width="240">
</p>

Desktop report: [docs/screenshots/desktop-report-en.png](docs/screenshots/desktop-report-en.png)

---

## Contents

1. [The problem](#1-the-problem)
2. [What exists and the gap](#2-what-exists-and-the-gap)
3. [What Thittam Ready does](#3-what-thittam-ready-does)
4. [Architecture](#4-architecture)
5. [Privacy design](#5-privacy-design)
6. [Official rules and `needs_confirmation`](#6-official-rules-and-needs_confirmation)
7. [Evaluation](#7-evaluation)
8. [Zero-cost stack](#8-zero-cost-stack)
9. [Run it locally](#9-run-it-locally)
10. [Deploy (Render + Neon)](#10-deploy-render--neon)
11. [Limitations](#11-limitations)
12. [Roadmap](#12-roadmap)
13. [Sources and disclaimer](#13-sources-and-disclaimer)

---

## 1. The problem

Many eligible students lose scholarships **because of small document mistakes, not because they are ineligible.**

| Evidence | Detail |
|---|---|
| Aadhaar mismatch rejections | In one scholarship drive, around **58,000 of 8.5 lakh+ applicants were rejected** because their Aadhaar details did not match the application |
| Missing certificates (Tamil Nadu) | A CAG audit of **9,076** TN scholarship applications found **2,569 (28%) lacked the required income or community certificate** |
| Common causes | Name spelling, date of birth, gender mismatch; expired or missing certificates |

Tamil names make this worse. One student can be `S. Vignesh` on the marksheet, `VIGNESH S` on Aadhaar and
`விக்னேஷ் செ` on the community certificate. Portals match strictly, so harmless differences get flagged and
real mismatches are found only after rejection.

## 2. What exists and the gap

| Tool | What it does | What it does not do |
|---|---|---|
| **myScheme** (MeitY) | Scheme finder + eligibility questions | Does not read your documents |
| **Jugalbandi** (Microsoft + AI4Bharat) | Scheme Q&A chatbot in Indian languages | No document checks |
| **Haqdarshak** | Rule-based eligibility + paid field agents | No automated document cross-checking |

**Every tool stops at "you are eligible".** None reads *your* documents, cross-checks them and says
*"this will be rejected because of X; here is how to fix it"*. That is the gap Thittam Ready fills.

## 3. What Thittam Ready does

**Channel: a mobile-first website, "check and forget".** No login, no account, no cookies. Tick two boxes
(consent + "I am 18 or older"), upload up to 5 photos, confirm what was read, get the report, close the page.
Telegram bot code exists in `app/bot/` but is **off** (v2).

1. **Masks Aadhaar first**, on our server, in memory: the first 8 digits of the number, the first 12 of a VID
   and the whole QR code are blacked out. Unsure photos **fail closed**: they never leave the server.
2. **Reads the documents locally** with Tesseract (`eng+tam`) + per-document templates: document type, name,
   DOB, gender, community, income, issue date.
3. **You confirm** the details on an editable form (human-in-the-loop). Edits stay in your browser.
4. **Cross-checks** names (Tamil-aware), DOB and gender across documents; finds missing documents.
5. **Checks eligibility** with a deterministic rule engine. Every rule cites an official `*.gov.in` page.
6. **Explains** the result with Gemini + RAG over the saved official texts. Gemini sees only anonymous codes.
7. **Report:** readiness score, status, and a fix plan (❌ → ⚠️ → to confirm) in English + Tamil, each step
   with an official link. "Print / Save as PDF" and "Add deadline to calendar" (`.ics`) are made in the browser.

**Schemes in v1:** TN BC/MBC/DNC Post-Matric Scholarship · Post-Matric Scholarship for SC/ST · Pudhumai Penn.

## 4. Architecture

One FastAPI app, two **LangGraph** runs. The user checks the details *between* them, so there is no
LangGraph checkpointer: it would keep names on the server while the user reads the form. The confirmed
details live only in the browser, which sends them back for Run B.

```mermaid
flowchart TD
    U([Phone browser<br/>consent + 18+ ticked]) -->|"POST /api/extract<br/>≤5 JPG/PNG, kept in RAM"| M

    subgraph A["Run A · once per photo"]
        M["mask<br/>Tesseract eng+tam+hin + OpenCV<br/>Aadhaar · VID · QR blacked out"]
        M -->|needs_review| R["retake<br/>photo never leaves the server"]
        M --> X["extract<br/>doc type + fields from the same OCR text"]
        X -->|"low confidence, not Aadhaar,<br/>cloud OCR switched on"| C["Mistral OCR<br/>masked image only"]
        X --> F["editable form"]
        C --> F
    end

    F -->|"user confirms<br/>(edits stay in the browser)"| B0

    subgraph B["Run B · POST /api/report (JSON, no images)"]
        B0["compare<br/>name · DOB · gender"] --> B1["validity<br/>missing · expiry"]
        B1 --> B2["eligibility<br/>rule engine, rules/*.yaml"]
        B2 --> B3["explain<br/>Gemini + pgvector RAG<br/>anonymous codes only"]
        B3 --> B4["report<br/>score · status · fix plan"]
    end

    B4 --> P([Page shows report<br/>with the user's own values added locally])
    B3 <-.->|public G.O. text only| N[("Neon Postgres + pgvector<br/>Singapore")]
    R --> P
```

**Hosting:** Render free web service (Docker, Singapore, 1 worker) · Neon free Postgres (Singapore) ·
UptimeRobot pings `/health` every 5 minutes so the free instance doesn't sleep.

| Endpoint | Purpose |
|---|---|
| `GET /`, `GET /privacy` | Page and privacy policy (`?lang=ta` for Tamil) |
| `POST /api/extract` | Run A. Form: `consent=yes`, `adult=yes`, `files` (1–5 JPG/PNG, ≤5 MB each) |
| `POST /api/report` | Run B. JSON of confirmed fields + page answers (course level, college type …) |
| `GET /health` | Render health check + UptimeRobot |

**Score:** 100 − 25 per ❌ − 10 per ⚠️ (an *unknown* rule costs nothing; any *not eligible* → 0 with a banner).
**Status:** not_eligible › fix_needed › check_needed › to_confirm › ready.

### Code map

```
app/
  agent/graph.py, final_report.py   LangGraph Run A + Run B, score, status, fix plan
  privacy/aadhaar_mask.py           Verhoeff check, number/VID/QR masking, the only OCR run
  extract/                          doctype.py, fields.py (templates), pipeline.py, cloud_ocr.py (Mistral, off)
  matching/                         tamil_name.py (normaliser + RapidFuzz), compare.py, validity.py
  eligibility/                      engine.py (rule engine), messages.py (EN/TA static texts)
  rag/                              store.py (chunks + pgvector), gemini.py, ingest.py, explain.py
  web/                              routes.py, texts.py (EN + TA), ratelimit.py, templates/
  bot/, db/users.py, purge.py       Telegram v2 only (off)
rules/*.yaml, rules/sources.md      scheme rules with official quotes; list of every source
data/go_pdfs/*.txt                  saved official texts (RAG + quote checks)
eval/                               fake-document generator + 3 evaluation scripts
```

## 5. Privacy design

| Rule | How it is enforced |
|---|---|
| **Mask first** (Aadhaar Act s.29, UIDAI rules) | Every 4-4-4 / 12-digit group is masked even if the Verhoeff checksum fails; 16-digit VIDs lose 12 digits; QR codes are fully blacked out. The full number never leaves the server |
| **Fail closed** | Aadhaar words but no number masked → `needs_review`: the image goes nowhere, not even back to the browser |
| **Aadhaar never goes to the cloud** | Mistral OCR gets only masked community / income / marksheet images with `needs_review=false`. Aadhaar, `unknown` documents and any page with an Aadhaar word are never sent |
| **Nothing stored** | Uploads are kept in RAM (Starlette's spill-to-disk is turned off; a test fails if anything touches disk). No table holds images, Aadhaar numbers, names or OCR text |
| **Gemini gets codes, not people** | Only `anonymous_facts` (e.g. `income: unknown`) + official rule text. Tests check no name, DOB or income reaches it. Any error → static text |
| **No tracing** | LangSmith tracing is forced off; logs hold step names, timings and counts only |
| **Consent + 18+** | DPDP Act 2023 + Rules 2025 followed now (main duties apply from 13 May 2027). Upload stays locked until both boxes are ticked; the server checks too. Under-18 needs parental consent → v2 |
| **Abuse limit** | 10 uploads / 10 min per IP, keyed by an HMAC whose key changes on every restart (RAM only) |

**Where data is processed** (also on the privacy page, EN + TA): Render server in Singapore (photos, in memory) ·
Neon in Singapore (public rule text only) · Mistral OCR, France (fallback, masked non-Aadhaar images, off by
default) · Google Gemini (anonymous codes only). Grievance contact: `GRIEVANCE_EMAIL`, shown in the footer.

## 6. Official rules and `needs_confirmation`

**Rule: never guess a limit.** Every condition in `rules/*.yaml` has:

```yaml
- code: income
  field: annual_income
  when: {community: [BC]}
  check: max            # one_of | max | no_limit | not_offered | not_asked
  value: 250000
  source_url: https://bcw.tn.gov.in/sub_page/8
  source_quote: "Backward Classes -Parental annual income should not exceed Rs.2.50 lakh."
  source_type: typed    # typed | scanned_ocr
  verified_on: "2026-12-05"
  status: verified      # verified | needs_confirmation (+ conflict text)
```

- **Only `*.gov.in` sources.** Private portals, news sites and blogs are refused by the loader.
- **Every quote is checked:** a test confirms each `source_quote` really appears in the saved official text in `data/go_pdfs/`.
- **Scanned G.O.s are not trusted alone.** A number read by OCR from a scan stays `needs_confirmation` unless the same number is in a typed official text (`also_in`).
- **`needs_confirmation` is always `unknown`**, never eligible or not eligible. The user sees what it depends on and "confirm with your college scholarship cell or the official portal" (EN + TA).
- **Deadlines** only appear with an official source. None has been found yet, so the calendar button stays hidden.
- `rules/sources.md` lists all 26 saved sources, plus the conflicts and gaps found (e.g. pudhumaipenn.tn.gov.in was unreachable on 5 Dec 2026).

## 7. Evaluation

All tests use **synthetic documents and names only**. The labelled sets are frozen: the code is not tuned to them.

| What | Script | Result (5 Dec 2026) |
|---|---|---|
| Document reading: 24 fake photos (clean, blurred, rotated; EN + TA) | `python -m eval.run_extract_eval` | doc type **100%**, fields **98.6%** (71/72) |
| Name matching: 60 labelled pairs | `python eval/run_match_eval.py` | **0 missed mismatches**, **0 false alarms**, 100% caught-or-warned, accuracy 90.0% |
| End to end: 14 fake applicant sets (same person, mixed people, missing doc) | `python eval/run_e2e_eval.py` | correct final status **100%** (14/14), **1.24 s** per check (0.32 s per photo) |
| Unit + API tests | `pytest` | **399 passing** |

"Missed mismatch" = two different people marked *pass*: this must be 0, because it is the expensive error. The
10% disagreements are all the safe kind: a true mismatch shown as ⚠️ *check* instead of ❌, or a Tamil-vs-English
spelling of the same name shown as ⚠️ (`cross_script` floor). Timing is on a laptop and varies with load (a
re-run on the same day gave 1.44 s).

**Memory on the 512 MB Render free plan** (Docker image limited to 512 MB, measured with `docker stats` and the
kernel's `memory.peak`): idle 118 MiB · one full check 185 MiB · 3 checks at once 247 MiB · worst case of 2
users × 12-megapixel photos at once **324 MiB**, no out-of-memory kill.

## 8. Zero-cost stack

| Job | Tool | Cost |
|---|---|---|
| Web app | FastAPI + Jinja2 + Tailwind (Play CDN) + plain JS | free |
| Agent flow | LangGraph 1.2 | free |
| Aadhaar masking + OCR | Tesseract 5 (`eng`, `tam`, `hin`) + OpenCV, on our server | free |
| OCR fallback | Mistral OCR free plan: masked non-Aadhaar images, **off by default** | free tier |
| Name matching | own Tamil→Latin table + sound key + RapidFuzz | free |
| Explanations + embeddings | Gemini Flash-Lite + `gemini-embedding-001` (768-dim), anonymous codes + public text only | free tier |
| Vector store | Neon Postgres + pgvector (Singapore) | free tier |
| Hosting | Render free web service (Docker, Singapore) + UptimeRobot ping | free |
| Tests / eval | pytest on SQLite, synthetic documents | free |

## 9. Run it locally

Needs Python 3.11+, Docker, and Tesseract with Tamil
(Fedora: `sudo dnf install tesseract tesseract-langpack-tam tesseract-langpack-hin`;
Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-tam tesseract-ocr-hin`).

```bash
git clone https://github.com/Vignesh14007/thittam-ready.git && cd thittam-ready
cp .env.example .env                       # set GEMINI_API_KEY for explanations (optional)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d db                    # Postgres + pgvector
python -m app.rag.ingest                   # once: embed the official texts (needs GEMINI_API_KEY)
uvicorn app.main:app --reload              # http://localhost:8000  (?lang=ta for Tamil)
pytest                                     # SQLite + fake documents, no database or API keys needed
```

Without `GEMINI_API_KEY` or a database, everything still works: the explanation falls back to the static
EN/TA text. Test only with fake documents (`python -m eval.generate_fakes`), never real ones.

## 10. Deploy (Render + Neon)

Step-by-step guide: **[DEPLOY.md](DEPLOY.md)** (Neon Singapore + pgvector, one-time ingest, Render Blueprint
from `render.yaml`, environment variables, UptimeRobot).

## 11. Limitations

- **Guidance only.** The department decides; the report says so and links the official page.
- **Some rules are `needs_confirmation`**: official pages disagree, are scans, or were unreachable, so those checks answer *unknown*. Rules change with each new G.O. and must be updated by hand.
- **No confirmed validity periods or deadlines yet:** the expiry check is skipped and the calendar button is hidden until an official source is found.
- **OCR limits:** very blurry, dark or folded photos fail; masking then fails closed (retake). Over-masking: any 12- or 16-digit number is hidden. Dense or damaged QR codes may be missed by OpenCV.
- **Tamil names are hard:** Tamil-vs-English spellings of the same name are shown as ⚠️ *check*, never ✅, by design.
- **Only tested on synthetic documents** so far; real-world accuracy will be measured in the pilot. The Mistral fallback threshold (`LOW_CONFIDENCE = 0.6`) is a placeholder until a Tamil OCR test on real-like scans.
- **Render free is slow:** 0.1 CPU, and it sleeps when idle (UptimeRobot keeps it awake). A check that takes ~4 s on a laptop can take ~20 s there; 12-megapixel photos take longer.
- **v1:** 3 Tamil Nadu schemes, 18+ only, Tamil + English, website only.

## 12. Roadmap

| Phase | What | Status |
|---|---|---|
| 0–1 | FastAPI website, consent + 18+, in-memory upload, fail-closed Aadhaar masking | ✅ |
| 2 | Local OCR + templates, doc-type detection, editable confirm form, Mistral fallback (off) | ✅ |
| 3 | Tamil-aware name matching, DOB / gender / missing-doc checks | ✅ |
| 4 | Official-source rules, rule engine, pgvector RAG + Gemini explanations | ✅ |
| 5 | LangGraph Run A / B, readiness score, fix plan, print, `.ics`, rate limit | ✅ |
| 6 | Deploy (Render + Neon + UptimeRobot), Tamil OCR fallback test, pilot with 20–50 students | ⬜ in progress |

**v2+:** Telegram channel (code ready, off) · parent consent for under-18 · Tamil voice · DigiLocker ·
more schemes · helper view for college NSS / NGO volunteers.

Deadline reminders are done by the **"Add to calendar" (.ics) button** in the browser, so no server-side
reminder service, contact details or scheduled jobs are needed. That keeps the site check-and-forget.

## 13. Sources and disclaimer

- Official scheme sources: see [`rules/sources.md`](rules/sources.md) (all `*.gov.in`, fetched 5 Dec 2026)
- myScheme: https://www.myscheme.gov.in/about
- Jugalbandi: https://news.microsoft.com/en-in/features/with-help-from-next-generation-ai-indian-villagers-gain-easier-access-to-government-services/
- Haqdarshak (MIT Solve): https://solve.mit.edu/challenges/2024-global-economic-prosperity-challenge/solutions/88121
- Aadhaar mismatch rejections: https://www.inkl.com/news/students-stage-protest-over-scholarship-process
- CAG audit of TN scholarships (Careers360): https://news.careers360.com/pms-scholarship-pre-post-matric-cag-audit-50-pc-tamil-nadu-schools-ssp-tnega-scheme-sc-st-students-fund-use-36000-delay-duplicate/amp
- DPDP Rules 2025 (PIB): https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf
- UIDAI Masked Aadhaar: https://www.uidai.gov.in/283-faqs/aadhaar-online-services/e-aadhaar/1887-what-is-masked-aadhaar.html
- UIDAI Do's and Don'ts for Offline Verification: https://www.uidai.gov.in/images/DosandDon_ts_for_Offline_Verification_Seeking_entities.pdf

Thittam Ready is an independent student project. It is **not affiliated with or endorsed by** the Government of
India, the Government of Tamil Nadu, UIDAI or any department. It gives guidance only and is not legal advice.

---

**Author:** V, B.Tech Information Technology, Kongu Engineering College, Erode · **License:** MIT
