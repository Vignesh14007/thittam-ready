"""Aadhaar masking tests. Only FAKE numbers made up for testing: never real documents."""
import random
import shutil
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.bot import telegram_handler as bot
from app.db import users
from app.privacy.aadhaar_mask import (
    is_valid_aadhaar,
    MaskResult,
    mask_image,
    mask_text,
    verhoeff_check_digit,
    verhoeff_ok,
)
from app.privacy.consent import hash_telegram_id

# Fake numbers with a correct Verhoeff check digit (not real Aadhaar numbers).
FAKE_VALID = "234567890124"
FAKE_VALID_2 = "987654321012"

needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")


# ---------- Verhoeff / is_valid_aadhaar ----------

def test_verhoeff_textbook_example():
    assert verhoeff_check_digit("236") == "3"
    assert verhoeff_ok("2363")
    assert not verhoeff_ok("2364")


@pytest.mark.parametrize("number", [FAKE_VALID, FAKE_VALID_2, "2345 6789 0124", "2345-6789-0124"])
def test_valid_aadhaar(number):
    assert is_valid_aadhaar(number)


@pytest.mark.parametrize("number", [
    "234567890125",   # wrong check digit
    "234567890142",   # two digits swapped (Verhoeff catches this)
    "134567890124",   # starts with 1
    "034567890124",   # starts with 0
    "23456789012",    # 11 digits
    "2345678901245",  # 13 digits
    "23456789012a",   # not all digits
    "",
])
def test_invalid_aadhaar(number):
    assert not is_valid_aadhaar(number)


def test_wrong_check_digit_always_fails():
    base = "23456789012"
    good = verhoeff_check_digit(base)
    for d in "0123456789":
        assert is_valid_aadhaar(base + d) == (d == good)


# ---------- mask_text ----------

@pytest.mark.parametrize("text, expected", [
    ("Aadhaar: 2345 6789 0124", "Aadhaar: XXXX XXXX 0124"),
    ("Aadhaar: 234567890124", "Aadhaar: XXXX XXXX 0124"),
    ("2345-6789-0124 and 9876 5432 1012", "XXXX XXXX 0124 and XXXX XXXX 1012"),
    ("Misread 2345 6789 0125", "Misread XXXX XXXX 0125"),  # bad checksum: masked anyway (fail closed)
    ("Starts with 1: 1234 5678 9012", "Starts with 1: XXXX XXXX 9012"),  # OCR may misread the 1st digit
    ("VID 9123 4567 8901 2345", "VID XXXX XXXX XXXX 2345"),  # 16-digit VID: first 12 hidden
    ("VID 9123456789012345", "VID XXXX XXXX XXXX 2345"),
    ("2-sided 2345 6789 0124 and VID 9123-4567-8901-2345",
     "2-sided XXXX XXXX 0124 and VID XXXX XXXX XXXX 2345"),
    ("Phone 9876543210", "Phone 9876543210"),               # 10 digits: left alone
    ("ID 12345678901234", "ID 12345678901234"),             # longer number: left alone
    ("No numbers here", "No numbers here"),
])
def test_mask_text(text, expected):
    assert mask_text(text) == expected


# ---------- mask_image ----------

def _fake_aadhaar(seed: int) -> str:
    rnd = random.Random(seed)
    base = str(rnd.randint(2, 9)) + "".join(str(rnd.randint(0, 9)) for _ in range(10))
    return base + verhoeff_check_digit(base)


