# Temple Varshika & Shashvata Pooja Management

A Python (FastAPI + Jinja2 + Swiss Ephemeris + MongoDB) web application for managing **Shashvata**, **Varshika**, **Masika**, and **Saptahika** temple pooja registrations using **Ontikoppal (Amavasyanta) Panchanga**, **Sauramana (Solar)**, and **Gregorian** calendar rules.

## Features

- **Comprehensive Calendar & Panchanga Rules**:
  - **Gregorian Date**: Yearly (e.g., Jan 1, Jul 15, Oct 30) or Monthly (e.g., 30th of every month, with Feb overflow doubt handling).
  - **Amavasyanta Lunar Month + Paksha + Tithi**: Ontikoppal Panchanga standard (`Chaitra` to `Phalguna`, `Shukla`/`Krishna`, `Prathama` to `Purnima`/`Amavasya`), Sunrise-based (`Udaya Tithi`), with Adhika Maasa preference (`Nija` / `Adhika` / `Both` / `Ask`).
  - **Amavasyanta Lunar Month + Nakshatra**: e.g., `Chaitra` + `Punarvasu`.
  - **Solar Month (Sauramana) Combinations**:
    - Solar Month + Solar Date (`Tedi` 1–32)
    - Solar Month + Paksha + Lunar Tithi (e.g., `Simha Maasa Krishna Chaturthi`, `Dhanurmaasa Shukla Ekadashi`)
    - Solar Month + Nakshatra (e.g., `Simha Maasa Shravana`)
  - **Gregorian Month + Lunar Tithi / Nakshatra**: e.g., `June Krishna Paksha Chaturthi` (automatically selects the **first** occurrence when it occurs twice in the month, and surfaces both options as a doubt for admin review).
  - **Sankashta Hara Chaturthi**: Evaluated against the Tithi **before Moonrise** (`Chandrodaya`) on the day, across Every Month, a specific Lunar Month, Solar Month, or Gregorian Month.
  - **Weekly**: Every specific weekday (e.g., every Saturday) or scoped to a Lunar/Solar/Gregorian month (e.g., every Monday of `Kartika Maasa`).
- **Doubt Detection & Admin Resolution**:
  - Flags Vriddhi (consecutive sunrises), Kshaya (skipped sunrise), near-sunrise/moonrise boundary transitions, multiple occurrences in a month, Adhika Maasa, and Gregorian day overflow.
  - Logged-in administrators can pick from computed candidate options (or a custom `yyyy-MM-dd` date, or Skip) directly in the Monthly Report, saved in MongoDB.
- **Multilingual Support**:
  - Full UTF-8 storage for devotee names, gotra, nakshatra, address, and sankalpa notes in **any Indian language** or English.
  - Switchable UI labels in **English**, **Kannada (ಕನ್ನಡ)**, and **Sanskrit/Devanagari (संस्कृतम् / हिन्दी)**.
- **Month-wise Report & Export**:
  - Outputs Gregorian dates in `yyyy-MM-dd` format, sorted chronologically, with print view and UTF-8 CSV export.
- **Configurable Temple Coordinates & Database**:
  - Custom city, latitude, longitude, elevation, timezone, ayanamsa (`Lahiri`, `Raman`, `KP`), and Solar Sankranti rule (`sunset`, `sunrise`, `midnight`) in **Temple Settings**.
  - Connects to MongoDB via `MONGODB_URI`, with an automatic local JSON-backed `mongomock` fallback (`data/local_db.json`) if no local MongoDB server is running.

## Setup & Run

1. Copy `.env.example` to `.env` and customize `MONGODB_URI`, `SECRET_KEY`, and `ADMIN_PASSWORD`.
2. Activate the virtual environment and install dependencies (if not already installed):
   ```powershell
   .venv\Scripts\pip.exe install -r requirements.txt
   ```
3. Start the web server:
   ```powershell
   .venv\Scripts\python.exe run.py
   ```
4. Open `http://127.0.0.1:8080` in your browser.
   - Default dev admin login (override via `.env`): `admin` / `temple123`.

## Running Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```
