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
    default_city: str
    default_latitude: float
    default_longitude: float
    default_elevation: float
    default_timezone: str
    default_ayanamsa: str
    default_solar_rule: str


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
        default_temple_name=os.getenv("TEMPLE_NAME", "Sri Temple Trust"),
        default_city=os.getenv("TEMPLE_CITY", "Mysuru (Ontikoppal Panchanga)"),
        default_latitude=float(os.getenv("TEMPLE_LATITUDE", "12.2958")),
        default_longitude=float(os.getenv("TEMPLE_LONGITUDE", "76.6394")),
        default_elevation=float(os.getenv("TEMPLE_ELEVATION", "760.0")),
        default_timezone=os.getenv("TEMPLE_TIMEZONE", "Asia/Kolkata"),
        default_ayanamsa=os.getenv("TEMPLE_AYANAMSA", "lahiri"),
        default_solar_rule=os.getenv("TEMPLE_SOLAR_RULE", "sunset"),
    )