def _png_with_text(text: str) -> bytes:
    img = Image.new("RGB", (1200, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.text((60, 110), text, fill="black", font=ImageFont.load_default(size=64))
    out = BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _png_lines(*lines: str, size=(1200, 400)) -> bytes:
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=56)
    for i, line in enumerate(lines):
        draw.text((60, 60 + i * 110), line, fill="black", font=font)
    out = BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _spaced(n: str) -> str:
    return " ".join(n[i:i + 4] for i in range(0, len(n), 4))


@needs_tesseract
def test_mask_image_hides_fake_aadhaar():
    number = _fake_aadhaar(seed=7)
    assert is_valid_aadhaar(number)

    res = mask_image(_png_with_text(_spaced(number)))
    assert res.confirmed == 1 and res.possible == 0
    assert not res.needs_review and res.image

    # Masking again finds nothing: the first 8 digits are no longer readable.
    assert mask_image(res.image).numbers == 0


@needs_tesseract
def test_misread_number_still_masked():
    # Like an OCR slip: valid number with the last digit changed, so the checksum FAILS.
    good = _fake_aadhaar(seed=7)
    misread = good[:-1] + str((int(good[-1]) + 1) % 10)
    assert not is_valid_aadhaar(misread)

    res = mask_image(_png_with_text(_spaced(misread)))
    assert res.possible == 1 and res.confirmed == 0  # labelled "possible", but still masked
    assert mask_image(res.image).numbers == 0


@needs_tesseract
def test_vid_masked():
    vid = "9" + "".join(str(random.Random(3).randint(0, 9)) for _ in range(15))  # fake 16 digits
    res = mask_image(_png_with_text(_spaced(vid)))
    assert res.vids == 1
    assert mask_image(res.image).numbers == 0


def _qr_png() -> bytes:
    qr = cv2.QRCodeEncoder.create().encode("FAKE TEST DATA - not a real Aadhaar QR")
    qr = cv2.resize(qr, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)  # make it big
    canvas = np.full((qr.shape[0] + 200, qr.shape[1] + 200), 255, np.uint8)
    canvas[100:-100, 100:-100] = qr
    return cv2.imencode(".png", canvas)[1].tobytes()


@needs_tesseract
def test_qr_code_blacked_out():
    png = _qr_png()
    assert cv2.QRCodeDetector().detect(cv2.imdecode(np.frombuffer(png, np.uint8), 1))[0]  # readable before

    res = mask_image(png)
    assert res.qr_codes == 1
    before = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    masked = cv2.imdecode(np.frombuffer(res.image, np.uint8), cv2.IMREAD_GRAYSCALE)
    qr_pixels = before < 128
    assert (masked[qr_pixels] < 50).all()  # every dark QR module is now under black
    assert not cv2.QRCodeDetector().detect(cv2.cvtColor(masked, cv2.COLOR_GRAY2BGR))[0]


@needs_tesseract
def test_aadhaar_words_without_number_need_review():
    res = mask_image(_png_lines("Government of India", "Aadhaar"))
    assert res.needs_review and res.numbers == 0
    assert res.image is None  # fail closed: the image is not handed back at all


@needs_tesseract
def test_aadhaar_words_with_number_no_review():
    res = mask_image(_png_lines("Government of India", _spaced(_fake_aadhaar(seed=7))))
    assert res.numbers == 1 and not res.needs_review and res.image


@needs_tesseract
def test_plain_document_no_review():
    res = mask_image(_png_lines("Income Certificate", "Annual income 72000"))
    assert res.numbers == 0 and not res.needs_review and res.image


def test_mask_image_rejects_non_image():
    with pytest.raises(ValueError):
        mask_image(b"this is not an image")


# ---------- bot handler ----------

TG_ID = 777


@pytest.fixture
def onboarded(monkeypatch, session_factory):
    monkeypatch.setattr(bot, "SessionLocal", session_factory)
    with session_factory() as db:
        user = users.get_or_create_user(db, hash_telegram_id(TG_ID, "test-salt"))
        users.record_consent(db, user)
        users.confirm_age(db, user)


def _photo_update(data: bytes):
    async def download_to_memory(buf):
        buf.write(data)

    tg_file = SimpleNamespace(download_to_memory=download_to_memory)
    photo = SimpleNamespace(file_size=len(data), get_file=AsyncMock(return_value=tg_file))
    msg = SimpleNamespace(photo=[photo], document=None, reply_text=AsyncMock(), reply_photo=AsyncMock())
    return SimpleNamespace(effective_user=SimpleNamespace(id=TG_ID), message=msg), msg


async def test_bot_sends_masked_photo(onboarded, monkeypatch):
    monkeypatch.setattr(bot, "mask_image", lambda b: MaskResult(image=b"masked", confirmed=1))
    upd, msg = _photo_update(b"fake-image-bytes")
    await bot.on_photo_or_document(upd, None)
    assert msg.reply_text.call_args_list[0].args[0] == "Checking… ⏳"
    assert msg.reply_photo.call_args.kwargs["caption"] == "Aadhaar masked ✅ (1 found)"


async def test_bot_says_when_no_aadhaar(onboarded, monkeypatch):
    monkeypatch.setattr(bot, "mask_image", lambda b: MaskResult(image=b"masked"))
    upd, msg = _photo_update(b"fake-image-bytes")
    await bot.on_photo_or_document(upd, None)
    assert msg.reply_photo.call_args.kwargs["caption"] == "No Aadhaar number found"


async def test_bot_friendly_error(onboarded):
    upd, msg = _photo_update(b"not an image")  # real mask_image raises ValueError
    await bot.on_photo_or_document(upd, None)
    msg.reply_photo.assert_not_awaited()
    assert "couldn't read" in msg.reply_text.call_args.args[0]


async def test_bot_needs_review_sends_no_photo(onboarded, monkeypatch):
    monkeypatch.setattr(bot, "mask_image", lambda b: MaskResult(image=None, needs_review=True))
    upd, msg = _photo_update(b"fake-image-bytes")
    await bot.on_photo_or_document(upd, None)
    msg.reply_photo.assert_not_awaited()
    assert "retake" in msg.reply_text.call_args.args[0]


@pytest.mark.parametrize("word, expected", [
    ("1234", "1234"), ("12O4", "1204"), ("S678", "5678"), ("9O12,", "9012"),
    ("Name", None), ("OOOO", None), ("", None),
])
def test_ocr_letter_slips_read_as_digits(word, expected):
    from app.privacy.aadhaar_mask import _as_digits
    assert _as_digits(word) == expected
