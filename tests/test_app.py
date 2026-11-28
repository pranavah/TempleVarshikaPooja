"""Integration tests for FastAPI routes, admin auth, Indian language UTF-8 storage, and reports."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.db import DatabaseManager
from app.main import create_app


def _make_test_client(tmp_path: Path) -> TestClient:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "test_db.json",
        default_admin_username="admin",
        default_admin_password="secret123",
        default_temple_name="Sri Test Temple",
        default_city="Mysuru",
        default_latitude=12.2958,
        default_longitude=76.6394,
        default_elevation=760.0,
        default_timezone="Asia/Kolkata",
        default_ayanamsa="lahiri",
        default_solar_rule="sunset",
    )
    db = DatabaseManager(cfg, force_mock=True)
    app = create_app(config=cfg, db_manager=db)
    return TestClient(app)


def test_auth_required_for_admin_routes(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)

    # Unauthenticated access to new entry redirects to /login
    r = client.get("/devotees/new", follow_redirects=False)
    assert r.status_code == 303
    assert "/login" in r.headers["location"]

    # Unauthenticated post to resolve redirects to /login
    r2 = client.post(
        "/reports/resolve",
        data={
            "devotee_id": "abc",
            "year": "2026",
            "month": "11",
            "occurrence_key": "1",
            "selected_date": "2026-11-27",
        },
        follow_redirects=False,
    )
    assert r2.status_code == 303
    assert "/login" in r2.headers["location"]


def test_full_devotee_crud_multilingual_and_report_override(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)

    # Login as admin
    login_resp = client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next_url": "/devotees/new"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303

    # Create devotee in Kannada + Sankashta Chaturthi
    create_1 = client.post(
        "/devotees/new",
        data={
            "name": "ಶ್ರೀ ವಿಶ್ವನಾಥ ಭಟ್",
            "gotra": "ಕಶ್ಯಪ",
            "janma_nakshatra": "ರೋಹಿಣಿ",
            "phone": "9845012345",
            "preferred_language": "kn",
            "pooja_category": "shashvata",
            "pooja_name": "ಸಂಕಷ್ಟಹರ ಗಣಪತಿ ಪೂಜೆ",
            "sankalpa_notes": "ಕುಟುಂಬ ಕ್ಷೇಮಕ್ಕಾಗಿ",
            "active": "true",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
        },
        follow_redirects=False,
    )
    assert create_1.status_code == 303

    # Create devotee in Devanagari with Feb 30th monthly (creates a doubt in Feb 2026!)
    create_2 = client.post(
        "/devotees/new",
        data={
            "name": "रामचन्द्र शर्मा",
            "gotra": "भारद्वाज",
            "preferred_language": "sa",
            "pooja_category": "masika",
            "pooja_name": "अभिषेकम्",
            "active": "true",
            "calendar_type": "gregorian_date",
            "frequency": "monthly",
            "gregorian_day": "30",
        },
        follow_redirects=False,
    )
    assert create_2.status_code == 303

    # Verify devotees list renders UTF-8 names
    list_resp = client.get("/devotees")
    assert list_resp.status_code == 200
    assert "ಶ್ರೀ ವಿಶ್ವನಾಥ ಭಟ್" in list_resp.text
    assert "रामचन्द्र शर्मा" in list_resp.text

    # Check November 2026 report: Sankashta on 2026-11-27, Gregorian 30th on 2026-11-30
    nov_report = client.get("/reports?year=2026&month=11")
    assert nov_report.status_code == 200
    assert "2026-11-27" in nov_report.text
    assert "2026-11-30" in nov_report.text

    # Check February 2026 report: 30th has a doubt -> needs admin decision
    feb_report = client.get("/reports?year=2026&month=2")
    assert feb_report.status_code == 200
    assert "Needs Admin Decision" in feb_report.text

    # Find devotee 2 ID and resolve doubt to 2026-02-28
    db = client.app.state.db
    devs = db.list_devotees(search="रामचन्द्र")
    assert len(devs) == 1
    dev2_id = devs[0]["id"]

    res_resp = client.post(
        "/reports/resolve",
        data={
            "devotee_id": dev2_id,
            "year": "2026",
            "month": "2",
            "occurrence_key": "1",
            "selected_date": "2026-02-28",
            "note": "Approved last day of Feb",
            "action": "save",
        },
        follow_redirects=False,
    )
    assert res_resp.status_code == 303

    feb_after = client.get("/reports?year=2026&month=2")
    assert "Admin Confirmed" in feb_after.text
    assert "Approved last day of Feb" in feb_after.text

    # Export CSV works with UTF-8 BOM
    csv_resp = client.get("/reports/export.csv?year=2026&month=11")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "2026-11-27" in csv_resp.text
    assert "ಶ್ರೀ ವಿಶ್ವನಾಥ ಭಟ್" in csv_resp.text

    # Preview API
    prev_resp = client.get(
        "/api/preview-rule?year=2026&calendar_type=weekly&month_scope=lunar&lunar_month=8&weekday=0"
    )
    assert prev_resp.status_code == 200
    data = prev_resp.json()
    assert len(data["occurrences"]) >= 4

    # Language switch to Kannada & Sanskrit
    kn_resp = client.get("/set-lang/kn?next=/", follow_redirects=True)
    assert kn_resp.status_code == 200
    assert "ದೇವಸ್ಥಾನ ವಾರ್ಷಿಕ ಮತ್ತು ಶಾಶ್ವತ ಪೂಜಾ ನಿರ್ವಹಣೆ" in kn_resp.text

    sa_resp = client.get("/set-lang/sa?next=/", follow_redirects=True)
    assert sa_resp.status_code == 200
    assert "मन्दिर वार्षिक एवं शाश्वत पूजा प्रबन्धनम्" in sa_resp.text

    # Update temple settings to custom coordinates
    set_resp = client.post(
        "/settings",
        data={
            "temple_name": "Sri Udupi Temple",
            "city": "Udupi",
            "latitude": "13.3409",
            "longitude": "74.7421",
            "elevation": "39.0",
            "timezone": "Asia/Kolkata",
            "ayanamsa": "lahiri",
            "solar_rule": "sunset",
            "default_ui_lang": "en",
        },
        follow_redirects=True,
    )
    assert set_resp.status_code == 200
    assert "Sri Udupi Temple" in set_resp.text
