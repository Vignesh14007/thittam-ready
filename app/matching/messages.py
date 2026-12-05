"""Static titles and fix steps for every result code, in English and Tamil (no LLM yet).

These texts never contain a personal value: only document-type names are filled in ({doc}, {docs}).
The page shows the user's own names/dates next to them, locally in the browser.
"""

TITLES = {
    "en": {
        "name_match": "Name matches: {docs}",
        "name_check": "Name is slightly different: {docs}",
        "name_mismatch": "Name does not match: {docs}",
        "name_odd_one": "{doc} name is different from your other documents",
        "name_empty": "Name is empty: {docs}",
        "dob_match": "Date of birth matches: {docs}",
        "dob_year_only": "Only the year of birth can be compared: {docs}",
        "dob_mismatch": "Date of birth does not match: {docs}",
        "dob_odd_one": "{doc} date of birth is different from your other documents",
        "dob_empty": "Date of birth is empty: {docs}",
        "gender_match": "Gender matches: {docs}",
        "gender_mismatch": "Gender does not match: {docs}",
        "doc_present": "{doc} uploaded",
        "doc_missing": "{doc} is missing",
        "cert_valid": "{doc} is still valid",
        "cert_expired": "{doc} has expired",
        "issue_date_empty": "Date of issue is empty: {docs}",
        "issue_date_future": "Date of issue is in the future: {docs}",
        "expiry_not_checked": "Expiry not checked for {docs}: the validity period is not yet confirmed "
                              "from the official G.O.",
    },
    "ta": {
        "name_match": "பெயர் பொருந்துகிறது: {docs}",
        "name_check": "பெயரில் சிறு வேறுபாடு உள்ளது: {docs}",
        "name_mismatch": "பெயர் பொருந்தவில்லை: {docs}",
        "name_odd_one": "{doc}: பெயர் உங்கள் மற்ற ஆவணங்களிலிருந்து வேறுபடுகிறது",
        "name_empty": "பெயர் காலியாக உள்ளது: {docs}",
        "dob_match": "பிறந்த தேதி பொருந்துகிறது: {docs}",
        "dob_year_only": "பிறந்த ஆண்டை மட்டுமே ஒப்பிட முடிந்தது: {docs}",
        "dob_mismatch": "பிறந்த தேதி பொருந்தவில்லை: {docs}",
        "dob_odd_one": "{doc}: பிறந்த தேதி உங்கள் மற்ற ஆவணங்களிலிருந்து வேறுபடுகிறது",
        "dob_empty": "பிறந்த தேதி காலியாக உள்ளது: {docs}",
        "gender_match": "பாலினம் பொருந்துகிறது: {docs}",
        "gender_mismatch": "பாலினம் பொருந்தவில்லை: {docs}",
        "doc_present": "{doc} பதிவேற்றப்பட்டது",
        "doc_missing": "{doc} இல்லை",
        "cert_valid": "{doc} இன்னும் செல்லுபடியாகும்",
        "cert_expired": "{doc} காலாவதியாகிவிட்டது",
        "issue_date_empty": "வழங்கிய தேதி காலியாக உள்ளது: {docs}",
        "issue_date_future": "வழங்கிய தேதி எதிர்காலத்தில் உள்ளது: {docs}",
        "expiry_not_checked": "{docs}: காலாவதி சரிபார்க்கப்படவில்லை; செல்லுபடிக் காலம் அதிகாரப்பூர்வ அரசாணையிலிருந்து "
                              "இன்னும் உறுதிசெய்யப்படவில்லை.",
    },
}

