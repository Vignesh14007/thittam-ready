"""Privacy shield: find Aadhaar numbers, VIDs and QR codes, and hide them.

FAIL CLOSED: when in doubt, mask. Any 12-digit (4-4-4) group is masked even if its
Verhoeff checksum fails, because OCR may misread one digit. Over-masking is safe;
under-masking leaks an Aadhaar. If an image looks like an Aadhaar card but nothing
could be masked, it is flagged needs_review and its image is NOT returned at all.

Everything runs locally and in memory. Nothing is written to disk and nothing is
sent to any cloud service. Only the last 4 digits stay visible (UIDAI masked format).
"""
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache

import cv2
import numpy as np
import pytesseract

# ---------- Verhoeff checksum (the check digit UIDAI uses for Aadhaar) ----------

_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]
_INV = [0, 4, 3, 2, 1, 5, 9, 8, 7, 6]


def verhoeff_ok(digits: str) -> bool:
    """True if the last digit is the correct Verhoeff check digit for the rest."""
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def verhoeff_check_digit(digits: str) -> str:
    """The check digit to append to `digits` (used to make fake test numbers)."""
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return str(_INV[c])


def is_valid_aadhaar(number: str) -> bool:
    """12 digits, first digit not 0 or 1, valid Verhoeff checksum. Spaces/hyphens are ignored."""
    digits = re.sub(r"[ -]", "", number)
    return bool(re.fullmatch(r"[2-9]\d{11}", digits)) and verhoeff_ok(digits)


# ---------- text ----------

# Not part of a longer number. Groups separated by one space/hyphen or nothing.
_VID_RE = re.compile(r"(?<!\d)(\d{4})[ -]?(\d{4})[ -]?(\d{4})[ -]?(\d{4})(?!\d)")
_AADHAAR_RE = re.compile(r"(?<!\d)(\d{4})[ -]?(\d{4})[ -]?(\d{4})(?!\d)")


def mask_text(text: str) -> str:
    """Hide Aadhaar numbers and VIDs in text. Fails closed: the checksum is NOT required.

    16-digit VID      -> 'XXXX XXXX XXXX 3456'  (first 12 hidden)
    12-digit Aadhaar  -> 'XXXX XXXX 9012'       (first 8 hidden, valid checksum or not)
    """
    text = _VID_RE.sub(lambda m: f"XXXX XXXX XXXX {m.group(4)}", text)  # VIDs first (longer)
    return _AADHAAR_RE.sub(lambda m: f"XXXX XXXX {m.group(3)}", text)


# ---------- image ----------

MAX_SIDE = 2000  # px; bigger photos are shrunk (faster OCR, less memory)
_PAD = 4  # px of extra black around each digit box
_QR_PAD = 12  # px of extra black around each QR code

# Words that mean "this is probably an Aadhaar card/letter".
_KEYWORDS_RE = re.compile(r"aadhaa?r|ஆதார்|आधार|government of india|\buidai\b|\bvid\b")

# Letters OCR often confuses with digits (O->0, I->1, S->5, B->8 ...).
_CONFUSABLE = str.maketrans({"O": "0", "o": "0", "D": "0", "I": "1", "l": "1", "|": "1",
                             "S": "5", "B": "8", "Z": "2"})


@dataclass
class OcrLine:
    """One line of text Tesseract read, with Aadhaar numbers already masked (mask_text)."""
    text: str
    conf: float  # 0-1: Tesseract's average word confidence for this line


@dataclass
class MaskResult:
    image: bytes | None  # masked JPEG; None when needs_review (fail closed: never send it anywhere)
    confirmed: int = 0  # 12-digit groups with a valid Verhoeff checksum
    possible: int = 0  # 12-digit groups whose checksum failed (maybe an OCR misread): masked anyway
    vids: int = 0  # 16-digit Virtual IDs (first 12 digits hidden)
    qr_codes: int = 0  # QR codes blacked out completely
    needs_review: bool = False  # looks like an Aadhaar document, but no number could be masked
    # Rule: OCR runs ONCE per image. These lines are reused for field extraction (app/extract).
    # Aadhaar numbers/VIDs are already replaced by XXXX. Kept in memory only; never stored or logged.
    ocr_lines: list[OcrLine] = field(default_factory=list)

    @property
    def numbers(self) -> int:
        return self.confirmed + self.possible + self.vids


@lru_cache
def _ocr_langs() -> str:
    """English + Tamil (+ Hindi if installed), so the keyword check can read ஆதார் / आधार."""
    have = set(pytesseract.get_languages(config=""))
    return "+".join(lang for lang in ("eng", "tam", "hin") if lang in have) or "eng"


