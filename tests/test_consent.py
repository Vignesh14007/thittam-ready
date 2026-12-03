import pytest

from app.privacy.consent import CONSENT_VERSION, TEXTS, hash_telegram_id, t


def test_hash_is_stable_and_not_raw_id():
    h1 = hash_telegram_id(987654321, "salt")
    assert h1 == hash_telegram_id(987654321, "salt")
    assert "987654321" not in h1
    assert len(h1) == 64


def test_different_salt_gives_different_hash():
    assert hash_telegram_id(1, "a") != hash_telegram_id(1, "b")


def test_missing_salt_raises():
    with pytest.raises(ValueError):
        hash_telegram_id(1, "")


def test_tamil_and_english_have_same_keys():
    assert TEXTS["en"].keys() == TEXTS["ta"].keys()


def test_consent_text_fills_placeholders():
    for lang in ("en", "ta"):
        text = t(lang, "consent", version="1.0", days=30)
        assert "{" not in text and "30" in text


def test_consent_v1_1_names_third_party_ai():
    assert CONSENT_VERSION == "1.1"
    for lang in ("en", "ta"):
        text = t(lang, "consent", version=CONSENT_VERSION, days=30)
        assert "Mistral" in text and "Sarvam" in text


def test_unknown_language_falls_back_to_english():
    assert t("xx", "lang_set") == TEXTS["en"]["lang_set"]
