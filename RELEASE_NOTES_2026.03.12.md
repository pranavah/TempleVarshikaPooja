# Temple Varshika & Shashvata Pooja Management

## Release 2026.03.12

These are the first consolidated release notes for the application. They describe the product as it stands in this release and summarize the work from the initial project commits through the current implementation.

## What the application does

Temple Varshika & Shashvata Pooja Management is a web application for temple administrators to maintain devotee and seva registrations, calculate recurring pooja dates using temple-specific calendar rules, review calendar ambiguities, and prepare monthly reports. It combines Gregorian dates, Sauramana (solar) dates, and the Ontikoppal Amavasyanta Panchanga, with festival calculations based on Dharma Sindhu and Nirnaya Sindhu traditions.

The application is built with Python, FastAPI, Jinja2, and Swiss Ephemeris. MongoDB is the primary database option. When enabled in configuration, a JSON-persisted `mongomock` database can be used if a local MongoDB server is unavailable.

## How it works

1. **Configure the temple.** Set the temple's location, latitude, longitude, elevation, timezone, ayanamsa, and solar Sankranti rule. Configure the database and, optionally, SMTP and OAuth credentials.
2. **Register a devotee and seva.** An administrator records devotee details and chooses a pooja category and recurrence rule, such as a Gregorian date, lunar tithi, nakshatra, solar tedi, weekday, nth weekday, festival, or a supported special observance. Live previews help review the selected rule and upcoming dates.
3. **Calculate observances.** The Panchanga and festival engines calculate dates for the configured location and calendar rules. Sunrise, moonrise, sunset, tithi, nakshatra, lunar and solar months, and festival-specific time windows are used where required.
4. **Review uncertainties.** When a date may be ambiguous—for example, because of Vriddhi, Kshaya, a boundary transition, duplicate monthly occurrences, Adhika Maasa, or Gregorian day overflow—the application surfaces the issue for administrator review. Administrators can select a calculated candidate, enter a custom date, or skip that occurrence. Yearly observance checks can also be compared with published Panchanga dates.
5. **Produce and deliver reports.** Generate monthly reports for all categories or a selected pooja category, then view, print, export as UTF-8 CSV, or email them. Report headings and relevant observance information are localized.

## Application capabilities

### Pooja schedules and calendar rules

- Supports Shashvata, Varshika, Masika, Saptahika, and Pradosha registrations, as well as dedicated Satyanarayana Pooja (Pournami) and Sankashta Hara Chaturthi observances.
- Supports Gregorian yearly and monthly dates, including handling and review of invalid or overflowing month days.
- Supports Ontikoppal Amavasyanta lunar month, paksha, tithi, and nakshatra rules, including Nija/Adhika Maasa preferences.
- Supports Sauramana solar month and tedi, solar month with lunar tithi or nakshatra, and Gregorian month with lunar tithi or nakshatra.
- Supports weekly and nth-weekday schedules (`1st`–`5th` or `Last`) for all months, specific Gregorian/lunar/solar months, and odd/even month selections.
- Supports festival-based registrations, including festivals, vratas, sankramanas, and observance periods computed by the festival engine.
- Applies observance-specific timing, including sunrise-based Udaya Tithi, Chandrodaya for Sankashta Hara Chaturthi, sunset for Purnima observances, and Pradosha or other Kala-Vyapti windows where appropriate.
- Tracks advance seva receipts and 3–24-month durations, with calculated end dates for supported recurring monthly sevas.

### Panchanga, festivals, and dashboard

- The dashboard presents the current Ontikoppal Panchanga, including sunrise, sunset, moonrise, lunar month, paksha, tithi, nakshatra, solar tedi, yoga, karana, and applicable daily kaal and muhurta intervals.
- Displays Ontikoppal Samvatsara, Gata Kali, and Gata Shalivaahana Shaka information.
- The Panchanga Explorer provides a monthly view of daily Panchanga details and computed Karnataka/Ontikoppal festivals and vratas.
- Festival calculations include relevant Kala-Vyapti windows such as Arunodaya, Udaya, Purvahna, Madhyahna, Aparahna, Pradosha, and Nishitha; solar Sankramanas; multi-day utsavams; and applicable weekly observances.
- Includes observances such as Sri Varasiddhi Vinaayaka Vrata, Chandramana Sri Rama Navami, Sri Krishna Janmashtami, Mahaa Shivaraatri, Maasa Shivaraatri, Deepaavali, Naraka Chaturdashi, Ratha Saptami, Mahaganapati Sahasra Modaka Homa, and others supported by the festival data.
- Supports upcoming Pradosha date selection and yearly observance confirmation for Sankashta Hara Chaturthi, Satyanarayana Pooja (Pournami), and Pradosha Pooja.

