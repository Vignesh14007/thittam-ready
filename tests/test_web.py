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


# ---------- POST /api/mask ----------
import base64
import tempfile

from starlette.formparsers import MultiPartParser

from app.privacy.aadhaar_mask import MaskResult
from app.web import routes
from tests.test_aadhaar_mask import _fake_aadhaar, _png_with_text, needs_tesseract

JPEG_MAGIC = b"\xff\xd8\xff"
CONSENT = {"consent": "yes", "adult": "yes"}


def _post(client, files, data=CONSENT):
    return client.post("/api/mask", data=data, files=[("files", f) for f in files])


@needs_tesseract
def test_api_mask_good_png(client):
    n = _fake_aadhaar(seed=11)
    png = _png_with_text(f"{n[:4]} {n[4:8]} {n[8:]}")
    r = _post(client, [("doc.png", png, "image/png")])
    assert r.status_code == 200
    [res] = r.json()["results"]
    assert res["count"] >= 1 and res["confirmed"] >= 1 and res["mime"] == "image/jpeg"
    assert res["needs_review"] is False
    assert base64.b64decode(res["image"]).startswith(JPEG_MAGIC)


def test_api_mask_several_files_without_aadhaar(client, monkeypatch):
    monkeypatch.setattr(routes, "mask_image", lambda b: MaskResult(image=b"\xff\xd8\xffmasked"))
    files = [(f"p{i}.jpg", JPEG_MAGIC + b"fake", "image/jpeg") for i in range(5)]
    r = _post(client, files)
    assert r.status_code == 200
    assert [x["count"] for x in r.json()["results"]] == [0] * 5


def test_api_mask_rejects_wrong_type(client):
    r = _post(client, [("notes.txt", b"hello", "text/plain")])
    assert r.status_code == 415
    assert r.json()["detail"] == {"code": "bad_type", "index": 1}


def test_api_mask_rejects_fake_jpg(client):
    # Named .jpg and claims to be JPEG, but the bytes are a PDF: we check the real bytes.
    r = _post(client, [("photo.jpg", b"%PDF-1.7 fake", "image/jpeg")])
    assert r.status_code == 415


def test_api_mask_rejects_too_big(client):
    big = JPEG_MAGIC + b"0" * routes.MAX_FILE_BYTES  # 5 MB + 3 bytes
    r = _post(client, [("ok.jpg", JPEG_MAGIC + b"x", "image/jpeg"), ("big.jpg", big, "image/jpeg")])
    assert r.status_code == 413
    assert r.json()["detail"] == {"code": "too_big", "index": 2}


def test_api_mask_rejects_more_than_5(client):
    files = [(f"p{i}.jpg", JPEG_MAGIC + b"x", "image/jpeg") for i in range(6)]
    assert _post(client, files).status_code == 400


def test_api_mask_needs_consent_and_18_plus(client):
    file = [("p.jpg", JPEG_MAGIC + b"x", "image/jpeg")]
    assert _post(client, file, data={"consent": "yes"}).json()["detail"]["code"] == "consent_required"
    assert _post(client, file, data={}).status_code == 400


def test_api_mask_unreadable_image(client):
    r = _post(client, [("broken.jpg", JPEG_MAGIC + b"not really a jpeg", "image/jpeg")])
    assert r.status_code == 422
    assert r.json()["detail"] == {"code": "unreadable", "index": 1}


def test_uploads_never_written_to_disk(client, monkeypatch):
    # If any upload rolled over from memory to a temp file on disk, this would raise.
    def no_disk(self):
        raise AssertionError("upload was written to disk")
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", no_disk)
    monkeypatch.setattr(routes, "mask_image", lambda b: MaskResult(image=b"\xff\xd8\xffmasked"))
    three_mb = JPEG_MAGIC + b"0" * (3 * 1024 * 1024)  # bigger than Starlette's 1 MB default
    assert _post(client, [("big.jpg", three_mb, "image/jpeg")]).status_code == 200
    assert MultiPartParser.spool_max_size >= routes.MAX_BODY_BYTES


def test_grievance_email_in_footer_and_privacy(client):
    assert "mailto:grievance@example.com" in client.get("/").text
    assert "mailto:grievance@example.com" in client.get("/privacy?lang=ta").text


def test_step2_lists_allowed_documents(client):
    html = client.get("/").text
    assert "community certificate" in html and "income certificate" in html
    assert "passbook" not in html


def test_api_mask_needs_review_returns_no_image(client, monkeypatch):
    monkeypatch.setattr(routes, "mask_image", lambda b: MaskResult(image=None, needs_review=True))
    r = _post(client, [("card.jpg", JPEG_MAGIC + b"x", "image/jpeg")])
    assert r.status_code == 200
    [res] = r.json()["results"]
    assert res["needs_review"] is True and res["image"] is None


def test_page_has_retake_message(client):
    assert "Please retake a clearer photo." in client.get("/").text
