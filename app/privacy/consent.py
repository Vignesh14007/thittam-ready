"""Consent notice, age gate and ID hashing (DPDP Act 2023 aligned).

Bump CONSENT_VERSION whenever the notice text changes, so we know
which version each user agreed to.
"""
import hashlib
import hmac

CONSENT_VERSION = "1.1"

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "welcome": (
            "🙏 Welcome to *Thittam Ready*!\n\n"
            "I check your documents *before* you apply for a scholarship or scheme, "
            "so your application doesn't get rejected for small mistakes.\n\n"
            "Please choose your language:"
        ),
        "consent": (
            "🔒 *Privacy notice (v{version})*\n\n"
            "*What I collect:* photos of documents you send (Aadhaar, community, income, marksheet).\n"
            "*Why:* only to check them for mismatches and eligibility.\n\n"
            "*How I protect you:*\n"
            "• Please send *Masked Aadhaar* only. If a full number appears, I blur it before processing.\n"
            "• Your documents (with Aadhaar already masked) are read by a third-party AI service: "
            "*Mistral* (France) or *Sarvam* (India). It does not store them or use them to train AI.\n"
            "• Your photos are *deleted right after reading*. I keep only the check results.\n"
            "• I never store your Aadhaar number.\n"
            "• All your data is auto-deleted after {days} days of inactivity.\n"
            "• Type /delete anytime to erase everything.\n\n"
            "This is guidance only. The government department makes the final decision.\n\n"
            "Do you agree?"
        ),
        "age": "Are you *18 years or older*?\n(Version 1 is for users aged 18+ only.)",
        "age_no": (
            "Sorry, this version is only for users aged 18 and above. "
            "Support for school students, with parent consent, is coming soon. 🙏"
        ),
        "consent_no": "No problem. Nothing was saved. Type /start if you change your mind.",
        "ready": (
            "✅ You're all set!\n\n"
            "Commands:\n"
            "/check – Check your documents for a scheme\n"
            "/lang – Change language\n"
            "/delete – Delete all your data\n"
            "/help – Help"
        ),
        "need_onboarding": "Please type /start first and accept the privacy notice.",
        "check_soon": "📄 Document checking is coming in the next update. Stay tuned!",
        "checking": "Checking… ⏳",
        "aadhaar_masked": "Aadhaar masked ✅ ({n} found)",
        "no_aadhaar": "No Aadhaar number found",
        "needs_review": "⚠️ We couldn't hide the Aadhaar number automatically. Please retake a clearer photo.",
        "send_image": "Please send the document as a photo or an image file (JPG/PNG).",
        "mask_error": "😕 Sorry, I couldn't read that image. Please try again with a clear, well-lit photo.",
        "delete_confirm": "⚠️ This will permanently delete all your data. Are you sure?",
        "deleted": "🗑️ All your data has been deleted. Type /start to begin again.",
        "delete_cancel": "Okay, nothing was deleted.",
        "nothing_to_delete": "You have no saved data.",
        "lang_set": "Language set to English.",
        "unknown": "I didn't understand that. Type /help to see what I can do.",
        "btn_agree": "✅ I agree",
        "btn_disagree": "❌ I don't agree",
        "btn_yes": "Yes, 18+",
        "btn_no": "No, under 18",
        "btn_delete_yes": "Yes, delete",
        "btn_delete_no": "Cancel",
    },
    "ta": {
        "welcome": (
            "🙏 *திட்டம் Ready*-க்கு வரவேற்கிறோம்!\n\n"
            "உதவித்தொகை அல்லது அரசுத் திட்டத்திற்கு விண்ணப்பிக்கும் *முன்பே* "
            "உங்கள் ஆவணங்களைச் சரிபார்க்கிறேன். சிறிய தவறுகளால் உங்கள் விண்ணப்பம் நிராகரிக்கப்படாது.\n\n"
            "உங்கள் மொழியைத் தேர்ந்தெடுக்கவும்:"
        ),
        "consent": (
            "🔒 *தனியுரிமை அறிவிப்பு (v{version})*\n\n"
            "*நான் சேகரிப்பது:* நீங்கள் அனுப்பும் ஆவணப் புகைப்படங்கள் "
            "(ஆதார், சாதிச் சான்றிதழ், வருமானச் சான்றிதழ், மதிப்பெண் சான்றிதழ்).\n"
            "*ஏன்:* பொருந்தாத விவரங்கள் மற்றும் தகுதியைச் சரிபார்க்க மட்டுமே.\n\n"
            "*உங்கள் பாதுகாப்பு:*\n"
            "• *Masked Aadhaar* மட்டும் அனுப்பவும். முழு எண் இருந்தால், அதை மறைத்த பிறகே பயன்படுத்துவேன்.\n"
            "• உங்கள் ஆவணங்களை (ஆதார் எண் ஏற்கனவே மறைக்கப்பட்ட பிறகு) ஒரு வெளி AI சேவை படிக்கும்: "
            "*Mistral* (பிரான்ஸ்) அல்லது *Sarvam* (இந்தியா). அது அவற்றைச் சேமிக்காது; "
            "AI-க்குப் பயிற்சி அளிக்கவும் பயன்படுத்தாது.\n"
            "• உங்கள் புகைப்படங்கள் படித்தவுடன் *உடனே நீக்கப்படும்*. சரிபார்ப்பு முடிவுகள் மட்டுமே சேமிக்கப்படும்.\n"
            "• உங்கள் ஆதார் எண்ணை நான் ஒருபோதும் சேமிக்க மாட்டேன்.\n"
            "• {days} நாட்கள் பயன்படுத்தாவிட்டால் உங்கள் தரவு தானாக நீக்கப்படும்.\n"
            "• எப்போது வேண்டுமானாலும் /delete என டைப் செய்து அனைத்தையும் நீக்கலாம்.\n\n"
            "இது வழிகாட்டுதல் மட்டுமே. இறுதி முடிவை அரசுத் துறையே எடுக்கும்.\n\n"
            "நீங்கள் ஒப்புக்கொள்கிறீர்களா?"
        ),
        "age": "உங்களுக்கு *18 வயது அல்லது அதற்கு மேல்* ஆகிறதா?\n(முதல் பதிப்பு 18+ வயதினருக்கு மட்டும்.)",
        "age_no": (
            "மன்னிக்கவும், இந்தப் பதிப்பு 18 வயது மற்றும் அதற்கு மேற்பட்டவர்களுக்கு மட்டுமே. "
            "பெற்றோர் ஒப்புதலுடன் பள்ளி மாணவர்களுக்கான வசதி விரைவில் வரும். 🙏"
        ),
        "consent_no": "பரவாயில்லை. எதுவும் சேமிக்கப்படவில்லை. மனம் மாறினால் /start என டைப் செய்யவும்.",
        "ready": (
            "✅ தயார்!\n\n"
            "கட்டளைகள்:\n"
            "/check – ஒரு திட்டத்திற்கான ஆவணங்களைச் சரிபார்க்க\n"
            "/lang – மொழியை மாற்ற\n"
            "/delete – உங்கள் எல்லாத் தரவையும் நீக்க\n"
            "/help – உதவி"
        ),
        "need_onboarding": "முதலில் /start என டைப் செய்து தனியுரிமை அறிவிப்பை ஏற்கவும்.",
        "check_soon": "📄 ஆவணச் சரிபார்ப்பு அடுத்த பதிப்பில் வரும். காத்திருங்கள்!",
        "checking": "சரிபார்க்கிறோம்… ⏳",
        "aadhaar_masked": "ஆதார் எண் மறைக்கப்பட்டது ✅ ({n} கண்டறியப்பட்டது)",
        "no_aadhaar": "ஆதார் எண் எதுவும் கண்டறியப்படவில்லை",
        "needs_review": "⚠️ ஆதார் எண்ணைத் தானாக மறைக்க முடியவில்லை. தயவுசெய்து இன்னும் தெளிவான புகைப்படம் எடுத்து மீண்டும் அனுப்பவும்.",
        "send_image": "ஆவணத்தைப் புகைப்படமாகவோ படக் கோப்பாகவோ (JPG/PNG) அனுப்பவும்.",
        "mask_error": "😕 மன்னிக்கவும், அந்தப் படத்தைப் படிக்க முடியவில்லை. தெளிவான, நல்ல வெளிச்சத்தில் எடுத்த புகைப்படத்துடன் மீண்டும் முயலவும்.",
        "delete_confirm": "⚠️ இது உங்கள் எல்லாத் தரவையும் நிரந்தரமாக நீக்கும். உறுதியா?",
        "deleted": "🗑️ உங்கள் எல்லாத் தரவும் நீக்கப்பட்டது. மீண்டும் தொடங்க /start என டைப் செய்யவும்.",
        "delete_cancel": "சரி, எதுவும் நீக்கப்படவில்லை.",
        "nothing_to_delete": "உங்கள் தரவு எதுவும் சேமிக்கப்படவில்லை.",
        "lang_set": "மொழி தமிழாக மாற்றப்பட்டது.",
        "unknown": "எனக்குப் புரியவில்லை. நான் என்ன செய்ய முடியும் என்று பார்க்க /help என டைப் செய்யவும்.",
        "btn_agree": "✅ ஒப்புக்கொள்கிறேன்",
        "btn_disagree": "❌ ஒப்புக்கொள்ளவில்லை",
        "btn_yes": "ஆம், 18+",
        "btn_no": "இல்லை, 18-க்குக் கீழ்",
        "btn_delete_yes": "ஆம், நீக்கு",
        "btn_delete_no": "ரத்து செய்",
    },
}


def t(lang: str, key: str, **kwargs) -> str:
    """Get a message in the user's language (falls back to English)."""
    text = TEXTS.get(lang, TEXTS["en"]).get(key) or TEXTS["en"][key]
    return text.format(**kwargs) if kwargs else text


def hash_telegram_id(telegram_id: int, salt: str) -> str:
    """Salted HMAC-SHA256 so a database leak can't reveal who the users are."""
    if not salt:
        raise ValueError("SECRET_SALT is not set. Add it to your .env file.")
    return hmac.new(salt.encode(), str(telegram_id).encode(), hashlib.sha256).hexdigest()
