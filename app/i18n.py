"""Internationalization (English, Kannada, Sanskrit/Hindi) and calendar labels."""

from __future__ import annotations

SUPPORTED_LANGUAGES = ("en", "kn", "sa")

LANGUAGE_NAMES = {
    "en": "English",
    "kn": "ಕನ್ನಡ (Kannada)",
    "sa": "संस्कृतम् / हिन्दी (Devanagari)",
}

DEVOTEE_PREFERRED_LANGUAGES = [
    ("en", "English"),
    ("kn", "ಕನ್ನಡ (Kannada)"),
    ("sa", "संस्कृतम् (Sanskrit)"),
    ("hi", "हिन्दी (Hindi)"),
    ("te", "తెలుగు (Telugu)"),
    ("ta", "தமிழ் (Tamil)"),
    ("ml", "മലയാളം (Malayalam)"),
    ("mr", "मराठी (Marathi)"),
    ("gu", "ગુજરાતી (Gujarati)"),
    ("bn", "বাংলা (Bengali)"),
    ("or", "ଓଡ଼ିଆ (Odia)"),
    ("other", "Other / ಇತರ"),
]

# 1-indexed (1..12) Amavasyanta Lunar Months
LUNAR_MONTHS = {
    1: {"en": "Chaitra", "kn": "ಚೈತ್ರ", "sa": "चैत्र"},
    2: {"en": "Vaishakha", "kn": "ವೈಶಾಖ", "sa": "वैशाख"},
    3: {"en": "Jyeshtha", "kn": "ಜ್ಯೇಷ್ಠ", "sa": "ज्येष्ठ"},
    4: {"en": "Ashadha", "kn": "ಆಷಾಢ", "sa": "आषाढ"},
    5: {"en": "Shravana", "kn": "ಶ್ರಾವಣ", "sa": "श्रावण"},
    6: {"en": "Bhadrapada", "kn": "ಭಾದ್ರಪದ", "sa": "भाद्रपद"},
    7: {"en": "Ashvayuja", "kn": "ಆಶ್ವಯುಜ", "sa": "आश्वयुज"},
    8: {"en": "Kartika", "kn": "ಕಾರ್ತಿಕ", "sa": "कार्तिक"},
    9: {"en": "Margashira", "kn": "ಮಾರ್ಗಶಿರ", "sa": "मार्गशीर्ष"},
    10: {"en": "Pushya", "kn": "ಪುಷ್ಯ", "sa": "पौष"},
    11: {"en": "Magha", "kn": "ಮಾಘ", "sa": "माघ"},
    12: {"en": "Phalguna", "kn": "ಫಾಲ್ಗುಣ", "sa": "फाल्गुन"},
}

# 1-indexed (1..12) Sidereal Solar Months
SOLAR_MONTHS = {
    1: {"en": "Mesha", "kn": "ಮೇಷ", "sa": "मेष"},
    2: {"en": "Vrishabha", "kn": "ವೃಷಭ", "sa": "वृषभ"},
    3: {"en": "Mithuna", "kn": "ಮಿಥುನ", "sa": "मिथुन"},
    4: {"en": "Karkataka", "kn": "ಕರ್ಕಾಟಕ", "sa": "कर्कटक"},
    5: {"en": "Simha", "kn": "ಸಿಂಹ", "sa": "सिंह"},
    6: {"en": "Kanya", "kn": "ಕನ್ಯಾ", "sa": "कन्या"},
    7: {"en": "Tula", "kn": "ತುಲಾ", "sa": "तुला"},
    8: {"en": "Vrischika", "kn": "ವೃಶ್ಚಿಕ", "sa": "वृश्चिक"},
    9: {"en": "Dhanu", "kn": "ಧನು", "sa": "धनु"},
    10: {"en": "Makara", "kn": "ಮಕರ", "sa": "मकर"},
    11: {"en": "Kumbha", "kn": "ಕುಂಭ", "sa": "कुम्भ"},
    12: {"en": "Meena", "kn": "ಮೀನ", "sa": "मीन"},
}

GREGORIAN_MONTHS = {
    1: {"en": "January", "kn": "ಜನವರಿ", "sa": "जनवरी"},
    2: {"en": "February", "kn": "ಫೆಬ್ರವರಿ", "sa": "फरवरी"},
    3: {"en": "March", "kn": "ಮಾರ್ಚ್", "sa": "मार्च"},
    4: {"en": "April", "kn": "ಏಪ್ರಿಲ್", "sa": "अप्रैल"},
    5: {"en": "May", "kn": "ಮೇ", "sa": "मई"},
    6: {"en": "June", "kn": "ಜೂನ್", "sa": "जून"},
    7: {"en": "July", "kn": "ಜುಲೈ", "sa": "जुलाई"},
    8: {"en": "August", "kn": "ಆಗಸ್ಟ್", "sa": "अगस्त"},
    9: {"en": "September", "kn": "ಸೆಪ್ಟೆಂಬರ್", "sa": "सितंबर"},
    10: {"en": "October", "kn": "ಅಕ್ಟೋಬರ್", "sa": "अक्टूबर"},
    11: {"en": "November", "kn": "ನವೆಂಬರ್", "sa": "नवंबर"},
    12: {"en": "December", "kn": "ಡಿಸೆಂಬರ್", "sa": "दिसंबर"},
}

PAKSHAS = {
    "shukla": {"en": "Shukla Paksha", "kn": "ಶುಕ್ಲ ಪಕ್ಷ", "sa": "शुक्ल पक्ष"},
    "krishna": {"en": "Krishna Paksha", "kn": "ಕೃಷ್ಣ ಪಕ್ಷ", "sa": "कृष्ण पक्ष"},
}