FIXES = {
    "en": {
        "check_name": "Compare the names letter by letter. If they really differ, get them corrected "
                      "before you apply.",
        "fix_name": "Update the name at an Aadhaar Seva Kendra, or get the certificate corrected at the office "
                    "that issued it, so that every document shows the same name.",
        "fix_name_aadhaar": "Your other documents agree with each other. Update the name on your Aadhaar at an "
                            "Aadhaar Seva Kendra so that it matches them.",
        "fix_name_certificate": "Your other documents agree with each other. Get this certificate corrected at the "
                                "office that issued it, or apply for a corrected one at an e-Sevai centre.",
        "fix_name_marksheet": "Your other documents agree with each other. Ask your school or the exam board to "
                              "correct the name on your marksheet.",
        "fix_dob_aadhaar": "Your other documents agree with each other. Update the date of birth on your Aadhaar at "
                           "an Aadhaar Seva Kendra so that it matches them.",
        "fix_dob_certificate": "Your other documents agree with each other. Get this certificate corrected at the "
                               "office that issued it, or apply for a corrected one at an e-Sevai centre.",
        "fix_dob_marksheet": "Your other documents agree with each other. Ask your school or the exam board to "
                             "correct the date of birth on your marksheet.",
        "fill_field": "This detail is empty. Type it in the form above exactly as it is printed on the document.",
        "fix_dob": "Update the date of birth at an Aadhaar Seva Kendra, or get the marksheet corrected by your "
                   "school / exam board, so that both show the same date.",
        "update_aadhaar_dob": "Your Aadhaar shows only the year of birth. Update the full date of birth at an "
                              "Aadhaar Seva Kendra.",
        "fix_gender": "Update the gender at an Aadhaar Seva Kendra, or get the certificate corrected at the "
                      "office that issued it.",
        "get_aadhaar": "Upload a photo of your Aadhaar card. If you don't have one, enrol at an Aadhaar Seva Kendra.",
        "get_community": "Upload your community certificate. You can apply for one at an e-Sevai centre.",
        "get_income": "Upload your income certificate. You can apply for one at an e-Sevai centre.",
        "get_marksheet": "Upload your SSLC marksheet. Ask your school for a copy if you don't have it.",
        "renew_certificate": "Apply for a new certificate at an e-Sevai centre before you apply for the scheme.",
        "check_issue_date": "Check the date of issue you typed; it is later than today.",
    },
    "ta": {
        "check_name": "பெயர்களை எழுத்துக்கு எழுத்து ஒப்பிடுங்கள். உண்மையில் வேறுபட்டால், விண்ணப்பிக்கும் முன் "
                      "திருத்திக்கொள்ளுங்கள்.",
        "fix_name": "எல்லா ஆவணங்களிலும் ஒரே பெயர் இருக்கும்படி, ஆதார் சேவை மையத்தில் பெயரைப் புதுப்பிக்கவும் அல்லது "
                    "சான்றிதழை வழங்கிய அலுவலகத்தில் திருத்தவும்.",
        "fix_name_aadhaar": "உங்கள் மற்ற ஆவணங்கள் ஒன்றோடொன்று பொருந்துகின்றன. அவற்றுடன் பொருந்தும்படி, ஆதார் சேவை "
                            "மையத்தில் உங்கள் ஆதாரில் உள்ள பெயரைப் புதுப்பிக்கவும்.",
        "fix_name_certificate": "உங்கள் மற்ற ஆவணங்கள் ஒன்றோடொன்று பொருந்துகின்றன. இந்தச் சான்றிதழை வழங்கிய "
                                "அலுவலகத்தில் திருத்தவும், அல்லது இ-சேவை மையத்தில் திருத்திய சான்றிதழுக்கு விண்ணப்பிக்கவும்.",
        "fix_name_marksheet": "உங்கள் மற்ற ஆவணங்கள் ஒன்றோடொன்று பொருந்துகின்றன. மதிப்பெண் சான்றிதழில் உள்ள பெயரைத் "
                              "திருத்த உங்கள் பள்ளியையோ தேர்வு வாரியத்தையோ அணுகவும்.",
        "fix_dob_aadhaar": "உங்கள் மற்ற ஆவணங்கள் ஒன்றோடொன்று பொருந்துகின்றன. அவற்றுடன் பொருந்தும்படி, ஆதார் சேவை "
                           "மையத்தில் உங்கள் ஆதாரில் உள்ள பிறந்த தேதியைப் புதுப்பிக்கவும்.",
        "fix_dob_certificate": "உங்கள் மற்ற ஆவணங்கள் ஒன்றோடொன்று பொருந்துகின்றன. இந்தச் சான்றிதழை வழங்கிய "
                               "அலுவலகத்தில் திருத்தவும், அல்லது இ-சேவை மையத்தில் திருத்திய சான்றிதழுக்கு விண்ணப்பிக்கவும்.",
        "fix_dob_marksheet": "உங்கள் மற்ற ஆவணங்கள் ஒன்றோடொன்று பொருந்துகின்றன. மதிப்பெண் சான்றிதழில் உள்ள பிறந்த "
                             "தேதியைத் திருத்த உங்கள் பள்ளியையோ தேர்வு வாரியத்தையோ அணுகவும்.",
        "fill_field": "இந்த விவரம் காலியாக உள்ளது. ஆவணத்தில் அச்சிடப்பட்டுள்ளபடியே மேலே உள்ள படிவத்தில் உள்ளிடவும்.",
        "fix_dob": "இரண்டிலும் ஒரே தேதி இருக்கும்படி, ஆதார் சேவை மையத்தில் பிறந்த தேதியைப் புதுப்பிக்கவும் அல்லது "
                   "பள்ளி / தேர்வு வாரியம் மூலம் மதிப்பெண் சான்றிதழைத் திருத்தவும்.",
        "update_aadhaar_dob": "உங்கள் ஆதாரில் பிறந்த ஆண்டு மட்டுமே உள்ளது. ஆதார் சேவை மையத்தில் முழு பிறந்த தேதியைப் "
                              "புதுப்பிக்கவும்.",
        "fix_gender": "ஆதார் சேவை மையத்தில் பாலினத்தைப் புதுப்பிக்கவும் அல்லது சான்றிதழை வழங்கிய அலுவலகத்தில் திருத்தவும்.",
        "get_aadhaar": "உங்கள் ஆதார் அட்டையின் புகைப்படத்தைப் பதிவேற்றவும். ஆதார் இல்லையெனில், ஆதார் சேவை மையத்தில் "
                       "பதிவு செய்யவும்.",
        "get_community": "உங்கள் சாதிச் சான்றிதழைப் பதிவேற்றவும். இ-சேவை மையத்தில் விண்ணப்பிக்கலாம்.",
        "get_income": "உங்கள் வருமானச் சான்றிதழைப் பதிவேற்றவும். இ-சேவை மையத்தில் விண்ணப்பிக்கலாம்.",
        "get_marksheet": "உங்கள் பத்தாம் வகுப்பு மதிப்பெண் சான்றிதழைப் பதிவேற்றவும். இல்லையெனில் உங்கள் பள்ளியில் "
                         "நகல் கேட்கவும்.",
        "renew_certificate": "திட்டத்திற்கு விண்ணப்பிக்கும் முன், இ-சேவை மையத்தில் புதிய சான்றிதழுக்கு விண்ணப்பிக்கவும்.",
        "check_issue_date": "நீங்கள் உள்ளிட்ட வழங்கிய தேதியைச் சரிபாருங்கள்; அது இன்றைய தேதிக்குப் பிறகு உள்ளது.",
    },
}
