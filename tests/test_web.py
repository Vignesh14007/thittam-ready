"""Website routes + the Telegram on/off switch."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings
from app.web.texts import TEXTS


@pytest.fixture
def client():
    with TestClient(main.app) as c:  # `with` runs startup/shutdown (lifespan)
        yield c


# ---------- GET / ----------

def test_home_page_english_by_default(client):
    r = client.get("/")
    assert r.status_code == 200
    assert 'lang="en"' in r.text
    assert "Step 1" in r.text and "Step 2" in r.text and "Step 3" in r.text
    assert 'id="agree"' in r.text and 'id="adult"' in r.text


def test_upload_locked_and_camera_ready(client):
    html = client.get("/").text
    # Both file inputs start disabled; the camera one opens the back camera on phones.
    assert html.count("disabled>") == 2
    assert 'capture="environment"' in html
    assert html.count('accept="image/jpeg,image/png"') == 2


def test_footer_and_privacy_link(client):
    html = client.get("/").text
    assert "Student project, not a government service." in html
    assert 'href="/privacy?lang=en"' in html


def test_home_page_tamil(client):
    r = client.get("/?lang=ta")
    assert r.status_code == 200
    assert 'lang="ta"' in r.text
    assert "படி 1" in r.text
    assert 'href="/?lang=en"' in r.text  # toggle back to English
    assert 'href="/privacy?lang=ta"' in r.text


def test_unknown_language_falls_back_to_english(client):
    assert 'lang="en"' in client.get("/?lang=xx").text


# ---------- GET /privacy ----------

@pytest.mark.parametrize("lang, heading", [("en", "Privacy policy"), ("ta", "தனியுரிமைக் கொள்கை")])
def test_privacy_page(client, lang, heading):
    r = client.get(f"/privacy?lang={lang}")
    assert r.status_code == 200
    assert heading in r.text
    assert "Aadhaar" in r.text or "ஆதார்" in r.text


def test_texts_have_same_keys_and_items():
    en, ta = TEXTS["en"], TEXTS["ta"]
    assert en.keys() == ta.keys()
    assert len(en["consent_points"]) == len(ta["consent_points"])
    assert len(en["privacy_sections"]) == len(ta["privacy_sections"])


# ---------- Telegram switch ----------

@pytest.mark.parametrize("enabled, token, expected", [
    (False, "", False),
    (False, "123:ABC", False),  # token alone is not enough
    (True, "", False),          # switched on but no token: skip, no error
    (True, "123:ABC", True),
])
def test_telegram_enabled(enabled, token, expected):
    s = Settings(_env_file=None, enable_telegram=enabled, telegram_bot_token=token)
    assert main.telegram_enabled(s) is expected


def test_bot_off_by_default(client):
    assert client.get("/health").json() == {"status": "ok", "telegram": False}
    assert client.post("/telegram/webhook", json={}).status_code == 404


def test_enabled_without_token_starts_without_error(monkeypatch):
    monkeypatch.setattr(main.settings, "enable_telegram", True)
    monkeypatch.setattr(main.settings, "telegram_bot_token", "")
    monkeypatch.setattr(main, "_start_bot", _must_not_be_called)
    with TestClient(main.app) as c:
        assert c.get("/health").json()["telegram"] is False


def test_enabled_with_token_starts_and_stops_bot(monkeypatch):
    events = []

    async def fake_start():
        events.append("start")
        return object()

    async def fake_stop(bot_app):
        events.append("stop")

    monkeypatch.setattr(main.settings, "enable_telegram", True)
    monkeypatch.setattr(main.settings, "telegram_bot_token", "123:ABC")
    monkeypatch.setattr(main, "_start_bot", fake_start)
    monkeypatch.setattr(main, "_stop_bot", fake_stop)
    with TestClient(main.app) as c:
        assert c.get("/health").json()["telegram"] is True
    assert events == ["start", "stop"]


async def _must_not_be_called():
    raise AssertionError("bot should not start")


# ---------- upload checks (shared by every upload; tested through POST /api/extract) ----------
import tempfile

from starlette.formparsers import MultiPartParser

from app.agent import graph
from app.privacy.aadhaar_mask import MaskResult
from app.web import routes

JPEG_MAGIC = b"\xff\xd8\xff"
CONSENT = {"consent": "yes", "adult": "yes"}


def _post(client, files, data=CONSENT):
    return client.post("/api/extract", data=data, files=[("files", f) for f in files])


def test_upload_rejects_wrong_type(client):
    r = _post(client, [("notes.txt", b"hello", "text/plain")])
    assert r.status_code == 415
    assert r.json()["detail"] == {"code": "bad_type", "index": 1}


def test_upload_rejects_fake_jpg(client):
    # Named .jpg and claims to be JPEG, but the bytes are a PDF: we check the real bytes.
    r = _post(client, [("photo.jpg", b"%PDF-1.7 fake", "image/jpeg")])
    assert r.status_code == 415


def test_upload_rejects_too_big(client):
    big = JPEG_MAGIC + b"0" * routes.MAX_FILE_BYTES  # 5 MB + 3 bytes
    r = _post(client, [("ok.jpg", JPEG_MAGIC + b"x", "image/jpeg"), ("big.jpg", big, "image/jpeg")])
    assert r.status_code == 413
    assert r.json()["detail"] == {"code": "too_big", "index": 2}


def test_upload_rejects_more_than_5(client):
    files = [(f"p{i}.jpg", JPEG_MAGIC + b"x", "image/jpeg") for i in range(6)]
    assert _post(client, files).status_code == 400


def test_upload_needs_consent_and_18_plus(client):
    file = [("p.jpg", JPEG_MAGIC + b"x", "image/jpeg")]
    assert _post(client, file, data={"consent": "yes"}).json()["detail"]["code"] == "consent_required"
    assert _post(client, file, data={}).status_code == 400


def test_uploads_never_written_to_disk(client, monkeypatch):
    # If any upload rolled over from memory to a temp file on disk, this would raise.
    def no_disk(self):
        raise AssertionError("upload was written to disk")
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", no_disk)
    monkeypatch.setattr(graph, "mask_image", lambda b: MaskResult(image=None, needs_review=True))
    three_mb = JPEG_MAGIC + b"0" * (3 * 1024 * 1024)  # bigger than Starlette's 1 MB default
    assert _post(client, [("big.jpg", three_mb, "image/jpeg")]).status_code == 200
    assert MultiPartParser.spool_max_size >= routes.MAX_BODY_BYTES


def test_grievance_email_in_footer_and_privacy(client):
    assert "mailto:grievance@example.com" in client.get("/").text
    assert "mailto:grievance@example.com" in client.get("/privacy?lang=ta").text


@pytest.mark.parametrize("lang, where", [("en", "Singapore"), ("ta", "சிங்கப்பூர்")])
def test_privacy_page_says_where_data_is_processed(client, lang, where):
    html = client.get(f"/privacy?lang={lang}").text
    for word in ("Render", "Neon", where, "G.O.", "Mistral OCR", "Gemini"):
        assert word in html, word


def test_step2_lists_allowed_documents(client):
    html = client.get("/").text
    assert "community certificate" in html and "income certificate" in html
    # Bank details are never uploaded: the upload step never asks for a passbook. (The combined report may
    # still REMIND "🎒 Bring this: Bank passbook", like the scheme pages.)
    step2 = html.split('<section id="step2"')[1].split("</section>")[0]
    assert "passbook" not in step2.lower()


def test_page_has_retake_message(client):
    assert "Please retake a clearer photo." in client.get("/").text


# ---------- production CSS + multi-photo page (senior review fixes) ----------

def test_page_uses_local_css_not_cdn(client):
    html = client.get("/").text
    assert "cdn.jsdelivr.net" not in html and "/static/app.css?v=" in html
    css = client.get("/static/app.css")
    assert css.status_code == 200 and ".hidden{display:none}" in css.text


def test_page_keeps_earlier_photos(client):
    html = client.get("/").text
    # photos are added to a list with a Remove button; an upload never wipes the earlier cards
    assert "function addResults" in html and "current.push(r)" in html and "T.remove_photo" in html
    assert 'id="photo-count"' in html and "current.length + fileList.length > MAX_FILES" in html
    assert "current = results" not in html


def test_photo_texts_in_both_languages():
    from app.web.texts import TEXTS
    for lang in ("en", "ta"):
        assert "{n}" in TEXTS[lang]["photos_added"] and "{max}" in TEXTS[lang]["photos_added"]
        assert TEXTS[lang]["remove_photo"] and TEXTS[lang]["max_reached"]


# ---------- UI redesign, stage 1: stepper, checklist, compact cards, sticky bar ----------

@pytest.mark.parametrize("lang", ["en", "ta"])
def test_progress_stepper_has_four_steps(client, lang):
    html = client.get(f"/?lang={lang}").text
    assert 'id="stepper"' in html and f'aria-label="{TEXTS[lang]["progress_label"]}"' in html
    for n, label in enumerate(TEXTS[lang]["stepper"], start=1):
        assert f'data-step="{n}"' in html and label in html
    assert 'data-step="5"' not in html
    assert 'setAttribute("aria-current", "step")' in html  # JS marks the current step for screen readers


def test_document_checklist_follows_the_scheme(client):
    html = client.get("/").text
    for doc in ("aadhaar", "community", "income", "marksheet"):
        assert f'data-doc="{doc}"' in html
    # required documents come from rules/*.yaml: Pudhumai Penn needs only Aadhaar + marksheet
    assert '"pudhumai_penn": ["aadhaar", "marksheet"]' in html
    assert '"bc_mbc_dnc_postmatric": ["aadhaar", "community", "income", "marksheet"]' in html
    # the scheme is chosen in Step 2, before the photos, because it decides the checklist
    assert html.index('id="scheme"') < html.index('id="checklist"') < html.index('id="camera-input"')


def test_cards_fold_after_confirm_and_photo_can_be_enlarged(client):
    html = client.get("/").text
    assert "function buildCard" in html and "T.details_confirmed" in html and "T.edit" in html
    assert "r.confirmed = null" in html  # "Edit" asks for a new confirmation before the report uses it
    assert 'id="photo-dialog"' in html and "showModal()" in html


def test_sticky_next_action_bar_on_phones_only(client):
    html = client.get("/").text
    bar = html[html.index('id="next-bar"'):]
    bar = bar[:bar.index(">")]
    assert "fixed" in bar and "bottom-0" in bar and "lg:hidden" in bar and "no-print" in bar
    assert 'id="next-btn"' in html and 'filesInput.click()' in html


def test_stage1_texts_in_both_languages():
    for lang in ("en", "ta"):
        t = TEXTS[lang]
        assert len(t["stepper"]) == 4 and "Step 4" in TEXTS["en"]["step4"] and "படி 4" in TEXTS["ta"]["step4"]
        assert "{doc}" in t["bar_add"] and "{doc}" in t["bar_check"] and "{docs}" in t["still_needed"]


# ---------- UI redesign, stage 2: readability + accessibility ----------

@pytest.mark.parametrize("lang", ["en", "ta"])
def test_first_screen_has_value_line_trust_badges_and_student_note(client, lang):
    html = client.get(f"/?lang={lang}").text
    t = TEXTS[lang]
    assert f">{t['hero']}</h1>" in html and len(t["badges"]) == 3
    for badge in t["badges"]:
        assert badge in html
    assert html.count(t["footer_note"]) >= 2  # under the badges and in the footer


def test_readable_sizes_and_big_tap_targets(client):
    html = client.get("/").text
    assert "text-xs" not in html  # nothing smaller than 14 px; body copy is text-base (16 px)
    assert html.count("upload-btn block") == 2 and html.count("min-h-12 py-3") >= 2  # both upload buttons >= 48 px
    assert html.count('class="flex min-h-12 items-start gap-3 py-3 cursor-pointer">') == 2  # consent + 18+ rows
    assert 'class="mt-0.5 h-6 w-6' in html
    assert 'class="inline-flex min-h-12 items-center rounded-full' in html  # language toggle


def test_focus_outline_and_tamil_line_height_in_css(client):
    css = client.get("/static/app.css").text
    assert ":focus-visible" in css and ".upload-btn:focus-within" in css
    assert ":lang(ta)" in css


def test_photos_are_read_one_by_one_with_a_progress_message(client):
    html = client.get("/").text
    # one /api/extract call per photo (same API and checks), so the page can say "Photo 2 of 3"
    assert 'form.append("files", f)' in html and "T.reading_photo" in html
    assert 'role="status"' in html and 'setAttribute("role", "alert")' in html and "prefers-reduced-motion" in html
    for lang in ("en", "ta"):
        assert "{i}" in TEXTS[lang]["reading_photo"] and "{n}" in TEXTS[lang]["reading_photo"]


# ---------- UI redesign, stage 3: report + print ----------

def test_status_card_and_fix_chip_texts_cover_every_status():
    for lang in ("en", "ta"):
        t = TEXTS[lang]
        assert set(t["status_meaning"]) == set(t["report_status"])  # one-line meaning for every status
        assert set(t["status_chip"]) == {"fail", "warn", "confirm"}
        icons = {"fail": "❌", "warn": "⚠️", "confirm": "❔"}
        for k, chip in t["status_chip"].items():  # icon AND a word, never colour alone
            assert chip.startswith(icons[k]) and len(chip) > len(icons[k]) + 1
        assert "{date}" in t["printed_on"]


def test_report_has_big_status_card_numbered_cards_and_short_links(client):
    html = client.get("/").text
    assert "T.status_meaning[data.status]" in html and "text-5xl" in html  # big score
    assert "T.status_chip[s.priority]" in html and "num.textContent = k + 1" in html
    assert "new URL(url).hostname" in html and '" ↗"' in html  # "bcw.tn.gov.in ↗"
    assert "T.sources_title" in html  # full addresses listed once, so they show on paper


def test_print_layout_is_a4_report_only(client):
    html = client.get("/").text
    style = html[html.index("@media print"):]
    style = style[:style.index("</style>")]
    assert "size: A4" in style and ".print-only { display: block" in style and "break-inside: avoid" in style
    assert ".no-print, header, footer, dialog { display: none" in style
    # photos, forms, questions and the phone bar are all marked no-print
    for el_id in ("step1", "step2", "step3", "next-bar", "photo-dialog", "save-box"):
        tag = html[html.index(f'id="{el_id}"'):]
        assert "no-print" in tag[:tag.index(">")], el_id
    assert "T.printed_on" in html and "T.footer_note" in html  # date + "student project" on paper


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_step1_folds_to_one_line_after_agreeing(client, lang):
    html = client.get(f"/?lang={lang}").text
    t = TEXTS[lang]
    assert t["consent_folded"].startswith("✅") and "18+" in t["consent_folded"]
    assert 'id="consent-folded"' in html and t["consent_folded"] in html and t["view_details"] in html
    # the checkboxes are inside the foldable notice, and the folded line starts hidden
    assert html.index('id="consent-full"') < html.index('id="agree"') < html.index('id="adult"')
    folded = html[html.index('id="consent-folded"'):]
    assert " hidden>" in folded[:folded.index(">") + 1]
    assert "if (agree.checked && adult.checked) foldConsent(true)" in html and "foldConsent(false)" in html


# ---------- UI round 2: desktop layout + phone fixes ----------

def test_containers_phone_tablet_desktop(client):
    html = client.get("/").text
    assert html.count("max-w-xl md:max-w-3xl lg:max-w-6xl") == 3  # header, main, footer
    assert "lg:grid lg:grid-cols-12" in html and 'class="min-w-0 lg:col-span-8"' in html


def test_desktop_sticky_side_panel_replaces_the_phone_bar(client):
    html = client.get("/").text
    side = html[html.index('<aside id="side-panel"'):html.index("</aside>")]
    assert "lg:col-span-4" in side and "lg:sticky lg:top-6" in side and side.count("hidden lg:") == 1
    assert 'class="stepper-v"' in side and 'class="doc-checklist' in side and "photo-count" in side
    assert 'id="side-next-btn"' in side and 'id="report-side"' in side
    for n in range(1, 5):
        assert f'data-step="{n}"' in side
    bar = html[html.index('id="next-bar"'):]
    assert "lg:hidden" in bar[:bar.index(">")]
    assert 'querySelectorAll("#stepper li, .stepper-v li")' in html and 'querySelectorAll(".doc-checklist li")' in html


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_desktop_hero_how_it_works(client, lang):
    html = client.get(f"/?lang={lang}").text
    t = TEXTS[lang]
    assert len(t["how_steps"]) == 3 and t["how_title"] in html
    for line in t["how_steps"]:
        assert line in html


def test_report_pieces_move_to_side_panel_on_desktop_and_back_for_print(client):
    html = client.get("/").text
    assert 'window.matchMedia("(min-width: 1024px)")' in html
    assert "reportSide.replaceChildren(...[parts.card, saveBox, parts.sources]" in html
    assert 'addEventListener("beforeprint"' in html and 'addEventListener("afterprint"' in html
    assert "#side-panel { display: block !important" in html  # fallback: never lose the status card on paper


def test_desktop_photo_cards_and_readable_width(client):
    html = client.get("/").text
    assert '" lg:grid lg:grid-cols-[11rem_1fr]"' in html and "lg:flex-col" in html
    assert "lg:grid lg:grid-cols-2 lg:gap-x-4 lg:gap-y-3" in html  # form fields in two columns
    assert html.count("max-w-prose") >= 4


def test_phone_fixes_round_2(client):
    html = client.get("/").text
    # 8. bottom padding follows the bar's real height
    assert "pb-[var(--bar-h,7rem)] lg:pb-0" in html and "--bar-h" in html and "new ResizeObserver" in html
    # 9. after the report the bar prints; "See my report" is gone, the shortcut shows only when the report is off screen
    assert '[T.print_btn, "print"]' in html and "T.bar_report," not in html
    assert "nextReportBtn.hidden = !(reportShown && !reportInView)" in html and "IntersectionObserver" in html
    # 10. shorter Tamil bar text
    assert TEXTS["ta"]["bar_agree"] == "☑️ இரண்டு பெட்டிகளையும் டிக் செய்யவும்"
    # 11. Tamil headline one size smaller on phones
    ta = client.get("/?lang=ta").text
    assert '<h1 class="text-lg max-w-prose' in ta and '<h1 class="text-xl max-w-prose' in html


# ---------- UI round 3 ----------

def test_side_panel_stepper_always_first_and_sources_are_links(client):
    html = client.get("/").text
    side = html[html.index('<aside id="side-panel"'):html.index("</aside>")]
    assert side.index('class="stepper-v"') < side.index('id="report-side"')
    assert "order-first" not in side  # nothing is ever placed above the stepper
    # official sources: "site ↗" links on screen, the full address only on paper
    assert 'link.classList.add("print:hidden")' in html and '"hidden break-all print:inline"' in html