# 1-indexed (1..15); 15 is Purnima (Shukla) or Amavasya (Krishna)
TITHIS = {
    1: {"en": "Prathama", "kn": "ಪ್ರಥಮ", "sa": "प्रथमा"},
    2: {"en": "Dvitiya", "kn": "ದ್ವಿತೀಯ", "sa": "द्वितीया"},
    3: {"en": "Tritiya", "kn": "ತೃತೀಯ", "sa": "तृतीया"},
    4: {"en": "Chaturthi", "kn": "ಚತುರ್ಥಿ", "sa": "चतुर्थी"},
    5: {"en": "Panchami", "kn": "ಪಂಚಮಿ", "sa": "पञ्चमी"},
    6: {"en": "Shashthi", "kn": "ಷಷ್ಠಿ", "sa": "षष्ठी"},
    7: {"en": "Saptami", "kn": "ಸಪ್ತಮಿ", "sa": "सप्तमी"},
    8: {"en": "Ashtami", "kn": "ಅಷ್ಟಮಿ", "sa": "अष्टमी"},
    9: {"en": "Navami", "kn": "ನವಮಿ", "sa": "नवमी"},
    10: {"en": "Dashami", "kn": "ದಶಮಿ", "sa": "दशमी"},
    11: {"en": "Ekadashi", "kn": "ಏಕಾದಶಿ", "sa": "एकादशी"},
    12: {"en": "Dwadashi", "kn": "ದ್ವಾದಶಿ", "sa": "द्वादशी"},
    13: {"en": "Trayodashi", "kn": "ತ್ರಯೋದಶಿ", "sa": "त्रयोदशी"},
    14: {"en": "Chaturdashi", "kn": "ಚತುರ್ದಶಿ", "sa": "चतुर्दशी"},
    15: {"en": "Purnima / Amavasya", "kn": "ಹುಣ್ಣಿಮೆ / ಅಮಾವಾಸ್ಯೆ", "sa": "पूर्णिमा / अमावस्या"},
}

TITHI_15_NAMES = {
    "shukla": {"en": "Purnima", "kn": "ಹುಣ್ಣಿಮೆ (ಪೌರ್ಣಮಿ)", "sa": "पूर्णिमा"},
    "krishna": {"en": "Amavasya", "kn": "ಅಮಾವಾಸ್ಯೆ", "sa": "अमावस्या"},
}

# 1-indexed (1..27)
NAKSHATRAS = {
    1: {"en": "Ashwini", "kn": "ಅಶ್ವಿನಿ", "sa": "अश्विनी"},
    2: {"en": "Bharani", "kn": "ಭರಣಿ", "sa": "भरणी"},
    3: {"en": "Krittika", "kn": "ಕೃತ್ತಿಕಾ", "sa": "कृत्तिका"},
    4: {"en": "Rohini", "kn": "ರೋಹಿಣಿ", "sa": "रोहिणी"},
    5: {"en": "Mrigashira", "kn": "ಮೃಗಶಿರ", "sa": "मृगशीर्ष"},
    6: {"en": "Ardra", "kn": "ಆರ್ದ್ರಾ", "sa": "आर्द्रा"},
    7: {"en": "Punarvasu", "kn": "ಪುನರ್ವಸು", "sa": "पुनर्वसु"},
    8: {"en": "Pushya", "kn": "ಪುಷ್ಯ", "sa": "पुष्य"},
    9: {"en": "Ashlesha", "kn": "ಆಶ್ಲೇಷ", "sa": "आश्लेषा"},
    10: {"en": "Magha", "kn": "ಮಘ", "sa": "मघा"},
    11: {"en": "Purva Phalguni", "kn": "ಪೂರ್ವ ಫಲ್ಗುಣಿ", "sa": "पूर्वफल्गुनी"},
    12: {"en": "Uttara Phalguni", "kn": "ಉತ್ತರ ಫಲ್ಗುಣಿ", "sa": "उत्तरफल्गुनी"},
    13: {"en": "Hasta", "kn": "ಹಸ್ತ", "sa": "हस्त"},
    14: {"en": "Chitra", "kn": "ಚಿತ್ರಾ", "sa": "चित्रा"},
    15: {"en": "Swati", "kn": "ಸ್ವಾತಿ", "sa": "स्वाति"},
    16: {"en": "Vishakha", "kn": "ವಿಶಾಖ", "sa": "विशाखा"},
    17: {"en": "Anuradha", "kn": "ಅನುರಾಧ", "sa": "अनुराधा"},
    18: {"en": "Jyeshtha", "kn": "ಜ್ಯೇಷ್ಠ", "sa": "ज्येष्ठा"},
    19: {"en": "Moola", "kn": "ಮೂಲ", "sa": "मूल"},
    20: {"en": "Purva Ashadha", "kn": "ಪೂರ್ವಾಷಾಢ", "sa": "पूर्वाषाढा"},
    21: {"en": "Uttara Ashadha", "kn": "ಉತ್ತರಾಷಾಢ", "sa": "उत्तराषाढा"},
    22: {"en": "Shravana", "kn": "ಶ್ರವಣ", "sa": "श्रवण"},
    23: {"en": "Dhanishta", "kn": "ಧನಿಷ್ಠ", "sa": "धनिष्ठा"},
    24: {"en": "Shatabhisha", "kn": "ಶತಭಿಷ", "sa": "शतभिषा"},
    25: {"en": "Purva Bhadrapada", "kn": "ಪೂರ್ವಭಾದ್ರ", "sa": "पूर्वभाद्रपदा"},
    26: {"en": "Uttara Bhadrapada", "kn": "ಉತ್ತರಭಾದ್ರ", "sa": "उत्तरभाद्रपदा"},
    27: {"en": "Revati", "kn": "เรವತಿ".replace("เร", "ರೇ"), "sa": "रेवती"},
}