def _shrink(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale >= 1:
        return img
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def _as_digits(word: str) -> str | None:
    """'1234' -> '1234'; '12O4' -> '1204' (an OCR slip); 'Name' -> None."""
    word = word.strip().strip(".,:;")
    if word.isdigit():
        return word
    fixed = word.translate(_CONFUSABLE)
    if word and fixed.isdigit() and sum(c.isdigit() for c in word) >= 0.75 * len(word):
        return fixed
    return None


def _digit_words(data: dict) -> list[list[dict]]:
    """Group Tesseract's number-like words by line, in reading order."""
    lines: dict[tuple, list[dict]] = {}
    for i, raw in enumerate(data["text"]):
        digits = _as_digits(raw)
        if digits is None:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append({
            "digits": digits,
            "box": (data["left"][i], data["top"][i], data["width"][i], data["height"][i]),
        })
    return list(lines.values())


def _boxes_to_hide(words: list[dict], hide: int) -> list[tuple[int, int, int, int]]:
    """Boxes that cover the first `hide` digits of a run of words (e.g. '1234' '5678' '9012')."""
    boxes, offset = [], 0
    for w in words:
        n = len(w["digits"])
        x, y, bw, bh = w["box"]
        if offset + n <= hide:  # the whole word is hidden
            boxes.append((x, y, bw, bh))
        elif offset < hide:  # only the left part is (e.g. one 12-digit word)
            boxes.append((x, y, round(bw * (hide - offset) / n), bh))
        offset += n
    return boxes


def mentions_aadhaar(text: str) -> bool:
    """True if the text has any Aadhaar-like word (English, Tamil or Hindi). Used to fail closed."""
    return bool(_KEYWORDS_RE.search(unicodedata.normalize("NFC", text).lower()))


def _ocr_lines(data: dict) -> list[OcrLine]:
    """Tesseract words -> lines of text in reading order, each with its average confidence."""
    lines: dict[tuple, list[tuple[str, float]]] = {}
    for i, raw in enumerate(data["text"]):
        word = raw.strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append((word, max(float(data["conf"][i]), 0.0)))
    out = []
    for words in lines.values():
        text = unicodedata.normalize("NFC", " ".join(w for w, _ in words))
        out.append(OcrLine(text=mask_text(text), conf=sum(c for _, c in words) / len(words) / 100))
    return out


def _black_out(img: np.ndarray, x: int, y: int, w: int, h: int, pad: int) -> None:
    cv2.rectangle(img, (x - pad, y - pad), (x + w + pad, y + h + pad), (0, 0, 0), thickness=-1)


def _black_out_qr_codes(img: np.ndarray) -> int:
    """Aadhaar QR codes hold name, DOB, address and photo, so hide them completely."""
    detector = cv2.QRCodeDetector()
    found, points = detector.detectMulti(img)
    if not found or points is None:
        found, single = detector.detect(img)
        points = [single] if found and single is not None else []
    for quad in points:
        x, y, w, h = cv2.boundingRect(np.asarray(quad, dtype=np.int32).reshape(-1, 2))
        _black_out(img, x, y, w, h, _QR_PAD)
    return len(points)


def mask_image(image_bytes: bytes) -> MaskResult:
    """Black out Aadhaar numbers (first 8 digits), VIDs (first 12 digits) and QR codes.

    Fails closed: if the image mentions Aadhaar but no number could be masked,
    returns needs_review=True and image=None. Raises ValueError if the bytes are not an image.
    """
    img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Not a readable image")
    img = _shrink(img)
    result = MaskResult(image=None)

    # 1. Grey copy for OCR, taken BEFORE any blackout: the QR detector sometimes mistakes a block of
    #    text for a QR code, and OCR must still be able to read that text (name, DOB) for extraction.
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 2. QR codes first, on the untouched image.
    result.qr_codes = _black_out_qr_codes(img)

    # 3. OCR the words and their positions. This is the ONLY OCR run for this image.
    data = pytesseract.image_to_data(gray, lang=_ocr_langs(), output_type=pytesseract.Output.DICT)

    # 4. In each line, find runs of 1-4 number words that make 16 digits (VID) or 12 (Aadhaar).
    for words in _digit_words(data):
        i = 0
        while i < len(words):
            for size in (4, 3, 2, 1):
                run = words[i:i + size]
                joined = "".join(w["digits"] for w in run)
                if len(run) < size or len(joined) not in (12, 16):
                    continue
                if len(joined) == 16:
                    hide, result.vids = 12, result.vids + 1
                elif is_valid_aadhaar(joined):
                    hide, result.confirmed = 8, result.confirmed + 1
                else:  # checksum failed: maybe a misread digit. Mask anyway (fail closed).
                    hide, result.possible = 8, result.possible + 1
                for box in _boxes_to_hide(run, hide):
                    _black_out(img, *box, _PAD)
                i += size
                break
            else:
                i += 1

    # 5. Keep the text lines (numbers masked) so extraction can reuse this one OCR run.
    result.ocr_lines = _ocr_lines(data)
    del data

    # 6. Fail closed: Aadhaar words but no number masked -> don't return the image at all.
    if result.numbers == 0 and mentions_aadhaar(" ".join(line.text for line in result.ocr_lines)):
        result.needs_review = True
        return result

    ok, out = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise ValueError("Could not encode the masked image")
    result.image = out.tobytes()
    return result
