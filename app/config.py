"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class AppConfig:
    app_name: str
    secret_key: str
    mongodb_uri: str
    mongodb_db: str
    use_mock_fallback: bool
    mock_data_file: Path
    default_admin_username: str
    default_admin_password: str
    default_temple_name: str
    default_temple_name_kn: str
    default_temple_name_sa: str
    default_organization_type: str
    default_organization_name: str
    default_temple_address: str
    default_temple_phone: str
    default_temple_email: str
    default_city: str
    default_latitude: float
    default_longitude: float
    default_elevation: float
    default_timezone: str
    default_ayanamsa: str
    default_solar_rule: str
    cookie_secure: bool = False
    google_client_id: str = ""
    google_client_secret: str = ""
    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_accounts_domain: str = "https://accounts.zoho.in"
    oauth_allowed_emails: str = ""
    host: str = "127.0.0.1"
    port: int = 8080
    reload: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: str = "starttls"
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_from_name: str = ""
    default_report_recipients: str = ""


def get_config() -> AppConfig:
    data_dir = BASE_DIR / "data"
    return AppConfig(
        app_name=os.getenv("APP_NAME", "Temple Varshika Pooja Management"),
        secret_key=os.getenv("SECRET_KEY", "change-this-dev-secret-key-in-production"),
        mongodb_uri=os.getenv("MONGODB_URI", "mongodb://localhost:27017"),
        mongodb_db=os.getenv("MONGODB_DB", "temple_varshika_pooja"),
        use_mock_fallback=os.getenv("USE_MOCK_FALLBACK", "true").lower() in {"1", "true", "yes"},
        mock_data_file=Path(os.getenv("MOCK_DATA_FILE", str(data_dir / "local_db.json"))),
        default_admin_username=os.getenv("ADMIN_USERNAME", "admin"),
        default_admin_password=os.getenv("ADMIN_PASSWORD", "temple123"),
        default_temple_name=os.getenv("TEMPLE_NAME_EN", os.getenv("TEMPLE_NAME", "Sri Temple Trust")),
        default_temple_name_kn=os.getenv("TEMPLE_NAME_KN", ""),
        default_temple_name_sa=os.getenv("TEMPLE_NAME_SA", ""),
        default_organization_type=os.getenv("TEMPLE_ORG_TYPE", "trust"),
        default_organization_name=os.getenv("TEMPLE_ORG_NAME", ""),
        default_temple_address=os.getenv("TEMPLE_ADDRESS", ""),
        default_temple_phone=os.getenv("TEMPLE_PHONE", ""),
        default_temple_email=os.getenv("TEMPLE_EMAIL", ""),
        default_city=os.getenv("TEMPLE_CITY", "Mysuru (Ontikoppal Panchanga)"),
        default_latitude=float(os.getenv("TEMPLE_LATITUDE", "12.2958")),
        default_longitude=float(os.getenv("TEMPLE_LONGITUDE", "76.6394")),
        default_elevation=float(os.getenv("TEMPLE_ELEVATION", "760.0")),
        default_timezone=os.getenv("TEMPLE_TIMEZONE", "Asia/Kolkata"),
        default_ayanamsa=os.getenv("TEMPLE_AYANAMSA", "lahiri"),
        default_solar_rule=os.getenv("TEMPLE_SOLAR_RULE", "sunset"),
        cookie_secure=os.getenv("COOKIE_SECURE", "false").lower() in {"1", "true", "yes"},
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
        zoho_client_id=os.getenv("ZOHO_CLIENT_ID", ""),
        zoho_client_secret=os.getenv("ZOHO_CLIENT_SECRET", ""),
        zoho_accounts_domain=os.getenv("ZOHO_ACCOUNTS_DOMAIN", "https://accounts.zoho.in"),
        oauth_allowed_emails=os.getenv("OAUTH_ALLOWED_EMAILS", ""),
        host=os.getenv("APP_HOST", "127.0.0.1"),
        port=int(os.getenv("APP_PORT") or os.getenv("PORT") or "8080"),
        reload=os.getenv("APP_RELOAD", "true").lower() in {"1", "true", "yes"},
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=int(os.getenv("SMTP_PORT") or "587"),
        smtp_security=os.getenv("SMTP_SECURITY", "starttls"),
        smtp_username=os.getenv("SMTP_USERNAME", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_from_email=os.getenv("SMTP_FROM_EMAIL", ""),
        smtp_from_name=os.getenv("SMTP_FROM_NAME", ""),
        default_report_recipients=os.getenv("DEFAULT_REPORT_RECIPIENTS", ""),
    )