# 1-indexed (1..27) Nithya Yogas
YOGAS = {
    1: {"en": "Vishkambha", "kn": "ವಿಷ್ಕಂಭ", "sa": "विष्कम्भ"},
    2: {"en": "Priti", "kn": "ಪ್ರೀತಿ", "sa": "प्रीति"},
    3: {"en": "Ayushman", "kn": "ಆಯುಷ್ಮಾನ್", "sa": "आयुष्मान्"},
    4: {"en": "Saubhagya", "kn": "ಸೌಭಾಗ್ಯ", "sa": "सौभाग्य"},
    5: {"en": "Shobhana", "kn": "ಶೋಭನ", "sa": "शोभन"},
    6: {"en": "Atiganda", "kn": "ಅತಿಗಂಡ", "sa": "अतिगण्ड"},
    7: {"en": "Sukarma", "kn": "ಸುಕರ್ಮ", "sa": "सुकर्म"},
    8: {"en": "Dhriti", "kn": "ಧೃತಿ", "sa": "धृति"},
    9: {"en": "Shoola", "kn": "ಶೂಲ", "sa": "शूल"},
    10: {"en": "Ganda", "kn": "ಗಂಡ", "sa": "गण्ड"},
    11: {"en": "Vriddhi", "kn": "ವೃದ್ಧಿ", "sa": "वृद्धि"},
    12: {"en": "Dhruva", "kn": "ಧ್ರುವ", "sa": "ध्रुव"},
    13: {"en": "Vyaghata", "kn": "ವ್ಯಾಘಾತ", "sa": "व्याघात"},
    14: {"en": "Harshana", "kn": "ಹರ್ಷಣ", "sa": "हर्षण"},
    15: {"en": "Vajra", "kn": "ವಜ್ರ", "sa": "वज्र"},
    16: {"en": "Siddhi", "kn": "ಸಿದ್ಧಿ", "sa": "सिद्धि"},
    17: {"en": "Vyatipata", "kn": "ವ್ಯತೀಪಾತ", "sa": "व्यतीपात"},
    18: {"en": "Variyan", "kn": "ವರೀಯಾನ್", "sa": "वरीयान्"},
    19: {"en": "Parigha", "kn": "ಪರಿಘ", "sa": "परिघ"},
    20: {"en": "Shiva", "kn": "ಶಿವ", "sa": "शिव"},
    21: {"en": "Siddha", "kn": "ಸಿದ್ಧ", "sa": "सिद्ध"},
    22: {"en": "Sadhya", "kn": "ಸಾಧ್ಯ", "sa": "साध्य"},
    23: {"en": "Shubha", "kn": "ಶುಭ", "sa": "शुभ"},
    24: {"en": "Shukla", "kn": "ಶುಕ್ಲ", "sa": "शुक्ल"},
    25: {"en": "Brahma", "kn": "ಬ್ರಹ್ಮ", "sa": "ब्रह्म"},
    26: {"en": "Indra", "kn": "ಇಂದ್ರ", "sa": "इन्द्र"},
    27: {"en": "Vaidhriti", "kn": "ವೈಧೃತಿ", "sa": "वैधृति"},
}

# 1-indexed (1..11) Karanas (7 movable + 4 fixed)
KARANAS = {
    1: {"en": "Bava", "kn": "ಬವ", "sa": "बव"},
    2: {"en": "Balava", "kn": "ಬಾಲವ", "sa": "बालव"},
    3: {"en": "Kaulava", "kn": "ಕೌಲವ", "sa": "कौलव"},
    4: {"en": "Taitila", "kn": "ತೈತಿಲ", "sa": "तैतिल"},
    5: {"en": "Garaja", "kn": "ಗರಜ", "sa": "गरज"},
    6: {"en": "Vanija", "kn": "ವಣಿಜ", "sa": "वणिज"},
    7: {"en": "Vishti (Bhadra)", "kn": "ವಿಷ್ಟಿ (ಭದ್ರಾ)", "sa": "विष्टि (भद्रा)"},
    8: {"en": "Shakuni", "kn": "ಶಕುನಿ", "sa": "शकुनि"},
    9: {"en": "Chatushpada", "kn": "ಚತುಷ್ಪಾದ", "sa": "चतुष्पाद"},
    10: {"en": "Nagava", "kn": "ನಾಗವ", "sa": "नागव"},
    11: {"en": "Kimstughna", "kn": "ಕಿಂಸ್ತುಘ್ನ", "sa": "किंस्तुघ्न"},
}

# Python date.weekday(): 0=Monday .. 6=Sunday
WEEKDAYS = {
    0: {"en": "Monday (Somavara)", "kn": "ಸೋಮವಾರ", "sa": "सोमवार"},
    1: {"en": "Tuesday (Mangalavara)", "kn": "ಮಂಗಳವಾರ", "sa": "मङ्गलवार"},
    2: {"en": "Wednesday (Budhavara)", "kn": "ಬುಧವಾರ", "sa": "बुधवार"},
    3: {"en": "Thursday (Guruvara)", "kn": "ಗುರುವಾರ", "sa": "गुरुवार"},
    4: {"en": "Friday (Shukravara)", "kn": "ಶುಕ್ರವಾರ", "sa": "शुक्रवार"},
    5: {"en": "Saturday (Shanivara)", "kn": "ಶನಿವಾರ", "sa": "शनिवार"},
    6: {"en": "Sunday (Bhānuvara)", "kn": "ಭಾನುವಾರ", "sa": "रविवार"},
}

