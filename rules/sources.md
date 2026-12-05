# Official sources for the scheme rules

Every value in `rules/*.yaml` must come from an official government site: **`*.gov.in`** (this includes
every `*.tn.gov.in` department site). Anything else is refused by the rule engine (for example the private
application portals tnadwscholarship.in / adwphdscholarship.in, news sites or blogs).

All sources were fetched on **5 Dec 2026**. Their text is saved in `data/go_pdfs/` (each file starts with
its `source_url`, date and `method`).

**Typed vs scanned.** Each condition has `source_type: typed | scanned_ocr`. Scanned G.O.s were read with
local Tesseract OCR, which can misread digits. So a **number whose only source is OCR stays
`needs_confirmation`**, unless the same number is in a typed official text (`also_in:`). A test enforces this.

## BC / MBC / DNC Post-Matric Scholarship (`bc_mbc_dnc_postmatric.yaml`)

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `bcw_scholarship_schemes.txt` | https://bcw.tn.gov.in/sub_page/8 | typed | Main page. School (11th–12th) and college rules; PM-YASASVI table by course and college type |
| `bcw_go_go_no_68_18_11_2021_income_limit_2_lakh_to_2_5_lakh.txt` | https://bcw.tn.gov.in/files/1692690225_Go.%20No.68,%2018.11.2021%20Income%20limit%202%20lakh%20to%202.5%20lakh.PDF | scanned_ocr | G.O. 68, 18.11.2021: income ceiling raised from ₹2 lakh to ₹2.5 lakh |
| `bcw_go_irrespective_income_limit_to_mbc_students_upto_degree_level.txt` | https://bcw.tn.gov.in/files/1692693741_Irrespective%20income%20limit%20to%20MBC%20students%20upto%20degree%20level_compressed.pdf | scanned_ocr | G.O. Ms. 658, 25.7.1989: MBC/DNC free education up to degree level, irrespective of income (poor OCR) |
| `bcw_go_bc_free_education_scholarship_upto_degree_students.txt` | https://bcw.tn.gov.in/files/1692696051_BC%20free%20education%20Scholarship%20upto%20degree%20students.pdf | scanned_ocr | G.O. 73, 24.8.2009: BC free education up to degree, first-graduate condition |
| other `bcw_go_*.txt` (10 files) | the "Download" links on https://bcw.tn.gov.in/sub_page/8 | scanned_ocr (one typed) | Free education, boarding/lodging, professional courses, second shift etc. Used for RAG only |
| — | https://umis.tn.gov.in | — | Fetched, but it is a JavaScript app: no readable rule text. Only named as the place to apply |

## SC / ST Post-Matric Scholarship (`sc_st_postmatric.yaml`)

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `adw_postmatric.txt` | https://tnadw.tn.gov.in/scholarships/postmatric | typed | **SC**: Adi Dravidar Welfare Dept. Eligibility, ₹2.50 lakh limit, required documents |
| `adw_postmatric_guidelines_2021.txt` | https://tnadw.tn.gov.in/downloads/postmatric-guidelines-2021.pdf | typed | Central SC guidelines, final approved 26.03.2021: ₹2,50,000 limit, income certificate once at admission |
| `adw_state_special_postmatric.txt` | https://tnadw.tn.gov.in/scholarships/state-special-postmatric | typed | State Special Post-Matric (AD / ST / Christian AD who can't get the Union scheme): ₹2.50 lakh. RAG only |
| `adw_go_63_2012.txt` | https://tnadw.tn.gov.in/downloads/state-special-postmatric-go-63-2012.pdf | scanned_ocr | G.O. (Ms.) 63, 25.06.2012: fees for AD/ST students in self-financing colleges. RAG only |
| `adw_go_51_2017.txt` | https://tnadw.tn.gov.in/downloads/postmatric-go-ms-51-scc.pdf | scanned_ocr | G.O. (Ms.) 51, 11.08.2017: amendment to G.O. 63. RAG only |
| `tribal_postmatric.txt` | https://tntribalwelfare.tn.gov.in/Pages/PostMatric.php | typed | **ST**: eligibility, ₹2.50 lakh limit, required documents |
| `tribal_postmatric_guidelines_2022.txt` | https://tntribalwelfare.tn.gov.in/Documents/GO/Post-matric-guidelines-15032023.pdf | typed | Central guidelines for ST students, from 01.04.2022 |
| `tribal_go_105_2026.txt` | https://tntribalwelfare.tn.gov.in/Documents/GO/GoNo_105__Date_01_07_2026.pdf | scanned_ocr | G.O. (Per) 105, 01.07.2026: fund sanction for 2026–27, no eligibility values |
| `tribal_go_132_2026.txt` | https://tntribalwelfare.tn.gov.in/Documents/GO/Go_No_132.pdf | scanned_ocr | G.O. (Per) 132, 10.08.2026: state share for 2026–27, no eligibility values |

