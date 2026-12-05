"""Website texts in English and Tamil. Both languages must have the same keys (a test checks this)."""

LANGS = ("en", "ta")

TEXTS: dict[str, dict] = {
    "en": {
        "html_lang": "en",
        "other_lang": "ta",
        "other_lang_label": "தமிழ்",
        "title": "Thittam Ready: check your documents before you apply",
        "tagline": "Check your scholarship documents before you apply. Free. No login.",
        "step1": "Step 1: Read and agree",
        "consent_title": "Before you upload",
        "consent_points": [
            "Your document photos are read in our server's memory and deleted right after the check.",
            "The first 8 digits of any Aadhaar number are blacked out on our server before anything else happens.",
            "We do not store your name, Aadhaar number or document images. There is no account or login.",
            "If our own text reader can't read a certificate or marksheet, its masked image may be sent to "
            "Mistral OCR (France) to read it. Aadhaar cards are never sent to any outside service.",
            "The explanation of your result is written by Google Gemini using only anonymous results "
            "(like \"name matches: no\"), never your name or documents.",
            "This is a student project, not a government service. Always confirm with the official portal.",
        ],
        "agree": "I have read this and I agree.",
        "adult": "I am 18 years old or older.",
        "step2": "Step 2: Add your document photos",
        "step2_hint": "Aadhaar, community certificate, income certificate, marksheet. Up to 5 photos "
                      "(JPG/PNG, max 5 MB each). Photos must be clear and well lit.",
        "locked": "Tick both boxes above to continue.",
        "take_photo": "📷 Take a photo",
        "choose_files": "🖼️ Choose from gallery",
        "step3": "Step 3: Your result",
        "result_placeholder": "Your readiness report will appear here.",
        "checking": "Checking… ⏳",
        "aadhaar_masked": "Aadhaar masked ✅ ({n} found)",
        "no_aadhaar": "No Aadhaar number found",
        "qr_hidden": "QR code hidden ✅",
        "needs_review": "⚠️ We couldn't hide the Aadhaar number automatically. Please retake a clearer photo.",
        "err_too_many": "Please choose at most 5 photos.",
        "photos_added": "{n} of {max} photos added. Add the next document one at a time, or check the details below.",
        "max_reached": "You have added 5 photos, the most allowed. Remove one to add another.",
        "remove_photo": "🗑️ Remove this photo",
        "err_bad_type": "Photo {i} is not a JPG or PNG image. Please choose a JPG or PNG photo.",
        "err_too_big": "Photo {i} is bigger than 5 MB. Please choose a smaller photo.",
        "err_unreadable": "Photo {i} could not be read. Please try a clear, well-lit photo.",
        "err_generic": "😕 Sorry, something went wrong. Please try again.",
        "check_details": "Please check these details",
        "check_hint": "We read these from your photo. Computers make mistakes: fix anything that is wrong.",
        "doc_types": {"aadhaar": "Aadhaar card", "community": "Community certificate",
                      "income": "Income certificate", "marksheet": "SSLC marksheet",
                      "unknown": "Unknown document"},
        "unknown_doc": "We couldn't tell what this document is. Please upload an Aadhaar card, community "
                       "certificate, income certificate or SSLC marksheet.",
        "field_labels": {"name": "Name", "parent_name": "Father's / mother's name", "dob": "Date of birth",
                         "gender": "Gender", "community": "Community", "annual_income": "Annual income (₹)",
                         "issue_date": "Date of issue"},
        "genders": {"male": "Male", "female": "Female", "transgender": "Transgender"},
        "communities": {"BC": "BC", "MBC": "MBC", "DNC": "DNC", "SC": "SC", "ST": "ST", "OC": "OC"},
        "choose": "Choose…",
        "low_conf": "Please check",
        "confirm": "These details are correct",
        "confirmed": "✅ Thank you. These details are checked on our server and not saved anywhere.",
        "scheme_label": "Scheme",
        "report_title": "Readiness check",
        "score_label": "Readiness score: {n}/100",
        "score_note": "Score = 100 − 25 for each ❌ − 10 for each ⚠️. Items to confirm don't lower it. "
                      "0 if you are not eligible for the scheme.",
        "report_status": {"ready": "✅ Ready to apply", "to_confirm": "❔ Almost ready: a few things to confirm",
                          "check_needed": "⚠️ Please check a few details",
                          "fix_needed": "❌ Fix these problems before you apply",
                          "not_eligible": "⛔ Not eligible for this scheme"},
        "not_eligible_banner": "Not eligible for this scheme",
        "not_eligible_reason": "Reason (official rule)",
        "fix_plan_title": "Your fix plan",
        "priority_labels": {"fail": "❌ Fix first", "warn": "⚠️ Then check", "confirm": "❔ To confirm"},
        "no_steps": "Nothing to fix. 🎉",
        "whats_ok": "Already fine",
        "official_source": "Official source",
        "print_btn": "🖨️ Print / Save as PDF",
        "calendar_btn": "📅 Add deadline to calendar",
        "save_note": "The PDF and the calendar file are made by your own browser. Nothing is sent to our server "
                     "or saved.",
        "deadline_event": "Last date to apply: {scheme}",
        "err_rate_limited": "⏳ You have uploaded many photos in a short time. Please wait about 10 minutes and try "
                            "again. This keeps the free service working for every student.",
        "confirm_all": "Press \"These details are correct\" on every document to see your readiness check.",
        "not_checked": "Not checked yet",
        "elig_title": "Scheme eligibility",
        "elig_note": "We use only official government pages. Your answers are not saved.",
        "course_label": "Your course this year",
        "course_levels": {"class_11_12": "Class 11–12", "diploma": "Diploma / ITI", "ug": "UG degree",
                          "pg": "PG degree"},
        "school_label": "Did you study classes 6–12 in a Government or Government-aided school?",
        "school_options": {"government": "Yes, Government school",
                           "rte_then_government": "Classes 6–8 in a private school under RTE, 9–12 in a Government school",
                           "aided": "Yes, Government-aided school", "no": "No"},
        "college_type_label": "Your college type (if you are in college)",
        "college_types": {"government": "Government", "aided": "Government-aided", "self_financing": "Self-financing"},
        "ug_course_label": "Is your UG course a 3-year degree or a 4-year professional course?",
        "ug_courses": {"degree_3yr": "3-year degree (B.A., B.Sc., B.Com. …)",
                       "professional_4yr": "4-year professional course (B.E., B.Tech. …)"},
        "seat_quota_label": "Did you get your seat through Government quota or management quota?",
        "seat_quotas": {"government": "Government quota (counselling)", "management": "Management quota"},
        "first_grad_label": "Are you the first graduate in your family?",
        "yes_no": {"yes": "Yes", "no": "No"},
        "elig_results": {"eligible": "✅ Looks eligible", "not_eligible": "❌ Not eligible",
                         "unknown": "❔ Can't decide yet"},
        "official_rule": "Official rule",
        "why_unknown": "Why not decided",
        "checked_on": "checked on",
        "explained_by_ai": "Explained by AI using only official text. Always read the official source.",
        "err_bad_request": "😕 Some details could not be read. Please check the form and try again.",
        "footer_note": "Student project, not a government service.",
        "grievance": "Grievance contact",
        "privacy_link": "Privacy policy",
        "privacy_title": "Privacy policy",
        "privacy_updated": "Last updated: 5 December 2026",
        "privacy_sections": [
            ("Who we are", "Thittam Ready is a free student project from Tamil Nadu. It is not a government "
             "service and is not linked to any government department."),
            ("What we collect", "Only the document photos you choose to upload, for one check. You don't create "
             "an account, and we don't ask for your phone number or email."),
            ("How we use it", "We read your documents to find problems (name or date of birth mismatch, missing "
             "or expired certificates) and to check scheme eligibility. Nothing else."),
            ("What we keep", "Nothing personal. Photos are processed in memory and deleted as soon as the check "
             "finishes. We never store Aadhaar numbers, names or document images. Our hosting provider may "
             "keep standard technical logs (like IP addresses) for a short time for security."),
            ("Aadhaar", "The first 8 digits of any Aadhaar number are blacked out on our own server before "
             "any other step. The full number never leaves our server."),
            ("Where your data is processed",
             "1) Our app server on Render (Singapore): your photos are read and Aadhaar-masked here, in memory "
             "only. 2) Neon database (Singapore): holds only public government rule text (G.O.s) used for "
             "explanations, never your data. 3) Mistral OCR (France), backup only: if our own reader can't read a "
             "community or income certificate or a marksheet, its masked image may be sent. Aadhaar cards, unclear "
             "photos and unknown documents are never sent. 4) Google Gemini: gets only anonymous result codes "
             "(like \"income: unknown\") and official rule text, never your name, numbers or documents."),
            ("Age", "This service is for people aged 18 and above."),
            ("Your rights", "Under India's Digital Personal Data Protection Act 2023 you can withdraw consent "
             "at any time: just close the page. Because we keep nothing, there is nothing left to delete."),
        ],
        "back": "← Back to the check",
    },
    "ta": {
        "html_lang": "ta",
        "other_lang": "en",
        "other_lang_label": "English",
        "title": "திட்டம் Ready: விண்ணப்பிக்கும் முன் உங்கள் ஆவணங்களைச் சரிபாருங்கள்",
        "tagline": "உதவித்தொகைக்கு விண்ணப்பிக்கும் முன் உங்கள் ஆவணங்களைச் சரிபாருங்கள். இலவசம். உள்நுழைவு தேவையில்லை.",
        "step1": "படி 1: படித்து ஒப்புக்கொள்ளுங்கள்",
        "consent_title": "பதிவேற்றும் முன்",
        "consent_points": [
            "உங்கள் ஆவணப் புகைப்படங்கள் எங்கள் சர்வரின் நினைவகத்தில் படிக்கப்பட்டு, சரிபார்ப்பு முடிந்தவுடன் நீக்கப்படும்.",
            "வேறு எதுவும் செய்வதற்கு முன், ஆதார் எண்ணின் முதல் 8 இலக்கங்கள் எங்கள் சர்வரிலேயே மறைக்கப்படும்.",
            "உங்கள் பெயர், ஆதார் எண், ஆவணப் படங்கள் எதையும் நாங்கள் சேமிப்பதில்லை. கணக்கு அல்லது உள்நுழைவு இல்லை.",
            "எங்கள் சொந்த உரை வாசிப்பான் ஒரு சான்றிதழையோ மதிப்பெண் பட்டியலையோ படிக்க முடியாவிட்டால், அதன் மறைக்கப்பட்ட "
            "படம் Mistral OCR (பிரான்ஸ்) சேவைக்கு அனுப்பப்படலாம். ஆதார் அட்டை எந்த வெளிச் சேவைக்கும் அனுப்பப்படாது.",
            "உங்கள் முடிவின் விளக்கத்தை Google Gemini எழுதும்; அதற்கு அடையாளமற்ற முடிவுகள் மட்டுமே "
            "(\"பெயர் பொருந்துகிறதா: இல்லை\" போன்றவை) அனுப்பப்படும். உங்கள் பெயரோ ஆவணங்களோ அனுப்பப்படாது.",
            "இது ஒரு மாணவர் திட்டம், அரசு சேவை அல்ல. அதிகாரப்பூர்வ இணையதளத்தில் எப்போதும் உறுதிசெய்யுங்கள்.",
        ],
        "agree": "இதைப் படித்தேன், ஒப்புக்கொள்கிறேன்.",
        "adult": "எனக்கு 18 வயது அல்லது அதற்கு மேல்.",
        "step2": "படி 2: உங்கள் ஆவணப் புகைப்படங்களைச் சேர்க்கவும்",
        "step2_hint": "ஆதார், சாதிச் சான்றிதழ், வருமானச் சான்றிதழ், மதிப்பெண் பட்டியல். அதிகபட்சம் 5 புகைப்படங்கள் "
                      "(JPG/PNG, ஒவ்வொன்றும் அதிகபட்சம் 5 MB). புகைப்படங்கள் தெளிவாகவும் நல்ல வெளிச்சத்திலும் இருக்க வேண்டும்.",
        "locked": "தொடர, மேலே உள்ள இரண்டு பெட்டிகளையும் டிக் செய்யவும்.",
        "take_photo": "📷 புகைப்படம் எடு",
        "choose_files": "🖼️ கேலரியிலிருந்து தேர்ந்தெடு",
        "step3": "படி 3: உங்கள் முடிவு",
        "result_placeholder": "உங்கள் தயார்நிலை அறிக்கை இங்கே தோன்றும்.",
        "checking": "சரிபார்க்கிறோம்… ⏳",
        "aadhaar_masked": "ஆதார் எண் மறைக்கப்பட்டது ✅ ({n} கண்டறியப்பட்டது)",
        "no_aadhaar": "ஆதார் எண் எதுவும் கண்டறியப்படவில்லை",
        "qr_hidden": "QR குறியீடு மறைக்கப்பட்டது ✅",
        "needs_review": "⚠️ ஆதார் எண்ணைத் தானாக மறைக்க முடியவில்லை. தயவுசெய்து இன்னும் தெளிவான புகைப்படம் எடுத்து மீண்டும் அனுப்பவும்.",
        "err_too_many": "அதிகபட்சம் 5 புகைப்படங்களைத் தேர்ந்தெடுக்கவும்.",
        "photos_added": "{max} இல் {n} புகைப்படங்கள் சேர்க்கப்பட்டன. அடுத்த ஆவணத்தை ஒவ்வொன்றாகச் சேர்க்கவும், அல்லது கீழே உள்ள விவரங்களைச் சரிபார்க்கவும்.",
        "max_reached": "அதிகபட்சமான 5 புகைப்படங்களைச் சேர்த்துவிட்டீர்கள். இன்னொன்றைச் சேர்க்க ஒன்றை நீக்கவும்.",
        "remove_photo": "🗑️ இந்தப் புகைப்படத்தை நீக்கு",
        "err_bad_type": "புகைப்படம் {i} JPG அல்லது PNG படம் அல்ல. JPG அல்லது PNG புகைப்படத்தைத் தேர்ந்தெடுக்கவும்.",
        "err_too_big": "புகைப்படம் {i} 5 MB-க்கு மேல் உள்ளது. சிறிய புகைப்படத்தைத் தேர்ந்தெடுக்கவும்.",
        "err_unreadable": "புகைப்படம் {i}-ஐப் படிக்க முடியவில்லை. தெளிவான, நல்ல வெளிச்சத்தில் எடுத்த புகைப்படத்தை முயலவும்.",
        "err_generic": "😕 மன்னிக்கவும், ஏதோ தவறு நடந்தது. மீண்டும் முயலவும்.",
        "check_details": "இந்த விவரங்களைச் சரிபாருங்கள்",
        "check_hint": "இவை உங்கள் புகைப்படத்திலிருந்து படிக்கப்பட்டவை. கணினி தவறு செய்யலாம்: தவறானதைத் திருத்துங்கள்.",
        "doc_types": {"aadhaar": "ஆதார் அட்டை", "community": "சாதிச் சான்றிதழ்",
                      "income": "வருமானச் சான்றிதழ்", "marksheet": "பத்தாம் வகுப்பு மதிப்பெண் சான்றிதழ்",
                      "unknown": "தெரியாத ஆவணம்"},
        "unknown_doc": "இது என்ன ஆவணம் என்று கண்டறிய முடியவில்லை. ஆதார் அட்டை, சாதிச் சான்றிதழ், வருமானச் "
                       "சான்றிதழ் அல்லது பத்தாம் வகுப்பு மதிப்பெண் சான்றிதழைப் பதிவேற்றவும்.",
        "field_labels": {"name": "பெயர்", "parent_name": "தந்தை / தாய் பெயர்", "dob": "பிறந்த தேதி",
                         "gender": "பாலினம்", "community": "வகுப்பு", "annual_income": "ஆண்டு வருமானம் (₹)",
                         "issue_date": "வழங்கிய தேதி"},
        "genders": {"male": "ஆண்", "female": "பெண்", "transgender": "திருநங்கை"},
        "communities": {"BC": "பிற்படுத்தப்பட்டோர் (BC)", "MBC": "மிகவும் பிற்படுத்தப்பட்டோர் (MBC)",
                        "DNC": "சீர்மரபினர் (DNC)", "SC": "ஆதிதிராவிடர் (SC)", "ST": "பழங்குடியினர் (ST)",
                        "OC": "முற்பட்டோர் (OC)"},
        "choose": "தேர்ந்தெடு…",
        "low_conf": "சரிபாருங்கள்",
        "confirm": "இந்த விவரங்கள் சரியானவை",
        "confirmed": "✅ நன்றி. இந்த விவரங்கள் எங்கள் சர்வரில் சரிபார்க்கப்படும்; எங்கும் சேமிக்கப்படாது.",
        "scheme_label": "திட்டம்",
        "report_title": "தயார்நிலைச் சரிபார்ப்பு",
        "score_label": "தயார்நிலை மதிப்பெண்: {n}/100",
        "score_note": "மதிப்பெண் = 100 − ஒவ்வொரு ❌-க்கும் 25 − ஒவ்வொரு ⚠️-க்கும் 10. உறுதி செய்ய வேண்டியவை "
                      "மதிப்பெண்ணைக் குறைக்காது. திட்டத்திற்குத் தகுதி இல்லையெனில் 0.",
        "report_status": {"ready": "✅ விண்ணப்பிக்கத் தயார்",
                          "to_confirm": "❔ கிட்டத்தட்ட தயார்: சில விஷயங்களை உறுதி செய்யவும்",
                          "check_needed": "⚠️ சில விவரங்களைச் சரிபாருங்கள்",
                          "fix_needed": "❌ விண்ணப்பிக்கும் முன் இந்தப் பிரச்சினைகளைச் சரிசெய்யவும்",
                          "not_eligible": "⛔ இந்தத் திட்டத்திற்குத் தகுதி இல்லை"},
        "not_eligible_banner": "இந்தத் திட்டத்திற்குத் தகுதி இல்லை",
        "not_eligible_reason": "காரணம் (அதிகாரப்பூர்வ விதி)",
        "fix_plan_title": "உங்கள் திருத்தத் திட்டம்",
        "priority_labels": {"fail": "❌ முதலில் சரிசெய்யவும்", "warn": "⚠️ பிறகு சரிபாருங்கள்",
                            "confirm": "❔ உறுதி செய்ய வேண்டியவை"},
        "no_steps": "சரிசெய்ய எதுவும் இல்லை. 🎉",
        "whats_ok": "ஏற்கெனவே சரியாக உள்ளவை",
        "official_source": "அதிகாரப்பூர்வ மூலம்",
        "print_btn": "🖨️ அச்சிடு / PDF ஆகச் சேமி",
        "calendar_btn": "📅 கடைசித் தேதியை நாட்காட்டியில் சேர்",
        "save_note": "PDF-ம் நாட்காட்டிக் கோப்பும் உங்கள் உலாவியிலேயே உருவாக்கப்படும். எதுவும் எங்கள் சர்வருக்கு "
                     "அனுப்பப்படுவதோ சேமிக்கப்படுவதோ இல்லை.",
        "deadline_event": "விண்ணப்பிக்கக் கடைசித் தேதி: {scheme}",
        "err_rate_limited": "⏳ குறுகிய நேரத்தில் பல புகைப்படங்களைப் பதிவேற்றியுள்ளீர்கள். சுமார் 10 நிமிடங்கள் காத்திருந்து "
                            "மீண்டும் முயலவும். இதனால் இந்த இலவசச் சேவை எல்லா மாணவர்களுக்கும் வேலை செய்யும்.",
        "confirm_all": "உங்கள் தயார்நிலைச் சரிபார்ப்பைக் காண, ஒவ்வொரு ஆவணத்திலும் \"இந்த விவரங்கள் சரியானவை\" என்பதை அழுத்தவும்.",
        "not_checked": "இன்னும் சரிபார்க்கப்படவில்லை",
        "elig_title": "திட்டத் தகுதி",
        "elig_note": "அதிகாரப்பூர்வ அரசு இணையப் பக்கங்களை மட்டுமே பயன்படுத்துகிறோம். உங்கள் பதில்கள் சேமிக்கப்படாது.",
        "course_label": "இந்த ஆண்டு உங்கள் படிப்பு",
        "course_levels": {"class_11_12": "11–12 ஆம் வகுப்பு", "diploma": "டிப்ளமா / ஐடிஐ",
                          "ug": "இளநிலைப் பட்டம் (UG)", "pg": "முதுநிலைப் பட்டம் (PG)"},
        "school_label": "6 முதல் 12 ஆம் வகுப்பு வரை அரசு அல்லது அரசு உதவி பெறும் பள்ளியில் படித்தீர்களா?",
        "school_options": {"government": "ஆம், அரசுப் பள்ளி",
                           "rte_then_government": "6–8 RTE மூலம் தனியார் பள்ளி, 9–12 அரசுப் பள்ளி",
                           "aided": "ஆம், அரசு உதவி பெறும் பள்ளி", "no": "இல்லை"},
        "college_type_label": "உங்கள் கல்லூரி வகை (கல்லூரியில் படித்தால்)",
        "college_types": {"government": "அரசுக் கல்லூரி", "aided": "அரசு உதவி பெறும் கல்லூரி",
                          "self_financing": "சுயநிதிக் கல்லூரி"},
        "ug_course_label": "உங்கள் இளநிலைப் படிப்பு 3 ஆண்டு பட்டப்படிப்பா அல்லது 4 ஆண்டு தொழில்முறைப் படிப்பா?",
        "ug_courses": {"degree_3yr": "3 ஆண்டு பட்டப்படிப்பு (B.A., B.Sc., B.Com. …)",
                       "professional_4yr": "4 ஆண்டு தொழில்முறைப் படிப்பு (B.E., B.Tech. …)"},
        "seat_quota_label": "உங்கள் இடம் அரசு ஒதுக்கீட்டிலா அல்லது நிர்வாக ஒதுக்கீட்டிலா கிடைத்தது?",
        "seat_quotas": {"government": "அரசு ஒதுக்கீடு (கலந்தாய்வு)", "management": "நிர்வாக ஒதுக்கீடு"},
        "first_grad_label": "உங்கள் குடும்பத்தில் நீங்கள் முதல் பட்டதாரியா?",
        "yes_no": {"yes": "ஆம்", "no": "இல்லை"},
        "elig_results": {"eligible": "✅ தகுதியானவராகத் தெரிகிறது", "not_eligible": "❌ தகுதி இல்லை",
                         "unknown": "❔ இப்போது முடிவு செய்ய முடியவில்லை"},
        "official_rule": "அதிகாரப்பூர்வ விதி",
        "why_unknown": "ஏன் முடிவு செய்யவில்லை",
        "checked_on": "சரிபார்த்த தேதி",
        "explained_by_ai": "அதிகாரப்பூர்வ உரையை மட்டும் வைத்து AI விளக்கியது. அதிகாரப்பூர்வ மூலத்தையும் படிக்கவும்.",
        "err_bad_request": "😕 சில விவரங்களைப் படிக்க முடியவில்லை. படிவத்தைச் சரிபார்த்து மீண்டும் முயலவும்.",
        "footer_note": "மாணவர் திட்டம், அரசு சேவை அல்ல.",
        "grievance": "புகார் தொடர்பு",
        "privacy_link": "தனியுரிமைக் கொள்கை",
        "privacy_title": "தனியுரிமைக் கொள்கை",
        "privacy_updated": "கடைசியாகப் புதுப்பிக்கப்பட்டது: 5 டிசம்பர் 2026",
        "privacy_sections": [
            ("நாங்கள் யார்", "திட்டம் Ready என்பது தமிழ்நாட்டைச் சேர்ந்த ஒரு இலவச மாணவர் திட்டம். இது அரசு சேவை அல்ல; "
             "எந்த அரசுத் துறையுடனும் தொடர்புடையது அல்ல."),
            ("நாங்கள் பெறுவது", "ஒரு சரிபார்ப்புக்காக நீங்கள் பதிவேற்றும் ஆவணப் புகைப்படங்கள் மட்டுமே. கணக்கு உருவாக்கத் "
             "தேவையில்லை; உங்கள் தொலைபேசி எண்ணோ மின்னஞ்சலோ கேட்பதில்லை."),
            ("எதற்காகப் பயன்படுத்துகிறோம்", "பிரச்சினைகளைக் கண்டறிய (பெயர் அல்லது பிறந்த தேதி பொருந்தாமை, இல்லாத அல்லது "
             "காலாவதியான சான்றிதழ்கள்) மற்றும் திட்டத் தகுதியைச் சரிபார்க்க மட்டுமே."),
            ("நாங்கள் வைத்திருப்பது", "தனிப்பட்ட எதுவும் இல்லை. புகைப்படங்கள் நினைவகத்தில் செயலாக்கப்பட்டு, சரிபார்ப்பு "
             "முடிந்தவுடன் நீக்கப்படும். ஆதார் எண், பெயர், ஆவணப் படங்களை நாங்கள் ஒருபோதும் சேமிப்பதில்லை. பாதுகாப்புக்காக "
             "எங்கள் ஹோஸ்டிங் நிறுவனம் சாதாரண தொழில்நுட்பப் பதிவுகளை (IP முகவரி போன்றவை) சிறிது காலம் வைத்திருக்கலாம்."),
            ("ஆதார்", "வேறு எந்தப் படிக்கும் முன், ஆதார் எண்ணின் முதல் 8 இலக்கங்கள் எங்கள் சொந்த சர்வரிலேயே மறைக்கப்படும். "
             "முழு எண் எங்கள் சர்வரை விட்டு வெளியே செல்லாது."),
            ("உங்கள் தரவு எங்கே செயலாக்கப்படுகிறது",
             "1) Render (சிங்கப்பூர்) இல் உள்ள எங்கள் சர்வர்: உங்கள் புகைப்படங்கள் இங்கே நினைவகத்தில் மட்டுமே "
             "படிக்கப்பட்டு, ஆதார் எண் மறைக்கப்படும். 2) Neon தரவுத்தளம் (சிங்கப்பூர்): விளக்கங்களுக்குப் பயன்படும் "
             "பொது அரசு விதி உரை (G.O.) மட்டுமே இதில் உள்ளது; உங்கள் தரவு அல்ல. 3) Mistral OCR (பிரான்ஸ்), மாற்று "
             "வழி மட்டும்: எங்கள் சொந்த வாசிப்பான் சாதிச் சான்றிதழ், வருமானச் சான்றிதழ் அல்லது மதிப்பெண் பட்டியலைப் "
             "படிக்க முடியாவிட்டால், அதன் மறைக்கப்பட்ட படம் அனுப்பப்படலாம். ஆதார் அட்டை, தெளிவில்லாத படங்கள், "
             "அடையாளம் தெரியாத ஆவணங்கள் ஒருபோதும் அனுப்பப்படாது. 4) Google Gemini: அடையாளமற்ற முடிவுக் "
             "குறியீடுகளும் (எ.கா. \"income: unknown\") அதிகாரப்பூர்வ விதி உரையும் மட்டுமே பெறும்; உங்கள் பெயர், "
             "எண்கள், ஆவணங்கள் ஒருபோதும் அனுப்பப்படாது."),
            ("வயது", "இந்தச் சேவை 18 வயது மற்றும் அதற்கு மேற்பட்டவர்களுக்கு மட்டுமே."),
            ("உங்கள் உரிமைகள்", "இந்தியாவின் டிஜிட்டல் தனிப்பட்ட தரவுப் பாதுகாப்புச் சட்டம் 2023-இன் கீழ், எப்போது "
             "வேண்டுமானாலும் உங்கள் ஒப்புதலைத் திரும்பப் பெறலாம்: பக்கத்தை மூடினால் போதும். நாங்கள் எதையும் "
             "வைத்திருக்காததால், நீக்க வேண்டியது எதுவும் இல்லை."),
        ],
        "back": "← சரிபார்ப்புக்குத் திரும்பு",
    },
}


def get_texts(lang: str | None) -> dict:
    """Texts for `lang`; anything unknown falls back to English."""
    return TEXTS[lang] if lang in LANGS else TEXTS["en"]
