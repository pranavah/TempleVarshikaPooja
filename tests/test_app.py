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
        default_temple_name_kn="ಶ್ರೀ ಪರೀಕ್ಷಾ ದೇವಸ್ಥಾನ",
        default_temple_name_sa="श्री परीक्षा मन्दिरम्",
        default_organization_type="trust",
        default_organization_name="",
        default_temple_address="",
        default_temple_phone="",
        default_temple_email="",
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

    # Verify Edit link appears on report and /devotees/{id}/edit renders existing data cleanly
    assert f"/devotees/{dev2_id}/edit" in nov_report.text
    assert f"/devotees/{dev2_id}/edit" in list_resp.text
    edit_page = client.get(f"/devotees/{dev2_id}/edit")
    assert edit_page.status_code == 200
    assert "रामचन्द्र शर्मा" in edit_page.text
    assert "Update Registration" in edit_page.text

    # Edit devotee 2 to pause/update pooja_name and verify update persists
    edit_submit = client.post(
        f"/devotees/{dev2_id}/edit",
        data={
            "name": "रामचन्द्र शर्मा (Updated)",
            "gotra": "भारद्वाज",
            "preferred_language": "sa",
            "pooja_category": "masika",
            "pooja_name": "रुद्राभिषेकम्",
            "active": "true",
            "calendar_type": "gregorian_date",
            "frequency": "monthly",
            "gregorian_day": "30",
        },
        follow_redirects=False,
    )
    assert edit_submit.status_code == 303
    assert "msg=updated" in edit_submit.headers["location"]
    updated_dev2 = db.get_devotee(dev2_id)
    assert updated_dev2 is not None
    assert updated_dev2["name"] == "रामचन्द्र शर्मा (Updated)"
    assert updated_dev2["pooja_name"] == "रुद्राभिषेकम्"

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

    # Update temple identity, contact info, and custom coordinates
    set_resp = client.post(
        "/settings",
        data={
            "temple_name_en": "Sri Krishna Temple",
            "temple_name_kn": "ಶ್ರೀ ಕೃಷ್ಣ ದೇವಸ್ಥಾನ",
            "temple_name_sa": "श्री कृष्ण मन्दिरम्",
            "organization_type": "govt_undertaking",
            "organization_name": "Karnataka Endowment Dept",
            "temple_address": "Car Street, Udupi 576101",
            "temple_phone": "+91 820 2520598",
            "temple_email": "info@udupitemple.org",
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
    assert "Karnataka Endowment Dept" in set_resp.text
    assert "Car Street, Udupi 576101" in set_resp.text
    assert "+91 820 2520598" in set_resp.text
    assert "info@udupitemple.org" in set_resp.text

    # Verify English, Kannada, and Sanskrit temple names render in the page heading
    en_home = client.get("/set-lang/en?next=/", follow_redirects=True)
    assert "Sri Krishna Temple" in en_home.text
    assert "Govt Undertaking" in en_home.text

    kn_home = client.get("/set-lang/kn?next=/", follow_redirects=True)
    assert "ಶ್ರೀ ಕೃಷ್ಣ ದೇವಸ್ಥಾನ" in kn_home.text

    sa_home = client.get("/set-lang/sa?next=/", follow_redirects=True)
    assert "श्री कृष्ण मन्दिरम्" in sa_home.text

    rep_home = client.get("/reports?year=2026&month=11")
    assert "Car Street, Udupi 576101" in rep_home.text
    assert "+91 820 2520598" in rep_home.text

    # Register Nth weekday of Shravana Maasa (2nd Saturday) via form & preview API
    nth_resp = client.post(
        "/devotees/new",
        data={
            "name": "Sri Shravana Devotee",
            "preferred_language": "kn",
            "pooja_category": "varshika",
            "pooja_name": "Shravana Shanivara Pooja",
            "active": "true",
            "calendar_type": "weekly",
            "month_scope": "lunar",
            "lunar_month": "5",
            "weekday": "5",
            "weekday_occurrence": "2",
        },
        follow_redirects=False,
    )
    assert nth_resp.status_code == 303
    nth_devs = db.list_devotees(search="Sri Shravana Devotee")
    assert len(nth_devs) == 1
    assert nth_devs[0]["schedule"]["weekday_occurrence"] == 2

    prev_nth = client.get(
        "/api/preview-rule?lang=en&year=2026&calendar_type=weekly&month_scope=lunar&lunar_month=5&weekday=5&weekday_occurrence=2"
    )
    assert prev_nth.status_code == 200
    assert len(prev_nth.json()["occurrences"]) == 1
    assert "2nd Saturday" in prev_nth.json()["rule_summary"]


def test_dashboard_renders_today_panchanga_timings(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)
    dash = client.get("/")
    assert dash.status_code == 200
    for label in (
        "Yoga",
        "Karana",
        "Brahmi Muhurta",
        "Sumuhurtha",
        "Rahu Kaala",
        "Yamaganda",
        "Gulika Kaala",
        "Durmuhurtha",
    ):
        assert label in dash.text


def test_weekly_multi_month_devotee_form_and_preview(tmp_path: Path) -> None:
    cfg = AppConfig(
        app_name="Test Multi-Month App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "mm_db.json",
        default_admin_username="admin",
        default_admin_password="secret123",
        default_temple_name="Sri Test Temple",
        default_temple_name_kn="",
        default_temple_name_sa="",
        default_organization_type="trust",
        default_organization_name="",
        default_temple_address="",
        default_temple_phone="",
        default_temple_email="",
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
    client = TestClient(app)

    login_resp = client.post(
        "/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 303

    # Register Last Sunday of every alternate Gregorian month (1, 3, 5, 7, 9, 11)
    create_resp = client.post(
        "/devotees/new",
        data={
            "name": "Alternate Month Sunday Devotee",
            "preferred_language": "en",
            "pooja_category": "masika",
            "pooja_name": "Alternate Month Last Sunday Pooja",
            "active": "true",
            "calendar_type": "weekly",
            "month_scope": "gregorian",
            "gregorian_months": ["1", "3", "5", "7", "9", "11"],
            "weekday": "6",
            "weekday_occurrence": "-1",
        },
        follow_redirects=False,
    )
    assert create_resp.status_code == 303

    devs = db.list_devotees(search="Alternate Month Sunday Devotee")
    assert len(devs) == 1
    assert devs[0]["schedule"]["gregorian_months"] == [1, 3, 5, 7, 9, 11]
    assert devs[0]["schedule"]["weekday_occurrence"] == -1
    assert devs[0]["schedule"]["weekday"] == 6

    # Check edit page renders saved multi-month selection
    edit_page = client.get(f"/devotees/{devs[0]['id']}/edit")
    assert edit_page.status_code == 200
    assert "Last" in edit_page.text
    assert 'name="gregorian_months"' in edit_page.text

    # Check /api/preview-rule returns the 6 alternate-month dates in 2026
    prev = client.get(
        "/api/preview-rule?year=2026&calendar_type=weekly&month_scope=gregorian&gregorian_months=1,3,5,7,9,11&weekday=6&weekday_occurrence=-1"
    )
    assert prev.status_code == 200
    assert [o["date"] for o in prev.json()["occurrences"]] == [
        "2026-01-25",
        "2026-03-29",
        "2026-05-31",
        "2026-07-26",
        "2026-09-27",
        "2026-11-29",
    ]

    # Regression check: Sankashta Hara Chaturthi yearly for specific lunar month (e.g. Kartika=8)
    # must NOT fall back to Chaitra (1) even if stale lunar_months=1 is submitted/queried.
    prev_sk = client.get(
        "/api/preview-rule?year=2026&calendar_type=sankashta_chaturthi&frequency=yearly&month_scope=lunar&lunar_month=8&lunar_months=1"
    )
    assert prev_sk.status_code == 200
    assert [o["date"] for o in prev_sk.json()["occurrences"]] == ["2026-11-27"]

    sk_create = client.post(
        "/devotees/new",
        data={
            "name": "Kartika Sankashta Devotee",
            "preferred_language": "kn",
            "pooja_category": "varshika",
            "pooja_name": "Kartika Sankashta Pooja",
            "active": "true",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "yearly",
            "month_scope": "lunar",
            "lunar_month": "8",
            "lunar_months": ["1"],
        },
        follow_redirects=False,
    )
    assert sk_create.status_code == 303
    sk_devs = db.list_devotees(search="Kartika Sankashta Devotee")
    assert len(sk_devs) == 1
    assert sk_devs[0]["schedule"]["lunar_month"] == 8
    assert sk_devs[0]["schedule"]["lunar_months"] == []
    rep_nov = client.get("/reports?year=2026&month=11")
    assert "Kartika Sankashta Devotee" in rep_nov.text
    assert "2026-11-27" in rep_nov.text