CALENDAR_TYPES = [
    ("gregorian_date", {
        "en": "Gregorian Date (Month + Day)",
        "kn": "ಗ್ರೆಗೋರಿಯನ್ ದಿನಾಂಕ (ತಿಂಗಳು + ದಿನ)",
        "sa": "ग्रेगोरियन तिथि (मास + दिन)",
    }),
    ("lunar_tithi", {
        "en": "Lunar Month (Amavasyanta) + Paksha + Tithi",
        "kn": "ಚಾಂದ್ರಮಾನ ಮಾಸ (ಅಮಾವಾಸ್ಯಾಂತ) + ಪಕ್ಷ + ತಿಥಿ",
        "sa": "चान्द्रमास (अमावास्यान्त) + पक्ष + तिथि",
    }),
    ("lunar_nakshatra", {
        "en": "Lunar Month (Amavasyanta) + Nakshatra",
        "kn": "ಚಾಂದ್ರಮಾನ ಮಾಸ (ಅಮಾವಾಸ್ಯಾಂತ) + ನಕ್ಷತ್ರ",
        "sa": "चान्द्रमास (अमावास्यान्त) + नक्षत्र",
    }),
    ("solar_date", {
        "en": "Solar Month + Solar Date (Tedi)",
        "kn": "ಸೌರಮಾನ ಮಾಸ + ಸೌರ ದಿನಾಂಕ (ತೇದಿ)",
        "sa": "सौरमास + सौर दिनांक (तेदि)",
    }),
    ("solar_lunar_tithi", {
        "en": "Solar Month + Paksha + Lunar Tithi",
        "kn": "ಸೌರಮಾನ ಮಾಸ + ಪಕ್ಷ + ಚಾಂದ್ರ ತಿಥಿ",
        "sa": "सौरमास + पक्ष + चान्द्र तिथि",
    }),
    ("solar_nakshatra", {
        "en": "Solar Month + Nakshatra",
        "kn": "ಸೌರಮಾನ ಮಾಸ + ನಕ್ಷತ್ರ",
        "sa": "सौरमास + नक्षत्र",
    }),
    ("gregorian_lunar_tithi", {
        "en": "Gregorian Month + Paksha + Lunar Tithi",
        "kn": "ಗ್ರೆಗೋರಿಯನ್ ತಿಂಗಳು + ಪಕ್ಷ + ಚಾಂದ್ರ ತಿಥಿ",
        "sa": "ग्रेगोरियन मास + पक्ष + चान्द्र तिथि",
    }),
    ("gregorian_nakshatra", {
        "en": "Gregorian Month + Nakshatra",
        "kn": "ಗ್ರೆಗೋರಿಯನ್ ತಿಂಗಳು + ನಕ್ಷತ್ರ",
        "sa": "ग्रेगोरियन मास + नक्षत्र",
    }),
    ("sankashta_chaturthi", {
        "en": "Sankashta Hara Chaturthi (Pre-Moonrise Krishna Chaturthi)",
        "kn": "ಸಂಕಷ್ಟಹರ ಚತುರ್ಥಿ (ಚಂದ್ರೋದಯ ಪೂರ್ವ ಕೃಷ್ಣ ಚತುರ್ಥಿ)",
        "sa": "सङ्कष्टहर चतुर्थी (चन्द्रोदय पूर्व कृष्ण चतुर्थी)",
    }),
    ("satyanarayana_purnima", {
        "en": "Satyanarayana Pooja (Monthly Lunar Purnima)",
        "kn": "ಸತ್ಯನಾರಾಯಣ ಪೂಜೆ (ಮಾಸಿಕ ಹುಣ್ಣಿಮೆ)",
        "sa": "सत्यनारायण पूजा (मासिक पूर्णिमा)",
    }),
    ("pradosha_pooja", {
        "en": "Pradosha Pooja (Shiva Panchayatana Sannidhi — Fortnightly Evening)",
        "kn": "ಪ್ರದೋಷ ಪೂಜೆ (ಶಿವ ಪಂಚಾಯತನ ಸನ್ನಿಧಿ — ಪಾಕ್ಷಿಕ ಸಂಜೆ)",
        "sa": "प्रदोष पूजा (शिव पञ्चायतन सन्निधिः — पाक्षिक सायङ्कालः)",
    }),
    ("weekly", {
        "en": "Weekday / Nth Weekday (Every Week, Nth of Month, Lunar or Solar Month)",
        "kn": "ವಾರದ ದಿನ / Nನೇ ವಾರ (ಪ್ರತಿ ವಾರ, ತಿಂಗಳು, ಚಾಂದ್ರ ಅಥವಾ ಸೌರ ಮಾಸ)",
        "sa": "वासरः / N-तम वासरः (प्रति सप्ताहः, मासः, चान्द्रः, सौरः वा)",
    }),
    ("festival", {
        "en": "Specific Festival Day (Dharma Sindhu / Ontikoppal)",
        "kn": "ನಿರ್ದಿಷ್ಟ ಹಬ್ಬದ ದಿನ (ಧರ್ಮಸಿಂಧು / ಒಂಟಿಕೊಪ್ಪಲ್)",
        "sa": "विशिष्ट उत्सव दिनम् (धर्मसिन्धु / ओण्टिकोप्पल्)",
    }),
]

