# Temple Varshika & Shashvata Pooja Management

A Python (FastAPI + Jinja2 + Swiss Ephemeris + MongoDB) web application for managing **Shashvata**, **Varshika**, **Masika**, **Saptahika**, and **Pradosha** temple pooja registrations using **Ontikoppal (Amavasyanta) Panchanga** (**Dharma Sindhu** & **Nirnaya Sindhu** traditions), **Sauramana (Solar)**, and **Gregorian** calendar rules.

## Features

- **Comprehensive Calendar & Panchanga Rules**:
  - **Gregorian Date**: Yearly (e.g., Jan 1, Jul 15, Oct 30) or Monthly (e.g., 30th of every month, with Feb overflow doubt handling).
  - **Amavasyanta Lunar Month + Paksha + Tithi**: Ontikoppal Panchanga standard (`Chaitra` to `Phalguna`, `Shukla`/`Krishna`, `Prathama` to `Purnima`/`Amavasya`), Sunrise-based (`Udaya Tithi`), with Adhika Maasa preference (`Nija` / `Adhika` / `Both` / `Ask`).
  - **Amavasyanta Lunar Month + Nakshatra**: e.g., `Chaitra` + `Punarvasu`.
  - **Solar Month (Sauramana) Combinations**:
    - Solar Month + Solar Date (`Tedi` 1–32)
    - Solar Month + Paksha + Lunar Tithi (e.g., `Simha Maasa Krishna Chaturthi`, `Dhanurmaasa Shukla Ekadashi`)
    - Solar Month + Nakshatra (e.g., `Simha Maasa Shravana`)
  - **Gregorian Month + Lunar Tithi / Nakshatra**: e.g., `June Krishna Paksha Chaturthi` (selects the **first** occurrence when it occurs twice in the month and surfaces both options as a doubt for admin review).
  - **Satyanarayana Pooja (Purnima)** & **Sankashta Hara Chaturthi**: Purnima evening sunset rule and Chaturthi **before Moonrise** (`Chandrodaya`) across Every Month or a specific Lunar/Solar/Gregorian month.
  - **Pradosha Pooja**: Computed for Shiva Panchayatana Sannidhi on Shukla/Krishna/Both Trayodashi evenings (`Pradosha`, `Soma Pradosha`, `Bhauma Pradosha`, `Shani Pradosha`), with support for selecting multiple upcoming Pradosha dates per devotee.
  - **Specific Festival Day (`festival`)**: Register annual or monthly poojas tied directly to computed festivals and vratas (e.g., *Sri Varasiddhi Vinaayaka Vrata*, *Mahaganapati Sahasra Modaka Homa*, *Chandramana Sri Rama Navami*, *Vijaya Dashami*, *Maasa Shivaraatri*, *Mahaa Shivaraatri*, *Kone Kaartika Somavaara*), evaluated using the Dharma Sindhu / Nirnaya Sindhu festival engine.
  - **Weekly & Nth-Weekday Rules**: Every weekday or **Nth weekday** (`1st`–`5th` or `Last`) across **Every Month**, **Every Lunar Month**, **Every Solar Month**, or a multi-select list of **Gregorian**, **Lunar**, or **Solar** months (including one-click **Odd Months** / **Even Months** alternate-month presets, such as *Last Sunday of every alternate month*, or single/multiple months like 1st/2nd Saturday of `Shraavana Maasa`).
- **Dashboard Today's Ontikoppal Panchanga (`/`)**:
  - Displays today's Sunrise, Sunset, Moonrise, Amavasyanta Lunar Month, Paksha & Tithi, Nakshatra, Solar Tedi, **Yoga** (1–27), **Karana**, **Rahu Kaala**, **Yamaganda**, **Gulika Kaala**, **Brahmi Muhurta**, **Sumuhurtha** (*Abhijit Muhurta* or *Godhuli Muhurta* on Wednesdays), and **Durmuhurtha** with start and end times.
- **Advance Seva Tracking (3–24 Months)**:
  - Records `receipt_number`, `seva_start_date`, `seva_duration_months` (3–24 months), and auto-calculates `seva_end_date` for recurring monthly sevas such as Satyanarayana Pooja and Sankashta Hara Chaturthi.
