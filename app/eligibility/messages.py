"""Static English + Tamil texts for eligibility results. Used on the page and when Gemini is not available."""

TITLES = {
    "en": {
        "course_level": "Course level",
        "community": "Community",
        "income": "Family income",
        "gender": "Gender",
        "govt_school_6_12": "Classes 6–12 in a Government school",
        "institution_and_medium": "School type and medium of instruction",
        "first_graduate": "First graduate in the family",
        "admitted_via_counselling": "Seat through single-window counselling (TNEA)",
        "course_stream": "Type of course",
        "school_type": "School type",
        "class_number": "Class",
        "college_type": "College type",
        "hostel_type": "Where you stay (hostel)",
    },
    "ta": {
        "course_level": "படிப்பு நிலை",
        "community": "சமூகப் பிரிவு",
        "income": "குடும்ப ஆண்டு வருமானம்",
        "gender": "பாலினம்",
        "govt_school_6_12": "6–12 ஆம் வகுப்பு அரசுப் பள்ளியில்",
        "institution_and_medium": "பள்ளி வகை மற்றும் பயிற்று மொழி",
        "first_graduate": "குடும்பத்தின் முதல் பட்டதாரி",
        "admitted_via_counselling": "ஒற்றைச் சாளரக் கலந்தாய்வு (TNEA) மூலம் இடம்",
        "course_stream": "படிப்பின் வகை",
        "school_type": "பள்ளி வகை",
        "class_number": "வகுப்பு",
        "college_type": "கல்லூரி வகை",
        "hostel_type": "தங்குமிடம் (விடுதி)",
    },
}

RESULTS = {
    "en": {
        "eligible": "Meets the official rule.",
        "not_eligible": "Does not meet the official rule.",
        "needs_confirmation": "Not decided: the official sources are unclear or disagree. Please confirm with the department.",
        "answer_missing": "Not decided: this detail is missing.",
        "not_asked": "Not checked here: please read the official rule below and check it yourself.",
        "not_covered": "Not decided: we have no rule for this course level yet.",
        "needs_more_detail": "Not decided: above this limit only some courses qualify.",
    },
    "ta": {
        "eligible": "அதிகாரப்பூர்வ விதிக்கு பொருந்துகிறது.",
        "not_eligible": "அதிகாரப்பூர்வ விதிக்கு பொருந்தவில்லை.",
        "needs_confirmation": "முடிவு செய்யவில்லை: அதிகாரப்பூர்வ தகவல்கள் தெளிவாக இல்லை அல்லது முரண்படுகின்றன. துறையிடம் உறுதி செய்யவும்.",
        "answer_missing": "முடிவு செய்யவில்லை: இந்த விவரம் இல்லை.",
        "not_asked": "இங்கே சரிபார்க்கவில்லை: கீழே உள்ள அதிகாரப்பூர்வ விதியைப் படித்து நீங்களே சரிபார்க்கவும்.",
        "not_covered": "முடிவு செய்யவில்லை: இந்தப் படிப்பு நிலைக்கு இன்னும் விதி இல்லை.",
        "needs_more_detail": "முடிவு செய்யவில்லை: இந்த வரம்புக்கு மேல் சில படிப்புகளுக்கு மட்டுமே தகுதி உண்டு.",
    },
}

OVERALL = {
    "en": {
        "eligible": "You look eligible on every rule we could check.",
        "not_eligible": "You do not meet at least one official rule.",
        "unknown": "We can't decide yet: see the items marked \"not decided\".",
    },
    "ta": {
        "eligible": "நாங்கள் சரிபார்த்த எல்லா விதிகளுக்கும் நீங்கள் தகுதியானவராகத் தெரிகிறது.",
        "not_eligible": "குறைந்தது ஒரு அதிகாரப்பூர்வ விதிக்கு நீங்கள் பொருந்தவில்லை.",
        "unknown": "இப்போது முடிவு செய்ய முடியவில்லை: \"முடிவு செய்யவில்லை\" எனக் குறிக்கப்பட்டவற்றைப் பார்க்கவும்.",
    },
}

SOURCE_WORD = {"en": "Source", "ta": "மூலம்"}

# For every "not decided" item: what the answer depends on (a rule file can give a more exact line) ...
DEPENDS = {
    "en": {
        "course_level": "It depends on your course level this year.",
        "community": "It depends on the community written on your community certificate.",
        "income": "It depends on your family's annual income (income certificate) and the limit for your course and college.",
        "gender": "It depends on the gender in your confirmed Aadhaar details.",
        "govt_school_6_12": "It depends on the type of school you studied in from class 6 to 12.",
        "institution_and_medium": "It depends on your school type and medium of instruction.",
    },
    "ta": {
        "course_level": "இது இந்த ஆண்டு உங்கள் படிப்பு நிலையைப் பொறுத்தது.",
        "community": "இது உங்கள் சாதிச் சான்றிதழில் உள்ள சமூகப் பிரிவைப் பொறுத்தது.",
        "income": "இது உங்கள் குடும்ப ஆண்டு வருமானம் (வருமானச் சான்றிதழ்) மற்றும் உங்கள் படிப்பு, கல்லூரிக்கான வரம்பைப் பொறுத்தது.",
        "gender": "இது நீங்கள் உறுதி செய்த ஆதார் விவரத்தில் உள்ள பாலினத்தைப் பொறுத்தது.",
        "govt_school_6_12": "இது 6 முதல் 12 ஆம் வகுப்பு வரை நீங்கள் படித்த பள்ளியின் வகையைப் பொறுத்தது.",
        "institution_and_medium": "இது உங்கள் பள்ளி வகை மற்றும் பயிற்று மொழியைப் பொறுத்தது.",
    },
}
MISSING_HINT = {"en": "Please fill in this detail above.", "ta": "மேலே இந்த விவரத்தை நிரப்பவும்."}
# ... and where to confirm it.
CONFIRM = {"en": "Confirm with your college scholarship cell or the official portal.",
           "ta": "உங்கள் கல்லூரி கல்வி உதவித்தொகைப் பிரிவு அல்லது அதிகாரப்பூர்வ இணையதளத்தில் உறுதி செய்யவும்."}


def help_line(cond: dict, lang: str) -> str | None:
    """For an unknown result: what it depends on + where to confirm. None for decided results."""
    if cond["result"] != "unknown":
        return None
    lang = lang if lang in TITLES else "en"
    depends = (cond.get("depends") or {}).get(lang) or DEPENDS[lang].get(cond["code"], "")
    extra = MISSING_HINT[lang] if cond.get("reason") == "answer_missing" else ""
    return " ".join(x for x in (depends, extra, CONFIRM[lang]) if x)


def condition_text(cond: dict, lang: str) -> dict:
    """{title, text, help} for one engine result (help only when unknown)."""
    lang = lang if lang in TITLES else "en"
    key = cond["reason"] if cond["result"] == "unknown" else cond["result"]
    return {"title": TITLES[lang].get(cond["code"], cond["code"]), "text": RESULTS[lang][key],
            "help": help_line(cond, lang)}


def static_explanation(result: dict, lang: str) -> str:
    """Plain explanation built only from codes + official source URLs (the Gemini fallback)."""
    lang = lang if lang in TITLES else "en"
    lines = [OVERALL[lang][result["result"]]]
    for c in result["conditions"]:
        t = condition_text(c, lang)
        src = f" ({SOURCE_WORD[lang]}: {c['citation']['source_url']})" if c.get("citation") else ""
        lines.append(f"• {t['title']}: {t['text']}{src}")
        if t["help"]:
            lines.append(f"  👉 {t['help']}")
    return "\n".join(lines)