UI_STRINGS = {
    "en": {
        "app_title": "Temple Varshika & Shashvata Pooja Management",
        "nav_dashboard": "Dashboard",
        "nav_register": "New Pooja Entry",
        "nav_devotees": "Devotees",
        "nav_reports": "Monthly Report",
        "nav_explorer": "Panchanga Explorer",
        "nav_settings": "Temple Settings",
        "nav_admin_manage": "Calendars, Festivals & Backup",
        "nav_account": "Security & Account",
        "nav_login": "Admin Login",
        "nav_logout": "Logout",
        "welcome_subtitle": "Sri Ganesha Prasaada Siddhirastu",
        "devotee_name": "Devotee Name",
        "gotra": "Gotra",
        "janma_nakshatra": "Janma Nakshatra",
        "rashi": "Rashi",
        "phone": "Phone / Mobile",
        "email": "Email",
        "address": "Address",
        "preferred_lang": "Preferred Language for Sankalpa / Receipt",
        "pooja_category": "Pooja Category",
        "pooja_name": "Pooja / Seva Name",
        "sankalpa_notes": "Sankalpa / Family Notes (Any Indian Language or English)",
        "frequency": "Frequency",
        "freq_yearly": "Yearly (Varshika)",
        "freq_monthly": "Monthly (Masika)",
        "freq_weekly": "Weekly (Saptahika)",
        "calendar_type": "Calendar / Panchanga Rule",
        "month_scope": "Month Filter (Optional for Monthly/Weekly)",
        "lunar_month": "Lunar Month (Amavasyanta)",
        "solar_month": "Solar Month (Sauramana)",
        "gregorian_month": "Gregorian Month",
        "gregorian_day": "Gregorian Day (1-31)",
        "solar_tedi": "Solar Date / Tedi (1-32)",
        "paksha": "Paksha",
        "tithi": "Tithi",
        "nakshatra": "Nakshatra",
        "weekday": "Weekday",
        "weekday_occurrence": "Weekday Occurrence (Every Week or 1st–5th / Last)",
        "festival_day": "Festival / Observance Day",
        "adhika_preference": "If Adhika Maasa occurs",
        "save_entry": "Save Pooja Registration",
        "update_entry": "Update Registration",
        "generate_report": "Generate Monthly Report",
        "report_year": "Gregorian Year",
        "report_month": "Gregorian Month",
        "pooja_date_col": "Pooja Date (yyyy-MM-dd)",
        "doubt_badge": "Needs Admin Decision",
        "resolved_badge": "Admin Confirmed",
        "choose_date": "Select Date Option",
        "confirm_date": "Confirm Date",
        "clear_override": "Reset",
        "export_csv": "Export CSV",
        "print_report": "Print Report",
        "admin_required": "Administrator login is required for creating/editing entries and resolving doubted dates.",
        "db_mode": "Database",
        "temple_location": "Temple Location",
        "report_word": "Report",
        "pooja_report_default": "Pooja Report",
        "all_pooja_categories": "All Pooja Categories",
        "col_name": "Name",
        "col_krama_sankhye": "Krama Sankhye",
        "col_date": "Date",
        "col_receipt_number": "Receipt Number",
        "col_seva_end": "Seva End",
        "col_sankalpa_notes": "Sankalpa / Family Notes",
        "ongoing_label": "Ongoing",
        "scheduled_dates_label": "Scheduled Date(s)",
        "total_scheduled_label": "Total Scheduled",
        "samvatsara_label": "Samvatsara",
        "chandramaana_month_amavasya_label": "Chandramaana Month (Amavasya Anta)",
        "moonrise_label": "Moonrise",
        "weekday_label": "Weekday",
        "next_sankashta_label": "Next Chandramaana Month's Sankashta Hara Chaturthi",
        "no_moonrise_label": "No Moonrise",
        "adhika_prefix": "Adhika",
        "include_expired_sevas": "Include seva devotees Pending Renewal",
        "expired_sevas_heading": "Seva Devotees Pending Renewal/ Extension",
        "expired_sevas_label": "Completed Sevas or Pending Renewal",
        "extend_seva_btn": "Extend Seva",
        "no_expired_devotees_msg": "No seva devotees with pending renewal found for this month.",
    },
    "kn": {
        "app_title": "ದೇವಸ್ಥಾನ ವಾರ್ಷಿಕ ಮತ್ತು ಶಾಶ್ವತ ಪೂಜಾ ನಿರ್ವಹಣೆ",
        "nav_dashboard": "ಮುಖಪುಟ",
        "nav_register": "ಹೊಸ ಪೂಜಾ ನೋಂದಣಿ",
        "nav_devotees": "ಭಕ್ತರ ಪಟ್ಟಿ",
        "nav_reports": "ಮಾಸಿಕ ವರದಿ",
        "nav_explorer": "ಪಂಚಾಂಗ ವೀಕ್ಷಕ",
        "nav_settings": "ದೇವಸ್ಥಾನದ ಸೆಟ್ಟಿಂಗ್ಸ್",
        "nav_admin_manage": "ಕ್ಯಾಲೆಂಡರ್, ಹಬ್ಬಗಳು & ಬ್ಯಾಕಪ್",
        "nav_account": "ಭದ್ರತೆ ಮತ್ತು ಖಾತೆ",
        "nav_login": "ನಿರ್ವಾಹಕ ಲಾಗಿನ್",
        "nav_logout": "ಲಾಗ್ ಔಟ್",
        "welcome_subtitle": "ಒಂಟಿಕೊಪ್ಪಲ್ ಅಮಾವಾಸ್ಯಾಂತ ಪಂಚಾಂಗ, ಸೌರಮಾನ ಮತ್ತು ಗ್ರೆಗೋರಿಯನ್ ಪೂಜಾ ವೇಳಾಪಟ್ಟಿ",
        "devotee_name": "ಭಕ್ತರ ಹೆಸರು",
        "gotra": "ಗೋತ್ರ",
        "janma_nakshatra": "ಜನ್ಮ ನಕ್ಷತ್ರ",
        "rashi": "ರಾಶಿ",
        "phone": "ದೂರವಾಣಿ / ಮೊಬೈಲ್",
        "email": "ಇಮೇಲ್",
        "address": "ವಿಳಾಸ",
        "preferred_lang": "ಸಂಕಲ್ಪ / ರಸೀದಿ ಭಾಷೆ",
        "pooja_category": "ಪೂಜಾ ವಿಧ",
        "pooja_name": "ಪೂಜೆ / ಸೇವೆಯ ಹೆಸರು",
        "sankalpa_notes": "ಸಂಕಲ್ಪ / ಕುಟುಂಬದ ವಿವರ (ಯಾವುದೇ ಭಾರತೀಯ ಭಾಷೆ ಅಥವಾ ಇಂಗ್ಲಿಷ್)",
        "frequency": "ಪುನರಾವರ್ತನೆ",
        "freq_yearly": "ವಾರ್ಷಿಕ",
        "freq_monthly": "ಮಾಸಿಕ",
        "freq_weekly": "ವಾರದ",
        "calendar_type": "ಪಂಚಾಂಗ / ಕ್ಯಾಲೆಂಡರ್ ನಿಯಮ",
        "month_scope": "ತಿಂಗಳ ಆಯ್ಕೆ",
        "lunar_month": "ಚಾಂದ್ರಮಾನ ಮಾಸ (ಅಮಾವಾಸ್ಯಾಂತ)",
        "solar_month": "ಸೌರಮಾನ ಮಾಸ",
        "gregorian_month": "ಗ್ರೆಗೋರಿಯನ್ ತಿಂಗಳು",
        "gregorian_day": "ಗ್ರೆಗೋರಿಯನ್ ದಿನಾಂಕ (1-31)",
        "solar_tedi": "ಸೌರ ತೇದಿ (1-32)",
        "paksha": "ಪಕ್ಷ",
        "tithi": "ತಿಥಿ",
        "nakshatra": "ನಕ್ಷತ್ರ",
        "weekday": "ವಾರ",
        "weekday_occurrence": "ವಾರದ ಪುನರಾವರ್ತನೆ (ಪ್ರತಿ ವಾರ ಅಥವಾ 1–5ನೇ / ಕೊನೆಯ)",
        "festival_day": "ಹಬ್ಬದ ದಿನ / ವಿಶೇಷ ಆಚರಣೆ",
        "adhika_preference": "ಅಧಿಕ ಮಾಸ ಬಂದಾಗ",
        "save_entry": "ನೋಂದಣಿ ಉಳಿಸಿ",
        "update_entry": "ನೋಂದಣಿ ನವೀಕರಿಸಿ",
        "generate_report": "ಮಾಸಿಕ ವರದಿ ಪಡೆಯಿರಿ",
        "report_year": "ವರ್ಷ",
        "report_month": "ತಿಂಗಳು",
        "pooja_date_col": "ಪೂಜಾ ದಿನಾಂಕ (yyyy-MM-dd)",
        "doubt_badge": "ನಿರ್ವಾಹಕರ ನಿರ್ಧಾರ ಅಗತ್ಯ",
        "resolved_badge": "ನಿರ್ವಾಹಕರಿಂದ ದೃಢೀಕೃತ",
        "choose_date": "ದಿನಾಂಕ ಆಯ್ಕೆಮಾಡಿ",
        "confirm_date": "ದೃಢೀಕರಿಸಿ",
        "clear_override": "ಮರುಹೊಂದಿಸಿ",
        "export_csv": "CSV ಡೌನ್‌ಲೋಡ್",
        "print_report": "ಮುದ್ರಿಸಿ",
        "admin_required": "ಹೊಸ ನೋಂದಣಿ ಮತ್ತು ಸಂದಿಗ್ಧ ದಿನಾಂಕಗಳನ್ನು ದೃಢೀಕರಿಸಲು ನಿರ್ವಾಹಕರ ಲಾಗಿನ್ ಅಗತ್ಯವಿದೆ.",
        "db_mode": "ಡೇಟಾಬೇಸ್",
        "temple_location": "ದೇವಸ್ಥಾನದ ಸ್ಥಳ",
        "report_word": "ವರದಿ",
        "pooja_report_default": "ಪೂಜಾ ವರದಿ",
        "all_pooja_categories": "ಎಲ್ಲಾ ಪೂಜಾ ವಿಧಗಳು",
        "col_name": "ಹೆಸರು",
        "col_krama_sankhye": "ಕ್ರಮ ಸಂಖ್ಯೆ",
        "col_date": "ದಿನಾಂಕ",
        "col_receipt_number": "ರಸೀದಿ ಸಂಖ್ಯೆ",
        "col_seva_end": "ಸೇವಾ ಅಂತ್ಯ",
        "col_sankalpa_notes": "ಸಂಕಲ್ಪ / ಕುಟುಂಬದ ವಿವರ",
        "ongoing_label": "ನಿರಂತರ",
        "scheduled_dates_label": "ನಿಗದಿತ ದಿನಾಂಕ(ಗಳು)",
        "total_scheduled_label": "ಒಟ್ಟು ಪೂಜೆಗಳು",
        "samvatsara_label": "ಸಂವತ್ಸರ",
        "chandramaana_month_amavasya_label": "ಚಾಂದ್ರಮಾನ ಮಾಸ (ಅಮಾವಾಸ್ಯಾಂತ)",
        "moonrise_label": "ಚಂದ್ರೋದಯ",
        "weekday_label": "ವಾರ",
        "next_sankashta_label": "ಮುಂದಿನ ಚಾಂದ್ರಮಾನ ಮಾಸದ ಸಂಕಷ್ಟಹರ ಚತುರ್ಥಿ",
        "no_moonrise_label": "ಚಂದ್ರೋದಯವಿಲ್ಲ",
        "adhika_prefix": "ಅಧಿಕ",
        "include_expired_sevas": "ಅವಧಿ ಮುಗಿದ ಸೇವಾ ಭಕ್ತರನ್ನು ಸೇರಿಸಿ",
        "expired_sevas_heading": "ಅವಧಿ ಮುಗಿದ ಸೇವಾ ಭಕ್ತರು (ನವೀಕರಣ / ವಿಸ್ತರಣೆಗೆ)",
        "expired_sevas_label": "ಅವಧಿ ಮುಗಿದ ಸೇವೆಗಳು",
        "extend_seva_btn": "ಸೇವೆ ವಿಸ್ತರಿಸಿ",
        "no_expired_devotees_msg": "ಈ ತಿಂಗಳಿಗೆ ಅವಧಿ ಮುಗಿದ ಸೇವಾ ಭಕ್ತರು ಕಂಡುಬಂದಿಲ್ಲ.",
    },
    "sa": {
        "app_title": "मन्दिर वार्षिक एवं शाश्वत पूजा प्रबन्धनम्",
        "nav_dashboard": "मुख्यपृष्ठम्",
        "nav_register": "नूतन पूजा पञ्जीकरणम्",
        "nav_devotees": "भक्तसूची",
        "nav_reports": "मासिक प्रतिवेदनम्",
        "nav_explorer": "पञ्चाङ्ग दर्शकः",
        "nav_settings": "मन्दिर विन्यासः",
        "nav_admin_manage": "पञ्चाङ्ग-उत्सव-रक्षणम्",
        "nav_account": "सुरक्षा एवं खाता",
        "nav_login": "प्रबन्धक प्रवेशः",
        "nav_logout": "निर्गमः",
        "welcome_subtitle": "ओण्टिकोप्पल् अमावास्यान्त पञ्चाङ्ग, सौर एवं ग्रेगोरियन पूजा गणना",
        "devotee_name": "भक्त नाम",
        "gotra": "गोत्रम्",
        "janma_nakshatra": "जन्म नक्षत्रम्",
        "rashi": "राशिः",
        "phone": "दूरभाषः",
        "email": "ईमेल",
        "address": "सङ्केतः / पता",
        "preferred_lang": "सङ्कल्प भाषा",
        "pooja_category": "पूजा वर्गः",
        "pooja_name": "पूजा / सेवा नाम",
        "sankalpa_notes": "सङ्कल्प विवरणम् (भारतीय भाषा वा आङ्ग्लभाषा)",
        "frequency": "आवृत्तिः",
        "freq_yearly": "वार्षिकम्",
        "freq_monthly": "मासिकम्",
        "freq_weekly": "साप्ताहिकम्",
        "calendar_type": "पञ्चाङ्ग नियमः",
        "month_scope": "मास चयनम्",
        "lunar_month": "चान्द्रमासः (अमावास्यान्त)",
        "solar_month": "सौरमासः",
        "gregorian_month": "ग्रेगोरियन मासः",
        "gregorian_day": "ग्रेगोरियन दिनाङ्कः (1-31)",
        "solar_tedi": "सौर तेदि (1-32)",
        "paksha": "पक्षः",
        "tithi": "तिथिः",
        "nakshatra": "नक्षत्रम्",
        "weekday": "वासरः",
        "weekday_occurrence": "वासर क्रमः (प्रति सप्ताहः वा 1–5 / अन्तिमः)",
        "festival_day": "उत्सव दिनम्",
        "adhika_preference": "अधिकमास नियमः",
        "save_entry": "पञ्जीकरणं रक्षतु",
        "update_entry": "अद्यतनं करोतु",
        "generate_report": "मासिक प्रतिवेदनं रचयतु",
        "report_year": "वर्षम्",
        "report_month": "मासः",
        "pooja_date_col": "पूजा दिनाङ्कः (yyyy-MM-dd)",
        "doubt_badge": "प्रबन्धक निर्णयः आवश्यकः",
        "resolved_badge": "प्रबन्धकेन निश्चितम्",
        "choose_date": "दिनाङ्कं चिनोतु",
        "confirm_date": "निश्चिनोतु",
        "clear_override": "पुनः स्थापयतु",
        "export_csv": "CSV निर्यातः",
        "print_report": "मुद्रणम्",
        "admin_required": "नूतन प्रवेशाय तथा सन्दिग्ध दिनाङ्क निर्णयाय प्रबन्धक प्रवेशः आवश्यकः।",
        "db_mode": "दत्तांशकोशः",
        "temple_location": "मन्दिर स्थानम्",
        "report_word": "प्रतिवेदनम्",
        "pooja_report_default": "पूजा प्रतिवेदनम्",
        "all_pooja_categories": "सर्वे पूजा वर्गाः",
        "col_name": "नाम",
        "col_krama_sankhye": "क्रम सङ्ख्या",
        "col_date": "दिनाङ्कः",
        "col_receipt_number": "रसीद सङ्ख्या",
        "col_seva_end": "सेवा समाप्तिः",
        "col_sankalpa_notes": "सङ्कल्प / कुटुम्ब विवरणम्",
        "ongoing_label": "निरन्तरम्",
        "scheduled_dates_label": "निश्चित दिनाङ्कः",
        "total_scheduled_label": "कुल सङ्ख्या",
        "samvatsara_label": "संवत्सरः",
        "chandramaana_month_amavasya_label": "चान्द्रमासः (अमावास्यान्तः)",
        "moonrise_label": "चन्द्रोदयः",
        "weekday_label": "वासरः",
        "next_sankashta_label": "आगामि चान्द्रमास सङ्कष्टहर चतुर्थी",
        "no_moonrise_label": "चन्द्रोदयाभावः",
        "adhika_prefix": "अधिक",
        "include_expired_sevas": "अवधि समाप्त सेवा भक्तान् योजयतु",
        "expired_sevas_heading": "अवधि समाप्त सेवा भक्ताः (नवीकरणाय)",
        "expired_sevas_label": "समाप्त सेवाः",
        "extend_seva_btn": "सेवां विस्तारयतु",
        "no_expired_devotees_msg": "अस्मिन् मासे अवधि समाप्त सेवा भक्ताः न लब्धाः।",
    },
}


