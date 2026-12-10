# Adding a scheme

Each scheme is **one YAML file** in `rules/`. Adding a scheme means adding data, not code.
The format is checked by `app/schemes/schema.py`, and the tests refuse any file that breaks the rules.

The golden rule: **every value comes from an official `*.gov.in` page, copied word for word.**
If the official text doesn't say something, don't guess. Mark it `needs_confirmation` (the app then
answers "unknown") or leave it out.

Example to copy from: `rules/sc_st_postmatric.yaml` (short) or `rules/bc_mbc_dnc_postmatric.yaml` (many rules).

**Faster way (Milestone 2): let the drafting tool write a first draft**, then review it (Step 6 below).

---

## Step 1: find the official source

- Use only government sites ending in **`.gov.in`** (for example `bcw.tn.gov.in`, `tnadw.tn.gov.in`).
  News sites, blogs, coaching sites and private portals are not allowed. The loader refuses them.
- Prefer a typed web page or a PDF with real text. A scanned G.O. (an image) is allowed, but see Step 2.
- Look for: who can apply (community, income, class/course, gender, school or college type), the benefit,
  the documents needed, how to apply, and a last date (only if it is official).

## Step 2: save the official text

Save the text as `data/go_pdfs/<short_name>.txt`, starting with this header:

```
source_url: https://example.tn.gov.in/the/exact/page
fetched_on: 2026-12-05
title: Department - Scheme name
schemes: my_new_scheme
method: web page, converted to plain text (menus removed)
---
(the page text here)
```

- `schemes` = your scheme's id (same as the YAML file name). Several ids are separated by commas.
- `method`: for a scanned PDF read with Tesseract, write it like the existing files (`scanned PDF, read with
  local Tesseract OCR ...`). Any `method` containing "OCR" counts as **scanned**.
- Add the URL to `rules/sources.md` with a one-line note (a test checks every source is listed there).

**Scanned = careful.** OCR can misread digits. A number (like an income limit) that you found *only* in a
scanned text must stay `status: needs_confirmation`, unless the same number is also in a typed official
text (add it as `also_in`).

## Step 3: write the YAML file

Create `rules/<id>.yaml`. The `id` must be lower-case letters, digits and `_`, and must equal the file name.

```yaml
id: my_new_scheme
name_en: "..."
name_ta: "..."
department_en: "..."
department_ta: "..."
level: college                 # school | college | both
status: active                 # active | paused (paused schemes are hidden when browsing)
mode: browse_and_check         # browse_only | browse_and_check (see "mode" below)
catalog_verified_on: "2026-12-05"   # the date you fetched and checked the official text
sources:                       # official pages; the FIRST one is the main page shown to users
  - https://example.tn.gov.in/scheme

categories:                    # for browsing; use only these words
  level: [college]             # school, college, iti_diploma
  group: [girls]               # girls, bc_mbc_dnc, sc_st, minority, differently_abled, first_graduate, merit, all
  benefit_type: [scholarship]  # scholarship, fee_waiver, monthly_support, exam_fee, hostel

benefits_en: "Short, plain English, only what the official text says."
benefits_ta: "அதே தகவல் தமிழில்."
benefits_sources:              # the official sentences the benefit text is based on
  - source_url: https://example.tn.gov.in/scheme
    source_quote: "exact words from the saved text"
    source_type: typed         # typed | scanned_ocr

documents_required:
  - {doc: aadhaar, use: checkable}
  - {doc: income, use: checkable, validity_months: null}   # null = no official validity -> expiry not checked
  - {doc: bank_passbook, use: reminder_only}
documents_status: verified     # verified = the official page lists them; else needs_confirmation
documents_sources:             # needed when verified
  - {source_url: ..., source_quote: "Required Documents ...", source_type: typed}
# optional, when there is no official list (our own words, no quote; all three together):
# documents_note_en: "The official page doesn't list documents. Ask your school headmaster."
# documents_note_ta: "..."
# documents_note_ta_source: translated

how_to_apply:
  channel: online_portal       # school | college_nodal | online_portal | unconfirmed (no official route)
  portal_url: https://portal.tn.gov.in   # only a *.gov.in address; else null
  steps_en: ["Step one.", "Step two."]
  steps_ta: ["படி ஒன்று.", "படி இரண்டு."]   # same number of steps as steps_en
  sources:
    - {source_url: ..., source_quote: "...", source_type: typed}

# notes: official remarks that are NOT rules (the engine never reads them); always needs_confirmation
# notes:
#   - {text_en: "...", text_ta: "...", text_ta_source: translated, source_url: ..., source_quote: "...",
#      source_type: typed, status: needs_confirmation}

# deadline: only if an official page gives a last date
# deadline: {date: 2027-01-31, source_url: https://....gov.in/..., source_quote: "..."}

who:                           # eligibility: one "version" per group of student levels
  - id: college
    label_en: "College (Diploma / UG / PG)"
    label_ta: "கல்லூரி (டிப்ளமா / இளநிலை / முதுநிலை)"
    student_levels: [diploma, ug, pg]
    conditions:
      - code: gender           # the result code shown in the report (see app/eligibility/messages.py)
        field: gender
        check: one_of
        value: [female]
        source_url: https://example.tn.gov.in/scheme
        source_quote: "exact words from the saved text"
        source_type: typed
        verified_on: "2026-12-05"
        status: verified       # or needs_confirmation (then the answer is always "unknown")
```

