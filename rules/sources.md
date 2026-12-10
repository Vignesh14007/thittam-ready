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

## Tamizh Pudhalvan (`tamizh_pudhalvan.yaml`)

Drafted with `scripts/draft_scheme.py` (Gemini) on 9 Dec 2026, then every rule reviewed by hand (Milestone 2).

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `tamizh_pudhalvan__stationeryprinting_…_230_ex_ii_1_2024_pdf.txt` | https://stationeryprinting.tn.gov.in/extraordinary/2024/230_Ex_II_1_2024.pdf | typed | **Main page.** Gazette, G.O. Ms. 42, Social Welfare, 18.07.2024: boys, Government schools (both medium) / aided (Tamil medium only), degree / diploma / ITI; Aadhaar needed |
| `tamizh_pudhalvan__tnsocialwelfare_…_tamil_pudhalv.txt` | https://tnsocialwelfare.tn.gov.in/en/specilisationswoman-welfare/tamil-pudhalvan | typed | Scheme page (English): apply yourself on the UMIS portal; "only first course of higher education" |
| `tamizh_pudhalvan__tnsocialwelfare_tn_gov_in_ta_node_6710.txt` | https://tnsocialwelfare.tn.gov.in/ta/node/6710 | typed | Scheme page (Tamil): official Tamil name and the UMIS step |
| `tamizh_pudhalvan__dte_tn_gov_in_tamil_pudhalvan.txt` | https://dte.tn.gov.in/tamil-pudhalvan | typed | One line + 2025-26 beneficiary counts (engineering, polytechnic) |
| `tamizh_pudhalvan__cms_…_swwe_e_pn_2026_27_pdf.txt` | https://cms.tn.gov.in/cms_migrated/document/docfiles/swwe_e_pn_2026_27.pdf | typed | **Latest update:** Social Welfare Policy Note 2026-27 (no exact date printed). Class VI–XII, "in Tamil medium"; transgender relaxation. Its text layer mixes up words in some justified paragraphs |

## First Generation Graduate tuition fee concession (`first_graduate_fee_concession.yaml`)

Drafted with `scripts/draft_scheme.py` (Gemini, `--about`, `--model gemini-3.5-flash`) on 9 Dec 2026, reviewed
by hand on 10 Dec 2026. `browse_only`: no checkable document, and counselling students are often under 18.

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `first_graduate_fee_concession__dte_tn_gov_in_schemes_engineering_students.txt` | https://dte.tn.gov.in/schemes-engineering-students | typed | **Main page.** DTE "Engineering Schemes": first graduate ("No Graduate" certificate), all engineering colleges, single-window counselling, concession table by college + category. Same page also has the SC/ST post-matric, CM's relief fund and PG assistantship (not used here). DTE's G.O. list (https://dte.tn.gov.in/Govt_orders) has no first-graduate order |

## Higher Education Special Scholarship (`higher_education_special_scholarship.yaml`)

Drafted with `scripts/draft_scheme.py` (Gemini) on 10 Dec 2026, reviewed by hand on 10 Dec 2026. College only,
so `browse_and_check`. Christian Adi Dravidar students (BC on their certificate) are covered with the new
follow-up question `christian_adi_dravidar` (asked only when community = BC; the answer is never stored).

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `higher_education_special_scholarship__tnadw_…_higher_education_special.txt` | https://tnadw.tn.gov.in/scholarships/higher-education-special | typed | **Main page.** Who (AD / ST / Christian AD in paid hostels), ₹2.50 lakh income, paid college hostel, Government / Aided institution, amounts, document list, contact list (EN + TA) |
| `higher_education_special_scholarship__tnadw_…_go_19_pdf.txt` | https://tnadw.tn.gov.in/downloads/higher-education-go-19.pdf | scanned_ocr | 2017-18 changes: only hostels of Government / Aided institutions; new students get it only after Post-Matric. Used for one `needs_confirmation` **note**, never a rule |
| `higher_education_special_scholarship__tnadw_…_go_17_pdf.txt` | https://tnadw.tn.gov.in/downloads/higher-education-go-17.pdf | scanned_ocr | Older order (2003). Saved for reference, not quoted |

## Pre-Matric Scholarship for SC students, classes 9–10 (`sc_prematric_9_10.yaml`)

Drafted with `scripts/draft_scheme.py` (Gemini, `--about` Component I) on 10 Dec 2026, reviewed by hand on
10 Dec 2026. School only, so `browse_only` (no upload, no check). SC only: Component 1 doesn't cover ST.

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `sc_prematric_9_10__tnadw_tn_gov_in_scholarships_prematric.txt` | https://tnadw.tn.gov.in/scholarships/prematric | typed | **Main page.** Components 1 + 2, rates table, eligibility, documents, contact (EN + TA) |
| `sc_prematric_9_10__tnadw_…_prematric_guidelines_pdf.txt` | https://tnadw.tn.gov.in/downloads/prematric-guidelines.pdf | typed | Government of India guidelines **(2021-2022 to 2025-26)**, may be out of date. Used only for the 10% disability allowance (labelled "as per national guidelines") and two notes |

## PM-YASASVI Pre-Matric for BC / MBC / DNC girls, classes 9–10 (`pm_yasasvi_prematric.yaml`)