## Pudhumai Penn (`pudhumai_penn.yaml`)

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `pudhumai_penn_en.txt` | https://tnsocialwelfare.tn.gov.in/en/specilisationswoman-welfare/pudhumai-penn | typed | English page. Same text also at https://tnsocialwelfare.tn.gov.in/website-345/en/pudhumai-penn-scheme |
| `pudhumai_penn_ta.txt` | https://tnsocialwelfare.tn.gov.in/ta/node/6617 | typed | Tamil page. Has the detailed eligibility list (which schools count, RTE rule, college only) |
| — | https://pudhumaipenn.tn.gov.in | — | **Unreachable.** Tried twice on 5 Dec 2026 (https and http, with and without `www.`): the connection was refused every time. Try again later; the Tamil page above says it is the scheme's new portal |

## Conflicts and gaps (updated 5 Dec 2026)

Items still marked `needs_confirmation` make the rule engine answer `unknown`, with a line saying what the
answer depends on and "Confirm with your college scholarship cell or the official portal".

1. **BC/MBC/DNC college income: partly resolved** with the new college-type question. The typed table on
   bcw.tn.gov.in says:
   - UG degree (3 years), Govt / Aided: **No ceiling**.
   - Polytechnic, Govt / Aided: ≤ ₹2.50 lakh (first graduate / diploma in the family).
   - UG professional (4 years), Govt / Aided / Self-finance **Govt quota**: ≤ ₹2.50 lakh (first graduate).
   - Other courses, Govt / Aided / Self-finance **Govt quota**: ≤ ₹2.50 lakh (non first graduate).

   The page now also asks course length (only for UG) and seat quota (only for self-financing). Result:
   - Govt / Aided: diploma, PG and 4-year professional UG ≤ ₹2.5 lakh; 3-year UG degree no ceiling (all verified).
     If the course length isn't answered, UG ≤ ₹2.5 lakh is eligible and above it is unknown.
   - Self-financing, Government quota: 4-year professional UG and PG ≤ ₹2.5 lakh (verified).
   Still unknown:
   - **Self-financing, Government quota, 3-year UG degree or Polytechnic diploma**: those columns list only
     Govt & Govt Aided. The table doesn't say whether they fall under the "courses not covered" column.
   - **Self-financing, management quota**: not mentioned anywhere in the table (neither included nor excluded).
   - **First graduate** only decides *which benefit* (free education or scholarship), never the income limit,
     so the answer is collected but no condition uses it.
   - The scanned G.O.s (658/1989, 73/2009: "irrespective of income"; 68/2021: ₹2.5 lakh) agree with the
     typed table but are not used as the main source (OCR).
2. **Pudhumai Penn and aided schools.** Both official pages say *Government* schools (the Tamil page lists
   which kinds count, plus RTE private 6–8 then Government 9–12). Neither mentions Government-*aided*
   schools.
3. **Pudhumai Penn and PG.** The pages name UG degree, diploma, ITI and integrated UG+PG courses, and say
   "only first course of higher education". Stand-alone PG is not mentioned.
4. **SC values: resolved.** tnadw.tn.gov.in (typed page) and the central SC guidelines (typed PDF) both say
   ₹2.50 lakh. No conflict for the main scheme. Notes, not used by the rules:
   - G.O. 63 (2012, scanned) gives **₹1 lakh** (earlier ₹50,920) for *converted Christian Adi Dravidar*
     students in self-financing colleges, but the typed State Special Post-Matric page (2026) says ₹2.50 lakh
     for the same group. Possible old vs new value; only matters if we add that scheme.
   - Funding share differs (SC 60:40, ST 75:25). Doesn't affect eligibility.
   - Christian Adi Dravidar students (BC on their certificate) can use the State Special scheme instead; our
     community codes can't express this yet.
5. **Certificate validity (months).** No official source gives a number. The SC and ST guidelines both say
   the income certificate is taken once, at admission. `validity_months` stays `null` (expiry check skipped).