### Devotee administration and data entry

- Create, search, edit, deactivate, and delete devotee registrations.
- Preview recurrence rules and upcoming Pradosha dates during registration and editing.
- Import devotee records from CSV or Excel using downloadable templates. Excel templates include validation dropdowns for supported fields.
- Validate imports before applying them, identify duplicate records and duplicate rows in the same file, and choose whether to skip or force-import selected duplicates.
- Supports UTF-8 devotee details, including names, gotra, nakshatra, addresses, and sankalpa notes in Indian languages or English.

### Reports and email

- Generate monthly reports for all pooja categories or filter to a category.
- Provides dedicated layouts for Shashvata Pooja, Sankashta Hara Chaturthi, and Satyanarayana Pooja (Pournami).
- Offers HTML viewing and print layouts, UTF-8 CSV export, and SMTP email delivery.
- Localizes report labels and category names in English, Kannada, and Sanskrit/Devanagari.
- Includes sequential row numbers and Sankashta Hara Chaturthi observance details in applicable report formats.

### Administrator configuration and backup

- Enable or disable calendar types available for new registrations while retaining existing records and their calendar information.
- Add and manage custom festivals using lunar tithi, lunar nakshatra, solar date, or Gregorian date rules and a selected Kala-Vyapti window.
- Keep disabled built-in and custom festivals out of the Explorer, new registrations, and previews until re-enabled.
- Export and restore database and settings backups as encrypted, HMAC-authenticated `.tvpbak` files. Backups cover the devotees, date overrides, settings, and administrator collections; a passphrase or the application `SECRET_KEY` is used for protection.
- Configure temple identity and contact details, location and calendar settings, database connection, and email delivery from the application settings.

### Authentication, privacy, and localization

- Supports administrator password changes with salted scrypt hashing, password-strength checks, and invalidation of prior sessions after a password change.
- Uses authenticated session cookies, login rate limiting, HTTP security headers, and encryption at rest for stored OAuth client secrets and SMTP passwords.
- Optional Google and Zoho OAuth2 sign-in can be configured with an email allowlist.
- Provides English, Kannada, and Sanskrit/Devanagari interface labels while preserving UTF-8 user-entered content.

## Development history: initial commit to this release

- **Initial project foundation (November 28, 2026):** Established the Python application structure, configuration, web templates, static assets, and initial tests. Added administrator account functionality, Google and Zoho OAuth2 sign-in, and an account page. Added the local VS Code launch task and configured the application port.
- **Imports and recurring observances (November 28–29):** Added CSV/Excel templates and bulk-import workflows, then expanded recurring schedule rules with nth-day and nth-weekday support. Added email reporting and the special Satyanarayana Pooja and Sankashta Hara Chaturthi observances.
- **Panchanga and festival coverage (November 30):** Expanded the festival data and calculations around Dharma Sindhu and Nirnaya Sindhu traditions and improved the dashboard Panchanga presentation.
- **Administration and expanded festival handling (December 2):** Added multi-festival selection for registrations, additional festival-specific fields and Mahaganapati Sahasra Modaka Homa. Improved import duplicate validation, devotee editing, and Panchanga calculations. Added calendar enable/disable controls, custom festival management, and encrypted database/settings backup and restore.
- **Reporting and observance review (December 3):** Added category-filtered monthly reports and dedicated layouts, multilingual report naming, sequential report rows, and additional Sankashta Hara Chaturthi report details. Added dashboard calendar-era details, clickable summary cards, yearly observance confirmation and published Panchanga validation.

## Setup and running

See [README.md](README.md) for the full setup guide. In brief:

1. Copy `.env.example` to `.env`; configure `MONGODB_URI`, a strong `SECRET_KEY`, and a strong `ADMIN_PASSWORD`, along with any optional OAuth or SMTP settings.
2. Install dependencies from `requirements.txt` in a Python virtual environment.
3. Start the server with `python run.py`.
4. Open the configured `APP_HOST` and `APP_PORT` in a browser (defaults: `127.0.0.1:8080`).

Change the development administrator credentials before using the application with real temple or devotee data.

## Verification

- Test suite at package preparation: **47 passed**.
- Tests cover application routes and CRUD, Panchanga and festivals, sevas and Pradosha, bulk import, email, OAuth/security, and administrator management and encrypted backups.