- **Panchanga Explorer (`/panchanga`) — Dharma Sindhu & Nirnaya Sindhu Traditions**:
  - Monthly Panchanga grid displaying Sunrise/Sunset/Moonrise, Amavasyanta Lunar Month, Paksha, Tithi, Nakshatra, and Sauramana Solar Date (`Tedi`).
  - Computes Karnataka / Ontikoppal festivals, vratas, 12 Sankramanas (`Soura Yugadi`, `Dakshinaayana Punyakaala`, `Dhanurmaasa Praarambha`, `Makara Sankramana` / `Uttaraayana Punyakaala`, etc.), multi-day Utsavam spans (`Sri Ganeshotsavam`, `Sharannavaraatri Utsavam`, `Dhanurmaasa`), **Mahaganapati Sahasra Modaka Homa** (Sunday during *Sri Ganeshotsavam* strictly before *Ananta Chaturdashi*), and weekly `Shraavana` / `Kaartika` / `Kone Kaartika Somavaara` observances.
  - Evaluates each festival under its classical *Kala-Vyapti* window (*Arunodaya*, *Udaya*, *Purvahna*, *Madhyahna*, *Aparahna*, *Pradosha*, and *Nishitha*), such as *Madhyahna Vyapti* for **Sri Varasiddhi Vinaayaka Vrata**, **Chandramana Sri Rama Navami**, and **Rishi Panchami**, *Pradosha* for **Narasimha Jayanti** and **Deepaavali**, *Arunodaya* for **Naraka Chaturdashi** and **Ratha Saptami**, and *Nishitha* for **Mahaa Shivaraatri**, **Maasa Shivaraatri**, and **Sri Krishna Janmashtami**.
- **Devotee Management, Edit & Bulk Import**:
  - Create, search, edit (`/devotees/{devotee_id}/edit`), deactivate, and delete devotee registrations with live rule preview (`/api/preview-rule` and `/api/upcoming-pradoshas`).
  - Download pre-configured **Excel (`.xlsx`)** templates (`/devotees/import/template.xlsx`) with **Data Validation dropdowns** (including `preferred_language`, `pooja_category`, `active`, `calendar_type`, `frequency`, `month_scope`, `lunar_month`, `solar_month`, `gregorian_month`, `gregorian_day`, `paksha`, `tithi`, `nakshatra`, `weekday`, `adhika_preference`, `festival_key`, etc.) or CSV templates (`/devotees/import/template.csv`), supporting comma-separated month lists in weekly schedules and dry-run validation.
  - On duplicate detection (`skip_duplicates`), lists **Skipped Duplicate Rows** with row number, devotee details, computed rule, and skip reason (*existing DB record* vs *duplicate earlier row in file*), with options to **Force Import Selected Skipped Rows** (`/devotees/import/force`) or force-import all rows directly during upload (`force_import`).
- **Admin Calendar, Festival Management & Encrypted Backups (`/admin/manage`)**:
  - **Enable / Disable Calendars (`/admin/calendars`)**: Choose which calendar rules are selectable on the New Devotee Registration form (`/devotees/new`, keeping at least one enabled), while preserving `(Disabled)` labels when editing existing registrations and keeping full filtering in the Devotee Directory and Monthly Reports.
  - **Custom Festivals & Disabled-State Preservation (`/admin/festivals/add`, `/admin/festivals/toggle`)**: Add custom festivals (`lunar_tithi`, `lunar_nakshatra`, `solar_date`, or `gregorian_date`) with Dharma/Nirnaya Sindhu *Kala-Vyapti* window selection (`udaya`, `purvahna`, `madhyahna`, `aparahna`, `pradosha`, `nishitha`, `arunodaya`); removing any built-in or custom festival keeps it in **Disabled Festivals** so it is hidden from Panchanga Explorer, new registrations, and rule previews until restored.
  - **Encrypted DB & Settings Backup / Restore (`/admin/backup/export`, `/admin/backup/import`)**: Export all collections (`devotees`, `date_overrides`, `settings`, `admins`) into an encrypted, HMAC-authenticated `.tvpbak` file (using an optional PBKDF2-HMAC-SHA256 passphrase or the app `SECRET_KEY`), and decrypt/verify before restoring from a backup archive.
- **Doubt Detection, Month-wise Reports, CSV Export & Email Delivery**:
  - Flags Vriddhi, Kshaya, near-sunrise/moonrise transitions, multiple monthly occurrences, Adhika Maasa, and Gregorian day overflow; admins can pick a candidate date, custom `yyyy-MM-dd` date, or Skip (`/reports/resolve`).
  - Generates printable monthly reports (`/reports`), UTF-8 CSV exports (`/reports/export.csv`), and **SMTP email reports** (`/reports/email`) configured in **Temple Settings** (`/settings`, `/settings/email`, `/settings/email/test`).
- **Admin Security & SSO Authentication**:
  - Password updates via `/account/password` with salted **scrypt** password hashing, password strength enforcement, and automatic invalidation of prior sessions on password change.
  - Authenticated session cookies (HMAC-signed), login rate-limiting, HTTP security headers, and encrypted at-rest storage (authenticated encryption derived from `SECRET_KEY`) for OAuth client secrets and SMTP passwords.
  - Optional **Google** and **Zoho** OAuth2 Single Sign-On (`/auth/google/login`, `/auth/zoho/login`) with email allowlist support (`OAUTH_ALLOWED_EMAILS`), configurable in `.env` or `/account`.