### Fixed words you must use

**Profile fields** (in `field`, `when`, `unless`), from `app/schemes/profile_fields.py`:

| Field | Allowed values | Comes from |
|---|---|---|
| `student_level` | class_1_5, class_6_8, class_9_10, class_11_12, iti, diploma, ug, pg | marksheet |
| `gender` | female, male, transgender | Aadhaar |
| `community` | BC, MBC, DNC, SC, ST, OC, minority | community certificate |
| `annual_family_income` | a whole number of rupees | income certificate |
| `school_type` | govt, aided, private | asked |
| `govt_school_6_12` | government, rte_then_government, aided, no | asked |
| `college_type` | government, aided, self_financing | asked |
| `seat_quota` | government, management | asked |
| `ug_course` | degree_3yr, professional_4yr | asked |
| `first_graduate` | yes, no | asked |
| `disability` | yes, no | asked |
| `class_number` | 1 to 12 (a whole number) | asked |
| `medium_of_instruction` | tamil, english, other | asked |
| `hostel_type` | paid_college_hostel, government_hostel, day_scholar | asked |
| `admitted_via_counselling` | yes, no | asked |
| `course_stream` | engineering, arts_science, medical, law, other | asked |
| `christian_adi_dravidar` | yes, no | asked only when community = BC (a follow-up) |

Note: the eligibility engine reads every field except `disability`, so a verified rule (or any `when` /
`unless`) that uses `disability` is refused for now. The page doesn't ask `school_type`, `class_number`,
`medium_of_instruction`, `hostel_type`, `admitted_via_counselling`, `course_stream` or `christian_adi_dravidar` yet, so a rule on them answers "unknown" until it does.

**`mode`:**
- `browse_only`: the site shows who the scheme is for, the document checklist and how to apply, but offers no
  upload or check. **A scheme only for school students (every student level is `class_...`) must be
  `browse_only`**: those users are under 18, and DPDP needs verifiable parental consent for them. A
  browse_only scheme has only `reminder_only` documents. The tests enforce both rules.
- `browse_and_check`: the full document check is offered too (18+ users only, as on the rest of the site).