def t(key: str, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return UI_STRINGS.get(lang, UI_STRINGS["en"]).get(key, UI_STRINGS["en"].get(key, key))


def label_lunar_month(month_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return LUNAR_MONTHS.get(month_num, {}).get(lang, str(month_num))


def label_solar_month(month_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return SOLAR_MONTHS.get(month_num, {}).get(lang, str(month_num))


def label_gregorian_month(month_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return GREGORIAN_MONTHS.get(month_num, {}).get(lang, str(month_num))


def label_tithi(paksha: str, tithi_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    if tithi_num == 15 and paksha in TITHI_15_NAMES:
        return TITHI_15_NAMES[paksha].get(lang, "Purnima/Amavasya")
    return TITHIS.get(tithi_num, {}).get(lang, str(tithi_num))


def label_nakshatra(nak_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return NAKSHATRAS.get(nak_num, {}).get(lang, str(nak_num))


def label_yoga(yoga_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return YOGAS.get(yoga_num, {}).get(lang, str(yoga_num))


def label_karana(karana_num: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return KARANAS.get(karana_num, {}).get(lang, str(karana_num))


def label_paksha(paksha: str, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return PAKSHAS.get(paksha, {}).get(lang, paksha)


def label_weekday(wd: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return WEEKDAYS.get(wd, {}).get(lang, str(wd))


ORGANIZATION_TYPES = [
    ("trust", {"en": "Trust", "kn": "ಟ್ರಸ್ಟ್", "sa": "न्यासः (Trust)"}),
    ("society", {"en": "Society", "kn": "ಸೊಸೈಟಿ (ಸಂಘ)", "sa": "समितिः (Society)"}),
    ("govt_undertaking", {"en": "Govt Undertaking", "kn": "ಸರ್ಕಾರಿ ಸ್ವಾಮ್ಯದ ಸಂಸ್ಥೆ", "sa": "सर्वकार अधीनम् (Govt Undertaking)"}),
    ("other", {"en": "Other", "kn": "ಇತರ", "sa": "अन्यत्"}),
]

POOJA_CATEGORIES: list[tuple[str, dict[str, str]]] = [
    ("shashvata", {"en": "Shashvata Pooja", "kn": "ಶಾಶ್ವತ ಪೂಜೆ", "sa": "शाश्वत पूजा"}),
    ("varshika", {"en": "Varshika Pooja", "kn": "ವಾರ್ಷಿಕ ಪೂಜೆ", "sa": "वार्षिक पूजा"}),
    ("masika", {"en": "Masika Pooja", "kn": "ಮಾಸಿಕ ಪೂಜೆ", "sa": "मासिक पूजा"}),
    ("pradosha", {"en": "Pradosha Pooja", "kn": "ಪ್ರದೋಷ ಪೂಜೆ", "sa": "प्रदोष पूजा"}),
    ("saptahika", {"en": "Saptahika Pooja", "kn": "ಸಾಪ್ತಾಹಿಕ ಪೂಜೆ", "sa": "साप्ताहिक पूजा"}),
    ("sankashta_chaturthi", {"en": "Sankashta Hara Chaturthi Pooja", "kn": "ಸಂಕಷ್ಟಹರ ಚತುರ್ಥಿ ಪೂಜೆ", "sa": "सङ्कष्टहर चतुर्थी पूजा"}),
    ("satyanarayana_purnima", {"en": "Satyanarayana Pooja (Pournami)", "kn": "ಸತ್ಯನಾರಾಯಣ ಪೂಜೆ (ಹುಣ್ಣಿಮೆ)", "sa": "सत्यनारायण पूजा (पूर्णिमा)"}),
]


def label_organization_type(org_type: str, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    for key, labels in ORGANIZATION_TYPES:
        if key == org_type:
            return labels.get(lang, labels["en"])
    return org_type


def label_calendar_type(cal_type: str, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    for key, labels in CALENDAR_TYPES:
        if key == cal_type:
            return labels.get(lang, labels["en"])
    return cal_type


def label_pooja_category(category: str, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    for key, labels in POOJA_CATEGORIES:
        if key == category:
            return labels.get(lang, labels["en"])
    return category


# 0-indexed (0=Prabhava .. 59=Akshaya) 60 Samvatsaras (Ontikoppal / Karnataka Chandramaana cycle)
SAMVATSARAS: dict[int, dict[str, str]] = {
    0: {"en": "Prabhava", "kn": "ಪ್ರಭವ", "sa": "प्रभव"},
    1: {"en": "Vibhava", "kn": "ವಿಭವ", "sa": "विभव"},
    2: {"en": "Shukla", "kn": "ಶುಕ್ಲ", "sa": "शुक्ल"},
    3: {"en": "Pramoda", "kn": "ಪ್ರಮೋದೂತ", "sa": "प्रमोदूत"},
    4: {"en": "Prajapati", "kn": "ಪ್ರಜೋತ್ಪತ್ತಿ", "sa": "प्रजापति"},
    5: {"en": "Angirasa", "kn": "ಆಂಗೀರಸ", "sa": "अङ्गिरस"},
    6: {"en": "Shrimukha", "kn": "ಶ್ರೀಮುಖ", "sa": "श्रीमुख"},
    7: {"en": "Bhava", "kn": "ಭಾವ", "sa": "भाव"},
    8: {"en": "Yuva", "kn": "ಯುವ", "sa": "युव"},
    9: {"en": "Dhatu", "kn": "ಧಾತು", "sa": "धातु"},
    10: {"en": "Ishvara", "kn": "ಈಶ್ವರ", "sa": "ईश्वर"},
    11: {"en": "Bahudhanya", "kn": "ಬಹುಧಾನ್ಯ", "sa": "बहुधान्य"},
    12: {"en": "Pramathi", "kn": "ಪ್ರಮಾಥಿ", "sa": "प्रमाथी"},
    13: {"en": "Vikrama", "kn": "ವಿಕ್ರಮ", "sa": "विक्रम"},
    14: {"en": "Vrisha", "kn": "ವೃಷ", "sa": "वृष"},
    15: {"en": "Chitrabhanu", "kn": "ಚಿತ್ರಭಾನು", "sa": "चित्रभानु"},
    16: {"en": "Svabhanu", "kn": "ಸ್ವಭಾನು", "sa": "स्वभानु"},
    17: {"en": "Tarana", "kn": "ತಾರಣ", "sa": "तारण"},
    18: {"en": "Parthiva", "kn": "ಪಾರ್ಥಿವ", "sa": "पार्थिव"},
    19: {"en": "Vyaya", "kn": "ವ್ಯಯ", "sa": "व्यय"},
    20: {"en": "Sarvajit", "kn": "ಸರ್ವಜಿತ್", "sa": "सर्वजित्"},
    21: {"en": "Sarvadhari", "kn": "ಸರ್ವಧಾರಿ", "sa": "सर्वधारी"},
    22: {"en": "Virodhi", "kn": "ವಿರೋಧಿ", "sa": "विरोधी"},
    23: {"en": "Vikriti", "kn": "ವಿಕೃತಿ", "sa": "विकृति"},
    24: {"en": "Khara", "kn": "ಖರ", "sa": "खर"},
    25: {"en": "Nandana", "kn": "ನಂದನ", "sa": "नन्दन"},
    26: {"en": "Vijaya", "kn": "ವಿಜಯ", "sa": "विजय"},
    27: {"en": "Jaya", "kn": "ಜಯ", "sa": "जय"},
    28: {"en": "Manmatha", "kn": "ಮನ್ಮಥ", "sa": "मन्मथ"},
    29: {"en": "Durmukhi", "kn": "ದುರ್ಮುಖಿ", "sa": "दुर्मुखि"},
    30: {"en": "Hevilambi", "kn": "ಹೇವಿಳಂಬಿ", "sa": "हेविलम्बि"},
    31: {"en": "Vilambi", "kn": "ವಿಳಂಬಿ", "sa": "विलम्बि"},
    32: {"en": "Vikari", "kn": "ವಿಕಾರಿ", "sa": "विकारि"},
    33: {"en": "Sharvari", "kn": "ಶಾರ್ವರಿ", "sa": "शार्वरी"},
    34: {"en": "Plava", "kn": "ಪ್ಲವ", "sa": "प्लव"},
    35: {"en": "Shubhakrit", "kn": "ಶುಭಕೃತ್", "sa": "शुभकृत्"},
    36: {"en": "Shobhakrit", "kn": "ಶೋಭಕೃತ್", "sa": "शोभकृत्"},
    37: {"en": "Krodhi", "kn": "ಕ್ರೋಧಿ", "sa": "क्रोधी"},
    38: {"en": "Vishvavasu", "kn": "ವಿಶ್ವಾವಸು", "sa": "विश्वावसु"},
    39: {"en": "Parabhava", "kn": "ಪರಾಭವ", "sa": "पराभव"},
    40: {"en": "Plavanga", "kn": "ಪ್ಲವಂಗ", "sa": "प्लवङ्ग"},
    41: {"en": "Kilaka", "kn": "ಕೀಲಕ", "sa": "कीलक"},
    42: {"en": "Saumya", "kn": "ಸೌಮ್ಯ", "sa": "सौम्य"},
    43: {"en": "Sadharana", "kn": "ಸಾಧಾರಣ", "sa": "साधारण"},
    44: {"en": "Virodhikrit", "kn": "ವಿರೋಧಿಕೃತ್", "sa": "विरोधिकृत्"},
    45: {"en": "Paridhavi", "kn": "ಪರಿಧಾವಿ", "sa": "परिधावि"},
    46: {"en": "Pramadicha", "kn": "ಪ್ರಮಾದೀಚ", "sa": "प्रमादीच"},
    47: {"en": "Ananda", "kn": "ಆನಂದ", "sa": "आनन्द"},
    48: {"en": "Rakshasa", "kn": "ರಾಕ್ಷಸ", "sa": "राक्षस"},
    49: {"en": "Nala", "kn": "ನಳ", "sa": "नल"},
    50: {"en": "Pingala", "kn": "ಪಿಂಗಳ", "sa": "पिङ्गल"},
    51: {"en": "Kalayukti", "kn": "ಕಾಳಯುಕ್ತಿ", "sa": "कालयुक्ति"},
    52: {"en": "Siddharthi", "kn": "ಸಿದ್ಧಾರ್ಥಿ", "sa": "सिद्धार्थि"},
    53: {"en": "Raudri", "kn": "ರೌದ್ರಿ", "sa": "रौद्री"},
    54: {"en": "Durmati", "kn": "ದುರ್ಮತಿ", "sa": "दुर्मति"},
    55: {"en": "Dundubhi", "kn": "ದುಂದುಭಿ", "sa": "दुन्दुभि"},
    56: {"en": "Rudhirodgari", "kn": "ರುಧಿರೋದ್ಗಾರಿ", "sa": "रुधिरोद्गारी"},
    57: {"en": "Raktakshi", "kn": "ರಕ್ತಾಕ್ಷಿ", "sa": "रक्ताक्षि"},
    58: {"en": "Krodhana", "kn": "ಕ್ರೋಧನ", "sa": "क्रोधन"},
    59: {"en": "Akshaya", "kn": "ಅಕ್ಷಯ", "sa": "अक्षय"},
}


def label_samvatsara(sam_idx: int, lang: str = "en") -> str:
    lang = lang if lang in SUPPORTED_LANGUAGES else "en"
    return SAMVATSARAS.get(sam_idx % 60, {}).get(lang, str(sam_idx))