- **Multilingual Support**:
  - Full UTF-8 storage for names, gotra, nakshatra, address, and sankalpa notes across Indian languages and English, plus switchable UI labels in **English**, **Kannada (ಕನ್ನಡ)**, and **Sanskrit/Devanagari (संस्कृतम्)**.
- **Configurable Port, Temple Coordinates & Database**:
  - Configure `APP_HOST` and `APP_PORT` (defaults to `8080`) in `.env`.
  - Customize city, latitude, longitude, elevation, timezone, ayanamsa (`lahiri`, `raman`, `krishnamurti`), and Solar Sankranti rule (`sunset`, `sunrise`, `midnight`) in `/settings`.
  - Connects to MongoDB via `MONGODB_URI`, with an automatic local JSON-backed `mongomock` fallback (`data/local_db.json`) when `USE_MOCK_FALLBACK=true` and no MongoDB server is reachable.

## Prerequisites & Dependencies

- **Python**: **3.11 or 3.12** (64-bit) is recommended on Windows.
- **Database**: MongoDB (optional for local dev/testing — falls back automatically to JSON-persisted `mongomock` when `USE_MOCK_FALLBACK=true`).
- **Python Packages** (`requirements.txt`): `fastapi`, `uvicorn[standard]`, `jinja2`, `python-multipart`, `pymongo`, `mongomock`, `pyswisseph`, `python-dotenv`, `tzdata`, `openpyxl`, `pytest`, and `httpx`. No `.NET` runtime or SDK is required.
- **`pyswisseph` & Avoiding Microsoft C++ Build Tools**:
  - `pyswisseph` (Swiss Ephemeris) is a C extension module.
  - **Recommended (No Compiler Needed)**: Using **Python 3.11 or 3.12** on Windows allows `pip` to install `pyswisseph` (and other native packages such as `pydantic-core`, `pymongo`, `httptools`, `watchfiles`, and `websockets`) from prebuilt `win_amd64` binary wheels — **avoiding the need to install Microsoft C++ Build Tools**.
  - **If using newer Python versions (3.13+) or platforms without prebuilt wheels**: `pip` will fall back to compiling `pyswisseph` from source, which requires **Microsoft C++ Build Tools** (*Desktop development with C++* workload in Visual Studio Build Tools) on Windows, or `gcc` + Python development headers (`python3-dev`) on Linux.
  - If multiple Python versions are installed on Windows, explicitly create `.venv` with Python 3.11 or 3.12 (`py -3.11 -m venv .venv` or `py -3.12 -m venv .venv`) to skip C++ build tool installation.

## Setup & Run

1. Copy `.env.example` to `.env` and customize `APP_PORT` (default `8080`), `MONGODB_URI`, `SECRET_KEY`, `ADMIN_PASSWORD`, and optional OAuth/SMTP settings.
2. Create a Python virtual environment (`.venv`) using Python 3.11 or 3.12 and install dependencies:
   ```powershell
   # Recommended on Windows (avoids MS C++ Build Tools):
   py -3.11 -m venv .venv
   # Or if Python 3.11/3.12 is already your default `python`:
   # python -m venv .venv

   .venv\Scripts\pip.exe install -r requirements.txt
   ```
3. Start the web server:
   ```powershell
   .venv\Scripts\python.exe run.py
   ```
4. Open `http://127.0.0.1:8080` (or your configured `APP_HOST`:`APP_PORT`) in your browser.
   - Default dev admin login (override via `.env`): `admin` / `temple123`.

## Project Structure

- `run.py` — Uvicorn entrypoint reading `APP_HOST` and `APP_PORT` from configuration
- `app/main.py` — FastAPI routes, middleware, OAuth SSO, CRUD, reports, email, Panchanga Explorer, and admin manage/backup routes
- `app/panchanga.py` — Swiss Ephemeris Panchanga engine, Tithi/Nakshatra/Moonrise/Solar rules, doubt flags
- `app/festivals.py` — Dharma Sindhu & Nirnaya Sindhu Kala-Vyapti festival, custom festival, sankramana, and utsavam engine
- `app/bulk_import.py` — `.xlsx` (Data Validation dropdowns) and `.csv` template generation and bulk import parser
- `app/auth.py` — Salted `scrypt` password hashing, session signing, secret encryption, encrypted backup crypto, login rate limiter
- `app/email_service.py` — SMTP configuration, monthly HTML/CSV report emailing, recipient parsing
- `app/report.py` — Monthly schedule builder, summary counts, and CSV export
- `app/models.py` — Devotee form parsing, advance seva end-date computation, rule serialization
- `app/db.py` — MongoDB and JSON-persisted `mongomock` database manager with full JSON backup export/restore
- `app/i18n.py` — English, Kannada, and Sanskrit/Devanagari labels and calendars
- `tests/` — Pytest test suites covering Panchanga, festivals, sevas/Pradosha, bulk import, email, OAuth/security, admin management/encrypted backups, and CRUD

## Running Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```