**Checks:** `one_of` (value is a list), `max` (value is a number, "not more than"), `max_else_unknown`,
`no_limit`, `not_offered`, `not_asked` (we don't ask this yet, so the answer is always "unknown"; `field: null`).

**`when` / `unless`:** the condition applies only when (or unless) the answer is in the list, e.g.
`when: {community: [BC]}`. `null` in the list means "not answered".

**Documents:** aadhaar, community, income, marksheet, school_tc, bank_passbook, bonafide,
first_graduate_certificate, disability_certificate, nativity, photo, hostel_proof.
- `checkable` = the app reads and checks it. Only aadhaar, community, income and marksheet can be checkable.
- `reminder_only` = we only remind the user. **`bank_passbook` is always `reminder_only`**: bank details are
  never uploaded.

**Unsure?** Use `status: needs_confirmation`, add `conflict:` (what is unclear) and a `depends_en` /
`depends_ta` pair telling the student what the answer depends on.

**Every English text needs its Tamil partner** (`name_ta`, `department_ta`, `benefits_ta`, `steps_ta`,
`label_ta`, `depends_ta`). The Tamil text must contain Tamil letters.

**Every Tamil text says where it comes from**, in a key next to it: `name_ta_source`, `benefits_ta_source`,
`steps_ta_source`, `label_ta_source`, `depends_ta_source`, ...
- `official`: copied word for word from a saved official Tamil text of *this* scheme (a test checks this, so
  a paraphrase is refused). Only a community code in brackets may be added at the end, e.g. `(SC / ST)`.
- When the items of a list differ, give one value per item: `steps_ta_source: [translated, official]`.
  `benefits_en` / `benefits_ta` may also be a list of sentences (same order in both) for this.
- `translated`: we wrote or translated it. A Tamil speaker should review it before release.

```yaml
benefits_ta: "..."
benefits_ta_source: translated
```

## Step 4: run the tests

```bash
pytest tests/test_catalog.py -q     # the format, quotes, URLs, Tamil + English, categories
pytest -q                           # everything
```

If something is wrong, the error names the file and the field, for example:

```
my_new_scheme.yaml: 1 problem(s)
  categories.group.0: Input should be 'girls', 'bc_mbc_dnc', 'sc_st', ...
```

Common failures:
- **quote not found**: the `source_quote` is not *exactly* in the saved text. Copy it again from the
  `.txt` file (line breaks become single spaces).
- **not an official *.gov.in site**: use the government page, not a news or portal site.
- **OCR**: a number from a scanned G.O. needs `needs_confirmation` or a typed `also_in`.
- **id must match the file name**: rename the file or the id.

The app checks every scheme file at start-up too, so a broken file stops the server with the same message.

## Step 5 (optional): add it to RAG

So the explanations can quote the new G.O. text, re-run the one-time ingest: `python -m app.rag.ingest`
(see `DEPLOY.md`).

## Step 6: the drafting tool (AI first draft, a person decides)

```bash
python -m scripts.draft_scheme --id my_new_scheme --url https://dept.tn.gov.in/scheme-page [--url https://...pdf]
```

What it does:
1. Refuses any URL that isn't `*.gov.in` (redirects too). Fetches each page / PDF and saves its text to
   `data/go_pdfs/<id>__<page>.txt` with the header above. PDFs use their text layer; only a scan is OCR'd
   (method says OCR). A URL that is already saved is reused, so existing quotes stay valid.
   Certificates are always checked. If a government server forgets its intermediate certificate, the tool
   downloads it (AIA link), checks the full chain with `openssl verify` and keeps it in
   `certs/gov_in_extra_chain.pem`. Only a host named in `UNVERIFIED_TLS_HOSTS` (empty) may skip the check,
   and its file header then says `tls: certificate not verified`.
2. Sends only that public text to Gemini (temperature 0, JSON that must follow our scheme schema), with strict
   rules: only the given text, exact quotes, leave out anything unclear, only the allowed words.
3. Validates with the schema; if it fails, sends the errors back **once**; if it fails again, it stops.
4. Drops every condition / citation whose quote isn't word for word in the saved text (and numbers not in
   their own quote, portal addresses not in the text, deadlines without a real quote) and lists them.
   Tamil marked `official` that isn't word for word in the text becomes `translated`.
5. Forces every condition to `status: needs_confirmation` with `drafted_by: ai`, `documents_status:
   needs_confirmation`, `draft: true`, and `mode: browse_only` for school-only schemes.
6. Writes `rules/drafts/<id>.yaml` and prints a review checklist (one line per condition: value, quote, URL).

`rules/drafts/` is never loaded, and a file with `draft: true` is refused even inside `rules/`. To publish:
check each line against the official page, set approved conditions to `verified`, remove `draft: true`,
add the sources to `rules/sources.md`, move the file to `rules/`, then run `pytest` and the evals.