Drafted with `scripts/draft_scheme.py` (Gemini, `--about`) on 10 Dec 2026, reviewed by hand on 10 Dec 2026.
School only, so `browse_only`. Same saved page as the BC/MBC/DNC Post-Matric scheme (fetched 5 Dec 2026).

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `bcw_scholarship_schemes.txt` | https://bcw.tn.gov.in/sub_page/8 | typed | **Main page.** Only two sentences on this scheme (who + amount, income). No document list and no way to apply: `channel: unconfirmed`, the page's general contact line is the only step |

## Special Incentive Scheme for Girl Students, SC/ST, classes 3–8 (`adw_girls_incentive.yaml`)

Drafted with `scripts/draft_scheme.py` (Gemini, `--about`) on 10 Dec 2026, reviewed by hand on 10 Dec 2026.
School only, so `browse_only`. Document list `verified` (matches the official list; all reminder-only).

| Saved file | Source | Type | Notes |
|---|---|---|---|
| `adw_girls_incentive__tnadw_tn_gov_in_scholarships_girl_child_incentive.txt` | https://tnadw.tn.gov.in/scholarships/girl-child-incentive | typed | **Main page.** Girls, class 3–8, AD / ST, Government / aided school, no income limit, documents, contact (EN + TA). No amount given |

## Conflicts and gaps (updated 10 Dec 2026)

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
6. **Tamizh Pudhalvan: medium of instruction in Government schools.** The Gazette (G.O. 42, 2024) says
   Government schools "(both medium)". The 2026-27 policy note and the Social Welfare scheme page say
   "Government and Government aided schools in tamil medium". Aided = Tamil medium only is agreed by all
   (verified). Government school + medium stays `needs_confirmation`.
7. **Tamizh Pudhalvan: RTE route, PG and transgender students.** No source mentions RTE (private 6–8, then
   Government) or a stand-alone PG course: both `needs_confirmation`. The 2026-27 policy note relaxes the rules
   for transgender students for "the schemes" (Pudhumai Penn and Tamil Pudhalvan): `needs_confirmation`.
8. **Closed (10 Dec 2026): ITI in Pudhumai Penn and the two Post-Matric schemes.** `iti` added to the college
   version of all three, each `verified` with a typed official quote that names ITI: Pudhumai Penn (English page
   "undergraduate degree, diploma and ITI courses", also on the Tamil page), BC/MBC/DNC (bcw.tn.gov.in "studying
   ITI, Diploma in Polytechnics, ..."; income ≤ Rs.2.5 lakh as for diploma/PG; a self-financing Government-quota
   ITI seat falls under column 5 "courses not covered"), SC (ADW guidelines 2021, Group 4 "ITI courses") and ST
   (tntribalwelfare page, Group III "ITI courses"). A course level that is not in a scheme's rules stays
   "not eligible" in the scheme finder.
9. **Follow-up: First Graduate concession for Sri Lankan Tamil refugees.** The DTE page says the concession
   "has been extended to the eligible Sri Lankan Tamil refugee students" (and they may join some PG courses
   through counselling). Not modelled: we have no field for it.
10. **Future idea: "No Graduate" certificate as a checkable document.** Today it is `reminder_only`. If the
   document reader learns this certificate, its name could be matched against Aadhaar like the others.

11. **Higher Education Special Scholarship: ITI.** The page names degree, polytechnic, PG and professional
   courses; ITI is not mentioned, so ITI stays `needs_confirmation` (unknown, not "not eligible").
12. **Higher Education Special Scholarship: "only after Post-Matric" (G.O. 19, scanned).** Students who joined
   from 2017-18 get it only after the Post-Matric Scholarship is given. Kept as a `notes:` entry
   (`needs_confirmation`, `scanned_ocr`), never a rule, because it is about payment order, not who qualifies.
13. **Follow-up: reuse `christian_adi_dravidar` for SC/ST Post-Matric.** Gap 4 says Christian Adi Dravidar
   students (BC on the certificate) can use the State Special Post-Matric scheme. The new follow-up question can
   model this when that scheme is added.

14. **SC Pre-Matric: recognised vs unrecognised private schools.** The guidelines cover Government schools and
   private schools "duly recognized" (valid UDISE code). Our `school_type` question (govt / aided / private) can't
   tell recognised from unrecognised private schools, so there is no school rule.
15. **Follow-up: ST pre-matric.** Component 1 is for SC students only. ST students may have a separate
   pre-matric scheme on tntribalwelfare.tn.gov.in: check and add it as its own scheme.
16. **Follow-up: Pre-Matric Component 2** (classes 1–10, any caste, no income limit, a parent in scavenging,
   tanning, flaying or waste picking). Not modelled: parent occupation is sensitive information.

17. **PM-YASASVI Pre-Matric: aided schools and transgender students.** The page says "girl students" in
   "government schools". Aided schools and transgender students are not mentioned: both `needs_confirmation`.
   Private schools are not eligible. No document list and no application route are given.

18. **Girls' incentive: amount and transgender students.** The page has an "Annual incentive amount" heading but
   no number, so the benefit says the amount isn't stated. Transgender students are not mentioned:
   `needs_confirmation`.
