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
        "Samvatsara (Ontikoppal)",
        "Gata Kali",
        "Gata Shalivaahana Shaka",
    ):
        assert label in dash.text

    # Dashboard stat cards link to devotees, monthly report (all & doubts), and panchanga
    assert 'href="/devotees" class="stat-card stat-card-link"' in dash.text
    assert 'href="/reports?year=' in dash.text
    assert '&only_doubts=true" class="stat-card stat-card-link"' in dash.text
    assert 'href="/panchanga?year=' in dash.text

    # Footer credit appears on dashboard, devotees, and panchanga pages, but NOT on /reports
    for url in ("/", "/devotees", "/panchanga"):
        resp = client.get(url)
        assert resp.status_code == 200
        assert "https://github.com/pranavah" in resp.text
        assert "with support of Antigravity" in resp.text

    rep = client.get("/reports")
    assert rep.status_code == 200
    assert "https://github.com/pranavah" not in rep.text
    assert "with support of Antigravity" not in rep.text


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


def test_edit_devotee_save_and_cancel_prev_next_navigation(tmp_path: Path) -> None:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "test_nav_db.json",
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
    client = TestClient(app)

    res_login = client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next": "/"},
        follow_redirects=False,
    )
    assert res_login.status_code == 303

    # Create 3 devotees sequentially.
    for idx in (1, 2, 3):
        r = client.post(
            "/devotees/new",
            data={
                "name": f"Devotee Nav {idx}",
                "phone": f"990000000{idx}",
                "pooja_name": f"Archana {idx}",
                "calendar_type": "gregorian_date",
                "frequency": "yearly",
                "gregorian_month": "12",
                "gregorian_day": str(idx),
                "active": "on",
            },
            follow_redirects=False,
        )
        assert r.status_code == 303

    ordered = db.list_devotees()
    assert len(ordered) == 3
    first_id, mid_id, last_id = ordered[0]["id"], ordered[1]["id"], ordered[2]["id"]

    # First entry: previous options disabled, next options point to mid_id.
    first_html = client.get(f"/devotees/{first_id}/edit").text
    assert "Entry 1 of 3" in first_html
    assert "Save &amp; Previous" in first_html
    assert "Save &amp; Next" in first_html
    assert "Cancel &amp; Previous" in first_html
    assert "Cancel &amp; Next" in first_html
    assert f'/devotees/{mid_id}/edit' in first_html

    # Middle entry: Save & Next updates middle entry and redirects to last_id.
    res_save_next = client.post(
        f"/devotees/{mid_id}/edit",
        data={
            "name": "Devotee Nav Middle Updated",
            "phone": "9900000002",
            "pooja_name": "Archana 2",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "2",
            "active": "on",
            "nav_action": "save_next",
        },
        follow_redirects=False,
    )
    assert res_save_next.status_code == 303
    loc_next = res_save_next.headers["location"]
    assert f"/devotees/{last_id}/edit" in loc_next
    assert "msg=updated" in loc_next
    assert db.get_devotee(mid_id)["name"] == "Devotee Nav Middle Updated"

    # Follow redirect to last_id: shows updated banner & Cancel & Previous links to mid_id.
    last_html = client.get(loc_next).text
    assert "Entry 3 of 3" in last_html
    assert "Devotee registration updated successfully." in last_html
    assert f"/devotees/{mid_id}/edit" in last_html

    # Last entry: Save & Previous updates last_id and redirects to mid_id.
    res_save_prev = client.post(
        f"/devotees/{last_id}/edit",
        data={
            "name": "Devotee Nav Last Updated",
            "phone": "9900000003",
            "pooja_name": "Archana 3",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "3",
            "active": "on",
            "nav_action": "save_prev",
        },
        follow_redirects=False,
    )
    assert res_save_prev.status_code == 303
    assert f"/devotees/{mid_id}/edit" in res_save_prev.headers["location"]
    assert db.get_devotee(last_id)["name"] == "Devotee Nav Last Updated"

    # Regular Save redirects back to /devotees?msg=updated (preserving filter q).
    filtered_edit_html = client.get(f"/devotees/{mid_id}/edit?q=Nav").text
    assert f"/devotees/{first_id}/edit?q=Nav" in filtered_edit_html
    assert f"/devotees/{last_id}/edit?q=Nav" in filtered_edit_html

    res_save_only = client.post(
        f"/devotees/{mid_id}/edit",
        data={
            "name": "Devotee Nav Middle Final",
            "phone": "9900000002",
            "pooja_name": "Archana 2",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "2",
            "active": "on",
            "nav_action": "save",
            "_list_q": "Nav",
        },
        follow_redirects=False,
    )
    assert res_save_only.status_code == 303
    assert "/devotees?msg=updated&q=Nav" in res_save_only.headers["location"]
    assert db.get_devotee(mid_id)["name"] == "Devotee Nav Middle Final"

    # When on last entry, Save & Next falls back cleanly to devotee directory.
    res_last_next = client.post(
        f"/devotees/{last_id}/edit",
        data={
            "name": "Devotee Nav Last Final",
            "phone": "9900000003",
            "pooja_name": "Archana 3",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "3",
            "active": "on",
            "nav_action": "save_next",
        },
        follow_redirects=False,
    )
    assert res_last_next.status_code == 303
    assert res_last_next.headers["location"] == "/devotees?msg=updated"


def test_reports_ajax_resolve_and_confirmed_edit_toggle(tmp_path: Path) -> None:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "test_reports_ajax.json",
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
    client = TestClient(app)

    # Unauthenticated AJAX resolve gets 401 JSON (not HTML redirect).
    unauth = client.post(
        "/reports/resolve",
        data={
            "devotee_id": "missing",
            "year": "2026",
            "month": "2",
            "occurrence_key": "1",
            "selected_date": "2026-02-28",
        },
        headers={"Accept": "application/json", "X-Requested-With": "fetch"},
    )
    assert unauth.status_code == 401
    assert unauth.json()["ok"] is False

    res_login = client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next": "/"},
        follow_redirects=False,
    )
    assert res_login.status_code == 303

    # Add two devotees with Feb 30th doubt so both need Admin Decision in Feb 2026.
    for idx in (1, 2):
        r = client.post(
            "/devotees/new",
            data={
                "name": f"Feb30 Devotee {idx}",
                "phone": f"991100000{idx}",
                "pooja_name": "Masika Pooja",
                "calendar_type": "gregorian_date",
                "frequency": "monthly",
                "gregorian_month": "2",
                "gregorian_day": "30",
                "active": "on",
            },
            follow_redirects=False,
        )
        assert r.status_code == 303

    devs = db.list_devotees()
    dev1_id, dev2_id = devs[0]["id"], devs[1]["id"]

    # Pending report: both editors are visible (not hidden), Edit Decision buttons are hidden.
    rep_before = client.get("/reports?year=2026&month=2").text
    assert 'data-pending="true"' in rep_before
    assert "js-confirmed-edit-bar hidden" in rep_before
    assert 'doubt-box no-print js-decision-editor">' in rep_before

    # Invalid custom date format over AJAX returns 400 JSON.
    bad_ajax = client.post(
        "/reports/resolve",
        data={
            "devotee_id": dev1_id,
            "year": "2026",
            "month": "2",
            "occurrence_key": "1",
            "selected_date": "CUSTOM",
            "custom_date": "not-a-date",
            "note": "bad",
            "action": "save",
        },
        headers={"Accept": "application/json", "X-Requested-With": "fetch"},
    )
    assert bad_ajax.status_code == 400
    assert bad_ajax.json()["ok"] is False

    # Confirm dev1 via AJAX -> returns JSON without full-page redirect.
    ok_ajax = client.post(
        "/reports/resolve",
        data={
            "devotee_id": dev1_id,
            "year": "2026",
            "month": "2",
            "occurrence_key": "1",
            "selected_date": "2026-02-28",
            "note": "Confirmed Feb last day",
            "action": "save",
        },
        headers={"Accept": "application/json", "X-Requested-With": "fetch"},
    )
    assert ok_ajax.status_code == 200
    payload = ok_ajax.json()
    assert payload == {
        "ok": True,
        "action": "saved",
        "final_date": "2026-02-28",
        "resolved_by": "admin",
        "note": "Confirmed Feb last day",
        "updated_items": [{"devotee_id": dev1_id, "occurrence_key": "1"}],
    }

    # Subsequent /reports render: dev1 shows Edit Decision bar and hides select-date editor until Edit is clicked;
    # dev2 stays pending with select-date editor visible.
    rep_after = client.get("/reports?year=2026&month=2").text
    assert f'id="report-row-{dev1_id}-1"' in rep_after
    assert 'data-resolved="true"' in rep_after
    assert 'js-confirmed-edit-bar"' in rep_after
    assert 'doubt-box no-print js-decision-editor hidden"' in rep_after
    assert 'Edit Decision</button>' in rep_after

    # Clear dev1 decision via AJAX.
    clr_ajax = client.post(
        "/reports/resolve",
        data={
            "devotee_id": dev1_id,
            "year": "2026",
            "month": "2",
            "occurrence_key": "1",
            "selected_date": "2026-02-28",
            "action": "clear",
        },
        headers={"Accept": "application/json", "X-Requested-With": "fetch"},
    )
    assert clr_ajax.status_code == 200
    assert clr_ajax.json() == {"ok": True, "action": "cleared"}
    assert db.get_overrides_for_month(2026, 2) == {}


def test_reports_single_confirmation_for_same_day_pending_entries(tmp_path: Path) -> None:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "test_reports_bulk_same_day.json",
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
    client = TestClient(app)

    res_login = client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next": "/"},
        follow_redirects=False,
    )
    assert res_login.status_code == 303

    # Register 3 devotees all hitting the same Feb 30 doubt date (computed 2026-02-28)
    for idx in (1, 2, 3):
        r = client.post(
            "/devotees/new",
            data={
                "name": f"SameDay Devotee {idx}",
                "phone": f"992200000{idx}",
                "pooja_name": f"SameDay Pooja {idx}",
                "calendar_type": "gregorian_date",
                "frequency": "monthly",
                "gregorian_month": "2",
                "gregorian_day": "30",
                "active": "on",
            },
            follow_redirects=False,
        )
        assert r.status_code == 303

    devs = db.list_devotees()
    assert len(devs) == 3

    rep_html = client.get("/reports?year=2026&month=2").text
    assert "Confirm all 3 pending entries on 2026-02-28 together" in rep_html
    assert 'name="apply_same_day" value="true" checked' in rep_html
    # Both Previous Day (Feb 27) and Next Day (Mar 1) options are present in dropdown
    assert 'value="2026-02-27"' in rep_html
    assert 'value="2026-03-01"' in rep_html

    # Confirm once from first devotee with apply_same_day=true -> confirms all 3 entries together
    bulk_res = client.post(
        "/reports/resolve",
        data={
            "devotee_id": devs[0]["id"],
            "year": "2026",
            "month": "2",
            "occurrence_key": "1",
            "selected_date": "2026-03-01",
            "note": "Observed on Mar 1 for all 3",
            "action": "save",
            "apply_same_day": "true",
        },
        headers={"Accept": "application/json", "X-Requested-With": "fetch"},
    )
    assert bulk_res.status_code == 200
    body = bulk_res.json()
    assert body["ok"] is True
    assert body["final_date"] == "2026-03-01"
    assert len(body["updated_items"]) == 3
    assert {item["devotee_id"] for item in body["updated_items"]} == {d["id"] for d in devs}

    overrides = db.get_overrides_for_month(2026, 2)
    assert len(overrides) == 3
    for d in devs:
        ov = overrides[(d["id"], "1")]
        assert ov["selected_date"] == "2026-03-01"
        assert ov["note"] == "Observed on Mar 1 for all 3"

    # Re-render shows 0 pending, 3 resolved, and all select boxes hidden behind Edit Decision
    rep_done = client.get("/reports?year=2026&month=2").text
    assert '<strong id="report-needs-decision-count">0</strong>' in rep_done
    assert '<strong id="report-resolved-count">3</strong>' in rep_done
    assert 'Needs Admin Decision</span>' not in rep_done


def test_reports_pooja_category_formats_and_headers(tmp_path: Path) -> None:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "test_reports_categories.json",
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
    client = TestClient(app)

    assert client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next": "/"},
        follow_redirects=False,
    ).status_code == 303

    # 1. Shashvata devotee scheduled on Nov 2026
    assert client.post(
        "/devotees/new",
        data={
            "name": "Sri Ananth Bhat",
            "gotra": "Kashyapa",
            "janma_nakshatra": "Rohini",
            "pooja_category": "shashvata",
            "pooja_name": "Shashvata Pooja",
            "sankalpa_notes": "Family Peace & Arogyam",
            "active": "on",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "11",
            "gregorian_day": "15",
        },
        follow_redirects=False,
    ).status_code == 303

    # 2. Sankashta Hara Chaturthi devotee (Masika, 3 months Oct-Dec 2026 -> ends December 2026)
    assert client.post(
        "/devotees/new",
        data={
            "name": "Smt Lakshmi Devi",
            "gotra": "Bharadwaja",
            "janma_nakshatra": "Ashwini",
            "pooja_category": "masika",
            "pooja_name": "Sankashta Hara Chaturthi Pooja",
            "receipt_number": "RCPT-SK-101",
            "seva_start_date": "2026-10-01",
            "seva_duration_months": "3",
            "active": "on",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
        },
        follow_redirects=False,
    ).status_code == 303

    # 3. Satyanarayana Pooja (Pournami) devotee (Masika, 3 months Oct-Dec 2026 -> ends December 2026)
    assert client.post(
        "/devotees/new",
        data={
            "name": "Sri Venkat Rao",
            "gotra": "Vasishtha",
            "janma_nakshatra": "Pushya",
            "pooja_category": "masika",
            "pooja_name": "Satyanarayana Pooja",
            "receipt_number": "RCPT-ST-202",
            "seva_start_date": "2026-10-01",
            "seva_duration_months": "3",
            "active": "on",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
        },
        follow_redirects=False,
    ).status_code == 303

    # 4. Varshika devotee
    assert client.post(
        "/devotees/new",
        data={
            "name": "Sri Varshika Donor",
            "gotra": "Atri",
            "pooja_category": "varshika",
            "pooja_name": "Annual Abhisheka",
            "active": "on",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "11",
            "gregorian_day": "20",
        },
        follow_redirects=False,
    ).status_code == 303

    # Verify Shashvata report header & exact fields: Krama Sankhye, Name, Gotra, Nakshatra, Date, Sankalpa / Family Notes
    sh_rep = client.get("/reports?year=2026&month=11&pooja_category=shashvata").text
    assert "Shashvata Pooja Report" in sh_rep
    assert "<th>Krama Sankhye</th>" in sh_rep
    assert "<td>1</td>" in sh_rep
    assert "<th>Name</th>" in sh_rep
    assert "<th>Gotra</th>" in sh_rep
    assert "<th>Nakshatra</th>" in sh_rep
    assert "<th>Date</th>" in sh_rep
    assert "<th>Sankalpa / Family Notes</th>" in sh_rep
    assert "Lang:" not in sh_rep
    assert "Sri Ananth Bhat" in sh_rep
    assert "Kashyapa" in sh_rep
    assert "Rohini" in sh_rep
    assert "2026-11-15" in sh_rep
    assert "Family Peace &amp; Arogyam" in sh_rep
    assert "Smt Lakshmi Devi" not in sh_rep
    assert "Sri Varshika Donor" not in sh_rep

    sh_csv = client.get("/reports/export.csv?year=2026&month=11&pooja_category=shashvata").text
    assert "Krama Sankhye,Name,Gotra,Nakshatra,Date,Sankalpa / Family Notes" in sh_csv
    assert "1,Sri Ananth Bhat,Kashyapa,Rohini,2026-11-15,Family Peace & Arogyam" in sh_csv
    assert "Preferred Language" not in sh_csv

    # Verify Sankashta Hara Chaturthi report via Pooja Category dropdown AND Calendar Rule
    for qs in (
        "year=2026&month=11&pooja_category=sankashta_chaturthi",
        "year=2026&month=11&calendar_type=sankashta_chaturthi",
    ):
        sk_rep = client.get(f"/reports?{qs}").text
        assert "Sankashta Hara Chaturthi Pooja Report" in sk_rep
        assert "<th>Krama Sankhye</th>" in sk_rep
        assert "<th>Receipt Number</th>" in sk_rep
        assert "<th>Seva End</th>" in sk_rep
        assert "Lang:" not in sk_rep
        assert "Smt Lakshmi Devi" in sk_rep
        assert "Bharadwaja" in sk_rep
        assert "Ashwini" in sk_rep
        assert "RCPT-SK-101" in sk_rep
        assert "December 2026" in sk_rep
        assert "Sri Venkat Rao" not in sk_rep

    sk_csv = client.get("/reports/export.csv?year=2026&month=11&pooja_category=sankashta_chaturthi").text
    assert "Krama Sankhye,Name,Gotra,Nakshatra,Receipt Number,Seva End" in sk_csv
    assert "1,Smt Lakshmi Devi,Bharadwaja,Ashwini,RCPT-SK-101,December 2026" in sk_csv

    # Verify standard report also excludes Preferred Language and shows Krama Sankhye
    std_rep = client.get("/reports?year=2026&month=11").text
    assert "<th>Krama Sankhye</th>" in std_rep
    assert "Lang:" not in std_rep
    std_csv = client.get("/reports/export.csv?year=2026&month=11").text
    assert "Krama Sankhye,Pooja Date" in std_csv
    assert "Preferred Language" not in std_csv

    # Verify Satyanarayana Pooja (Pournami) uses the same format + updated header
    st_rep = client.get("/reports?year=2026&month=11&pooja_category=satyanarayana_purnima").text
    assert "Satyanarayana Pooja (Pournami) Report" in st_rep
    assert "<th>Krama Sankhye</th>" in st_rep
    assert "<th>Receipt Number</th>" in st_rep
    assert "<th>Seva End</th>" in st_rep
    assert "Sri Venkat Rao" in st_rep
    assert "Vasishtha" in st_rep
    assert "Pushya" in st_rep
    assert "RCPT-ST-202" in st_rep
    assert "December 2026" in st_rep
    assert "Smt Lakshmi Devi" not in st_rep

    st_csv = client.get("/reports/export.csv?year=2026&month=11&calendar_type=satyanarayana_purnima").text
    assert "Krama Sankhye,Name,Gotra,Nakshatra,Receipt Number,Seva End" in st_csv
    assert "1,Sri Venkat Rao,Vasishtha,Pushya,RCPT-ST-202,December 2026" in st_csv

    # Verify other Pooja Category headers update properly
    assert "Varshika Pooja Report" in client.get("/reports?year=2026&month=11&pooja_category=varshika").text
    assert "Masika Pooja Report" in client.get("/reports?year=2026&month=11&pooja_category=masika").text
    assert "Pradosha Pooja Report" in client.get("/reports?year=2026&month=11&pooja_category=pradosha").text
    assert "Saptahika Pooja Report" in client.get("/reports?year=2026&month=11&pooja_category=saptahika").text

    # Verify page header bar is hidden during print
    assert '<header class="topbar no-print">' in sh_rep
    css_text = client.get("/static/style.css").text
    assert ".topbar" in css_text.split("@media print", 1)[1]

    # Switch UI language to Kannada while preserving query params on /set-lang/kn
    kn_switch = client.get(
        "/set-lang/kn?next=%2Freports%3Fyear%3D2026%26month%3D11%26pooja_category%3Dshashvata",
        follow_redirects=False,
    )
    assert kn_switch.status_code == 303
    assert "pooja_category=shashvata" in kn_switch.headers["location"]

    # Kannada reports show localized category name in report header/title & columns (with Krama Sankhye)
    kn_sh = client.get("/reports?year=2026&month=11&pooja_category=shashvata").text
    assert "ಶಾಶ್ವತ ಪೂಜೆ ವರದಿ" in kn_sh
    assert "<title>ಶ್ರೀ ಪರೀಕ್ಷಾ ದೇವಸ್ಥಾನ — ನವೆಂಬರ್ 2026 ಶಾಶ್ವತ ಪೂಜೆ ವರದಿ</title>" in kn_sh
    assert "<th>ಕ್ರಮ ಸಂಖ್ಯೆ</th>" in kn_sh
    assert "<th>ಹೆಸರು</th>" in kn_sh
    assert "<th>ಸಂಕಲ್ಪ / ಕುಟುಂಬದ ವಿವರ</th>" in kn_sh
    assert "Lang:" not in kn_sh

    kn_sk = client.get("/reports?year=2026&month=11&pooja_category=sankashta_chaturthi").text
    assert "ಸಂಕಷ್ಟಹರ ಚತುರ್ಥಿ ಪೂಜೆ ವರದಿ" in kn_sk
    assert "<th>ರಸೀದಿ ಸಂಖ್ಯೆ</th>" in kn_sk
    assert "<th>ಸೇವಾ ಅಂತ್ಯ</th>" in kn_sk
    assert "ಡಿಸೆಂಬರ್ 2026" in kn_sk

    assert "ಸತ್ಯನಾರಾಯಣ ಪೂಜೆ (ಹುಣ್ಣಿಮೆ) ವರದಿ" in client.get("/reports?year=2026&month=11&pooja_category=satyanarayana_purnima").text
    assert "ವಾರ್ಷಿಕ ಪೂಜೆ ವರದಿ" in client.get("/reports?year=2026&month=11&pooja_category=varshika").text
    assert "ಮಾಸಿಕ ಪೂಜೆ ವರದಿ" in client.get("/reports?year=2026&month=11&pooja_category=masika").text
    assert "ಪ್ರದೋಷ ಪೂಜೆ ವರದಿ" in client.get("/reports?year=2026&month=11&pooja_category=pradosha").text
    assert "ಸಾಪ್ತಾಹಿಕ ಪೂಜೆ ವರದಿ" in client.get("/reports?year=2026&month=11&pooja_category=saptahika").text
    assert "ಪೂಜಾ ವರದಿ" in client.get("/reports?year=2026&month=11").text


def test_annual_observance_confirmation_and_monthly_report_population(tmp_path: Path) -> None:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "test_obs_confirm.json",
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
    client = TestClient(app)

    # Admin auth required on /admin/panchanga-dates routes
    r_unauth = client.get("/admin/panchanga-dates", follow_redirects=False)
    assert r_unauth.status_code == 303
    assert "/login" in r_unauth.headers["location"]

    assert client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next": "/"},
        follow_redirects=False,
    ).status_code == 303

    # Register devotees on Sankashta Chaturthi, Satyanarayana Purnima, and Pradosha Pooja
    for payload in (
        {
            "name": "Devotee Sankashta",
            "pooja_category": "masika",
            "pooja_name": "Sankashta Chaturthi",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
            "active": "on",
        },
        {
            "name": "Devotee Satyanarayana",
            "pooja_category": "masika",
            "pooja_name": "Satyanarayana Pooja",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
            "active": "on",
        },
        {
            "name": "Devotee Pradosha",
            "pooja_category": "pradosha",
            "pooja_name": "Pradosha Pooja",
            "calendar_type": "pradosha_pooja",
            "frequency": "fortnightly",
            "pradosha_paksha": "krishna",
            "pradosha_mode": "recurring",
            "active": "on",
        },
    ):
        assert client.post("/devotees/new", data=payload, follow_redirects=False).status_code == 303

    # Verify /admin/panchanga-dates lists 2026 occurrences including Previous & Next options
    page_html = client.get("/admin/panchanga-dates?year=2026").text
    assert "Yearly Observance Date Confirmation" in page_html
    assert "Previous Day: 2026-11-26" in page_html
    assert "Calculated: 2026-11-27" in page_html
    assert "Next Day: 2026-11-28" in page_html

    # Validate published dates (Nov 2026 Sankashta shifted to Next Day 2026-11-28)
    val_res = client.post(
        "/admin/panchanga-dates/validate",
        data={
            "year": "2026",
            "validate_obs_type": "sankashta_chaturthi",
            "published_dates_text": "2026-11-28",
        },
    )
    assert val_res.status_code == 200
    assert "Next Day (+1 day)" in val_res.text
    assert "2026-11-27" in val_res.text

    # Confirm Nov 2026 Sankashta -> shifted to Next Day 2026-11-28 per alternate Nirnaya Paddhati
    res_conf_sk = client.post(
        "/admin/panchanga-dates/confirm",
        data={
            "observance_type": "sankashta_chaturthi",
            "year": "2026",
            "month": "11",
            "occurrence_key": "1",
            "computed_date": "2026-11-27",
            "confirmed_date": "2026-11-28",
            "note": "Published Ontikoppal / Sringeri Nirnaya",
            "action": "confirm",
        },
        follow_redirects=False,
    )
    assert res_conf_sk.status_code == 303

    # Shift Satyanarayana Purnima (Nov 24 -> Previous Day 2026-11-23) and Krishna Pradosha (Nov 6 -> 2026-11-05)
    assert client.post(
        "/admin/panchanga-dates/confirm",
        data={
            "observance_type": "satyanarayana_purnima",
            "year": "2026",
            "month": "11",
            "occurrence_key": "1",
            "computed_date": "2026-11-24",
            "confirmed_date": "2026-11-23",
            "note": "Parashara Pournami Nirnaya",
            "action": "confirm",
        },
        follow_redirects=False,
    ).status_code == 303

    assert client.post(
        "/admin/panchanga-dates/confirm",
        data={
            "observance_type": "pradosha_pooja",
            "year": "2026",
            "month": "11",
            "occurrence_key": "1",
            "computed_date": "2026-11-06",
            "confirmed_date": "2026-11-05",
            "note": "Pradosha Previous Day Nirnaya",
            "action": "confirm",
        },
        follow_redirects=False,
    ).status_code == 303

    # Monthly Report (/reports?year=2026&month=11) now reflects all confirmed dates automatically
    rep_nov = client.get("/reports?year=2026&month=11").text
    assert "2026-11-28" in rep_nov
    assert "Published Ontikoppal / Sringeri Nirnaya" in rep_nov
    assert "2026-11-23" in rep_nov
    assert "Parashara Pournami Nirnaya" in rep_nov
    assert "2026-11-05" in rep_nov
    assert "Pradosha Previous Day Nirnaya" in rep_nov

    # Preview API also reflects confirmed Sankashta date
    prev_sk = client.get(
        "/api/preview-rule?year=2026&calendar_type=sankashta_chaturthi&frequency=monthly&month_scope=all"
    ).json()
    nov_occ = next(o for o in prev_sk["occurrences"] if o["month"] == 11)
    assert nov_occ["date"] == "2026-11-28"

    # Backup export/restore includes observance_overrides
    exp = client.post("/admin/backup/export", data={"backup_passphrase": "vault"})
    assert exp.status_code == 200
    assert client.post(
        "/admin/panchanga-dates/confirm",
        data={
            "observance_type": "sankashta_chaturthi",
            "year": "2026",
            "month": "11",
            "occurrence_key": "1",
            "computed_date": "2026-11-27",
            "confirmed_date": "2026-11-27",
            "action": "clear",
        },
        follow_redirects=False,
    ).status_code == 303
    assert "2026-11-27" in client.get("/reports?year=2026&month=11").text

    imp = client.post(
        "/admin/backup/import",
        files={"backup_file": ("b.tvpbak", exp.content, "application/octet-stream")},
        data={"backup_passphrase": "vault"},
        follow_redirects=False,
    )
    assert imp.status_code == 303
    assert "2026-11-28" in client.get("/reports?year=2026&month=11").text

    # Verify Sankashta report header dynamically reflects confirmed date's moonrise/weekday & next month
    from app.panchanga import TempleLocation, get_month_days
    from datetime import date as _date

    loc = TempleLocation(
        city="Mysuru",
        latitude=12.2958,
        longitude=76.6394,
        elevation=760.0,
        timezone="Asia/Kolkata",
        ayanamsa="lahiri",
        solar_rule="sunset",
    )
    _, nov_days = get_month_days(2026, 11, loc)
    nov27 = next(d for d in nov_days if d.gregorian_date == _date(2026, 11, 27))
    nov28 = next(d for d in nov_days if d.gregorian_date == _date(2026, 11, 28))
    _, dec_days = get_month_days(2026, 12, loc)
    dec26 = next(d for d in dec_days if d.gregorian_date == _date(2026, 12, 26))
    dec27 = next(d for d in dec_days if d.gregorian_date == _date(2026, 12, 27))

    # With Nov 28 confirmed (+1 day), Sankashta header shows Nov 28, Saturday, and Nov 28's moonrise,
    # and Next month's default calculated date is Dec 26 (Margashira, Saturday, Moonrise 20:42)
    sk_rep_conf = client.get("/reports?year=2026&month=11&pooja_category=sankashta_chaturthi").text
    assert 'id="sankashta-report-header"' in sk_rep_conf
    assert "Parabhava" in sk_rep_conf
    assert "Kartika" in sk_rep_conf
    assert "2026-11-28" in sk_rep_conf
    assert "Saturday" in sk_rep_conf
    assert (nov28.moonrise_ist or "") in sk_rep_conf
    assert "2026-12-26" in sk_rep_conf
    assert "Margashira" in sk_rep_conf
    assert (dec26.moonrise_ist or "") in sk_rep_conf

    # Confirm Dec Sankashta as 2026-12-27 (Next Day) -> Next Sankashta in Nov header updates to Dec 27 (Sunday) & Dec 27 moonrise
    assert client.post(
        "/admin/panchanga-dates/confirm",
        data={
            "observance_type": "sankashta_chaturthi",
            "year": "2026",
            "month": "12",
            "occurrence_key": "1",
            "computed_date": "2026-12-26",
            "confirmed_date": "2026-12-27",
            "note": "Dec Next Day Nirnaya",
            "action": "confirm",
        },
        follow_redirects=False,
    ).status_code == 303

    sk_rep_conf2 = client.get("/reports?year=2026&month=11&pooja_category=sankashta_chaturthi").text
    assert "2026-12-27" in sk_rep_conf2
    assert "Sunday" in sk_rep_conf2
    assert (dec27.moonrise_ist or "") in sk_rep_conf2

    # Clear Nov confirmation -> reverts back to default calculated Nov 27 (Friday) and Nov 27's moonrise
    assert client.post(
        "/admin/panchanga-dates/confirm",
        data={
            "observance_type": "sankashta_chaturthi",
            "year": "2026",
            "month": "11",
            "occurrence_key": "1",
            "computed_date": "2026-11-27",
            "confirmed_date": "2026-11-27",
            "action": "clear",
        },
        follow_redirects=False,
    ).status_code == 303

    sk_rep_calc = client.get("/reports?year=2026&month=11&pooja_category=sankashta_chaturthi").text
    assert "2026-11-27" in sk_rep_calc
    assert "Friday" in sk_rep_calc
    assert (nov27.moonrise_ist or "") in sk_rep_calc

    # Switch to Kannada -> Sankashta header labels and Samvatsara/Month/Weekday render in Kannada
    client.get("/set-lang/kn?next=/", follow_redirects=False)
    sk_rep_kn = client.get("/reports?year=2026&month=11&pooja_category=sankashta_chaturthi").text
    assert "ಸಂವತ್ಸರ" in sk_rep_kn
    assert "ಪರಾಭವ" in sk_rep_kn
    assert "ಚಾಂದ್ರಮಾನ ಮಾಸ (ಅಮಾವಾಸ್ಯಾಂತ)" in sk_rep_kn
    assert "ಚಂದ್ರೋದಯ" in sk_rep_kn
    assert "ಮುಂದಿನ ಚಾಂದ್ರಮಾನ ಮಾಸದ ಸಂಕಷ್ಟಹರ ಚತುರ್ಥಿ" in sk_rep_kn


def test_sankashta_report_include_expired_and_extend_seva(tmp_path: Path) -> None:
    from app.models import build_seva_extension_update

    client = _make_test_client(tmp_path)
    assert client.post(
        "/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    ).status_code == 303

    # 1. Active Sankashta devotee (valid through Dec 2027)
    r1 = client.post(
        "/devotees/new",
        data={
            "name": "Active Sankashta Devotee",
            "gotra": "Bharadwaja",
            "janma_nakshatra": "Rohini",
            "phone": "9900000001",
            "pooja_category": "masika",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
            "receipt_number": "SK-ACT-101",
            "seva_start_date": "2026-01-01",
            "seva_duration_months": "24",
            "seva_end_date": "2027-12-31",
            "active": "true",
        },
        follow_redirects=False,
    )
    assert r1.status_code == 303

    # 2. Expired Sankashta devotee (active=True, ended 2026-11-30)
    r2 = client.post(
        "/devotees/new",
        data={
            "name": "Expired Sankashta Devotee",
            "gotra": "Kashyapa",
            "janma_nakshatra": "Ashwini",
            "phone": "9900000002",
            "pooja_category": "masika",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
            "receipt_number": "SK-EXP-102",
            "seva_start_date": "2025-12-01",
            "seva_duration_months": "12",
            "seva_end_date": "2026-11-30",
            "active": "true",
        },
        follow_redirects=False,
    )
    assert r2.status_code == 303

    # 3. Expired + paused Sankashta devotee (ended 2026-10-31, active=False)
    r3 = client.post(
        "/devotees/new",
        data={
            "name": "Expired Inactive Sankashta",
            "gotra": "Vasishta",
            "janma_nakshatra": "Pushya",
            "phone": "9900000003",
            "pooja_category": "masika",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
            "receipt_number": "SK-EXP-103",
            "seva_start_date": "2025-11-01",
            "seva_duration_months": "12",
            "seva_end_date": "2026-10-31",
            "active": "false",
        },
        follow_redirects=False,
    )
    assert r3.status_code == 303

    # 4. Intentionally paused ongoing devotee (no seva_end_date) -> must NOT appear in expired section
    r4 = client.post(
        "/devotees/new",
        data={
            "name": "Paused Ongoing Sankashta",
            "gotra": "Atri",
            "janma_nakshatra": "Swati",
            "pooja_category": "shashvata",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
            "active": "false",
        },
        follow_redirects=False,
    )
    assert r4.status_code == 303

    # Default Dec 2026 Sankashta report excludes expired devotees
    rep_default = client.get("/reports?year=2026&month=12&pooja_category=sankashta_chaturthi").text
    assert "Active Sankashta Devotee" in rep_default
    assert "Expired Sankashta Devotee" not in rep_default
    assert "Expired Inactive Sankashta" not in rep_default
    assert "Paused Ongoing Sankashta" not in rep_default
    assert 'id="expired-seva-section"' not in rep_default

    # With include_expired=true -> active stays in main table, expired appear in dedicated section
    rep_with_exp = client.get(
        "/reports?year=2026&month=12&pooja_category=sankashta_chaturthi&include_expired=true"
    ).text
    assert "Active Sankashta Devotee" in rep_with_exp
    assert 'id="expired-seva-section"' in rep_with_exp
    assert "Expired Sankashta Devotee" in rep_with_exp
    assert "SK-EXP-102" in rep_with_exp
    assert "2026-11-30" in rep_with_exp
    assert "Expired Inactive Sankashta" in rep_with_exp
    assert "SK-EXP-103" in rep_with_exp
    assert "Paused Ongoing Sankashta" not in rep_with_exp

    # CSV export includes Seva Devotees Pending Renewal/ Extension section when include_expired=true
    csv_resp = client.get(
        "/reports/export.csv?year=2026&month=12&pooja_category=sankashta_chaturthi&include_expired=true"
    )
    assert csv_resp.status_code == 200
    assert "Active Sankashta Devotee" in csv_resp.text
    assert "Seva Devotees Pending Renewal/ Extension" in csv_resp.text
    assert "Expired Sankashta Devotee" in csv_resp.text
    assert "2026-11-30" in csv_resp.text

    # Email includes Seva Devotees Pending Renewal/ Extension when include_expired=true
    sent_msgs = []
    client.app.state.email_sender = lambda msg, _cfg: sent_msgs.append(msg)
    email_resp = client.post(
        "/reports/email",
        data={
            "year": "2026",
            "month": "12",
            "pooja_category": "sankashta_chaturthi",
            "include_expired": "true",
            "to_emails": "priest@temple.org",
            "attach_csv": "true",
        },
        follow_redirects=False,
    )
    assert email_resp.status_code == 303
    assert len(sent_msgs) == 1
    plain_part = sent_msgs[0].get_body(preferencelist=("plain",))
    html_part = sent_msgs[0].get_body(preferencelist=("html",))
    assert plain_part is not None and "Seva Devotees Pending Renewal/ Extension" in plain_part.get_content()
    assert html_part is not None and "Seva Devotees Pending Renewal/ Extension" in html_part.get_content()
    assert "Expired Sankashta Devotee" in html_part.get_content()

    # Find IDs of the two expired devotees
    devs = client.app.state.db.list_devotees(active_only=False)
    exp_dev = next(d for d in devs if d["name"] == "Expired Sankashta Devotee")
    exp_inact = next(d for d in devs if d["name"] == "Expired Inactive Sankashta")

    # Reject extending to an earlier/equal date
    bad_ext = client.post(
        "/reports/extend-seva",
        data={
            "devotee_id": exp_dev["id"],
            "year": "2026",
            "month": "12",
            "pooja_category": "sankashta_chaturthi",
            "include_expired": "true",
            "extend_start_date": "2025-12-01",
            "extend_months": "12",
            "new_seva_end_date": "2026-11-30",
        },
    )
    assert bad_ext.status_code == 400
    assert "must be after the previous Seva End Date" in bad_ext.text

    # Valid extension by 12 months + new receipt preserves original seva_start_date and updates end date
    ok_ext = client.post(
        "/reports/extend-seva",
        data={
            "devotee_id": exp_dev["id"],
            "year": "2026",
            "month": "12",
            "pooja_category": "sankashta_chaturthi",
            "include_expired": "true",
            "extend_start_date": "2026-12-01",
            "extend_months": "12",
            "receipt_number": "SK-REN-2026",
        },
        follow_redirects=False,
    )
    assert ok_ext.status_code == 303
    assert "msg=extended" in ok_ext.headers["location"]

    updated_dev = client.app.state.db.get_devotee(exp_dev["id"])
    assert updated_dev["seva_start_date"] == "2025-12-01"
    assert updated_dev["seva_end_date"] == "2027-11-30"
    assert updated_dev["receipt_number"] == "SK-REN-2026"
    assert updated_dev["active"] is True

    # Also test editing via [Edit] with next=/reports?... redirects back to report cleanly
    edit_redir = client.post(
        f"/devotees/{exp_inact['id']}/edit",
        data={
            "_return_to": "/reports?year=2026&month=12&pooja_category=sankashta_chaturthi&include_expired=true",
            "nav_action": "save",
            "name": "Expired Inactive Sankashta",
            "gotra": "Vasishta",
            "janma_nakshatra": "Pushya",
            "phone": "9900000003",
            "preferred_language": "kn",
            "pooja_category": "masika",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
            "receipt_number": "SK-REN-2027",
            "seva_start_date": "2025-11-01",
            "seva_duration_months": "18",
            "seva_end_date": "2027-04-30",
            "active": "true",
        },
        follow_redirects=False,
    )
    assert edit_redir.status_code == 303
    assert edit_redir.headers["location"] == "/reports?year=2026&month=12&pooja_category=sankashta_chaturthi&include_expired=true"

    # Now both extended devotees appear in active table and no expired rows remain
    rep_after = client.get(
        "/reports?year=2026&month=12&pooja_category=sankashta_chaturthi&include_expired=true"
    ).text
    assert "SK-REN-2026" in rep_after
    assert "SK-REN-2027" in rep_after
    assert "No seva devotees with pending renewal found for this month." in rep_after

    # Unit check build_seva_extension_update with explicit new_seva_end_date
    ext_fields = build_seva_extension_update(
        {"seva_start_date": "2025-01-01", "seva_end_date": "2025-12-31"},
        new_seva_end_date="2026-12-31",
        receipt_number="",
    )
    assert ext_fields["seva_start_date"] == "2025-01-01"
    assert ext_fields["seva_end_date"] == "2026-12-31"
    assert ext_fields["active"] is True
    assert "receipt_number" not in ext_fields


def test_satyanarayana_report_include_expired_and_extend_seva(tmp_path: Path) -> None:
    client = _make_test_client(tmp_path)
    assert client.post(
        "/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    ).status_code == 303

    # Active Satyanarayana (Pournami) devotee
    assert client.post(
        "/devotees/new",
        data={
            "name": "Active Satyanarayana Devotee",
            "gotra": "Gautama",
            "janma_nakshatra": "Shravana",
            "phone": "9900000101",
            "pooja_category": "masika",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
            "receipt_number": "SN-ACT-201",
            "seva_start_date": "2026-01-01",
            "seva_duration_months": "24",
            "seva_end_date": "2027-12-31",
            "active": "true",
        },
        follow_redirects=False,
    ).status_code == 303

    # Satyanarayana devotee Pending Renewal (ended 2026-11-30)
    assert client.post(
        "/devotees/new",
        data={
            "name": "Satyanarayana Devotee Pending Renewal",
            "gotra": "Jamadagni",
            "janma_nakshatra": "Hasta",
            "phone": "9900000102",
            "pooja_category": "masika",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
            "receipt_number": "SN-EXP-202",
            "seva_start_date": "2025-12-01",
            "seva_duration_months": "12",
            "seva_end_date": "2026-11-30",
            "active": "true",
        },
        follow_redirects=False,
    ).status_code == 303

    # Intentionally paused ongoing Satyanarayana devotee (no end date) -> excluded
    assert client.post(
        "/devotees/new",
        data={
            "name": "Paused Ongoing Satyanarayana",
            "gotra": "Atri",
            "janma_nakshatra": "Swati",
            "pooja_category": "shashvata",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
            "active": "false",
        },
        follow_redirects=False,
    ).status_code == 303

    # Default Dec 2026 Satyanarayana report omits expired devotee
    rep_default = client.get("/reports?year=2026&month=12&pooja_category=satyanarayana_purnima").text
    assert "Active Satyanarayana Devotee" in rep_default
    assert "Satyanarayana Devotee Pending Renewal" not in rep_default
    assert "Paused Ongoing Satyanarayana" not in rep_default
    assert 'id="expired-seva-section"' not in rep_default
    assert 'id="grp_include_expired" class="' in rep_default

    # With include_expired=true via pooja_category -> shows active + expired section
    rep_exp = client.get(
        "/reports?year=2026&month=12&pooja_category=satyanarayana_purnima&include_expired=true"
    ).text
    assert "Active Satyanarayana Devotee" in rep_exp
    assert 'id="expired-seva-section"' in rep_exp
    assert "Seva Devotees Pending Renewal/ Extension" in rep_exp
    assert "SN-EXP-202" in rep_exp
    assert "2026-11-30" in rep_exp
    assert "Paused Ongoing Satyanarayana" not in rep_exp

    # Also works via calendar_type=satyanarayana_purnima
    rep_cal_exp = client.get(
        "/reports?year=2026&month=12&calendar_type=satyanarayana_purnima&include_expired=true"
    ).text
    assert "Seva Devotees Pending Renewal/ Extension" in rep_cal_exp

    # CSV export includes Seva Devotees Pending Renewal/ Extension for Satyanarayana Pooja
    csv_resp = client.get(
        "/reports/export.csv?year=2026&month=12&pooja_category=satyanarayana_purnima&include_expired=true"
    )
    assert csv_resp.status_code == 200
    assert "Active Satyanarayana Devotee" in csv_resp.text
    assert "Seva Devotees Pending Renewal/ Extension" in csv_resp.text
    assert "Satyanarayana Devotee Pending Renewal" in csv_resp.text

    # Email includes Seva Devotees Pending Renewal/ Extension for Satyanarayana Pooja
    sent_msgs = []
    client.app.state.email_sender = lambda msg, _cfg: sent_msgs.append(msg)
    email_resp = client.post(
        "/reports/email",
        data={
            "year": "2026",
            "month": "12",
            "pooja_category": "satyanarayana_purnima",
            "include_expired": "true",
            "to_emails": "priest@temple.org",
            "attach_csv": "true",
        },
        follow_redirects=False,
    )
    assert email_resp.status_code == 303
    assert len(sent_msgs) == 1
    html_part = sent_msgs[0].get_body(preferencelist=("html",))
    assert html_part is not None and "Seva Devotees Pending Renewal/ Extension" in html_part.get_content()
    assert "Satyanarayana Devotee Pending Renewal" in html_part.get_content()

    # Extend Satyanarayana Devotee Pending Renewal via /reports/extend-seva
    devs = client.app.state.db.list_devotees(active_only=False)
    exp_sn = next(d for d in devs if d["name"] == "Satyanarayana Devotee Pending Renewal")
    ok_ext = client.post(
        "/reports/extend-seva",
        data={
            "devotee_id": exp_sn["id"],
            "year": "2026",
            "month": "12",
            "pooja_category": "satyanarayana_purnima",
            "include_expired": "true",
            "extend_start_date": "2026-12-01",
            "extend_months": "12",
            "receipt_number": "SN-REN-2026",
        },
        follow_redirects=False,
    )
    assert ok_ext.status_code == 303
    assert "msg=extended" in ok_ext.headers["location"]

    updated_sn = client.app.state.db.get_devotee(exp_sn["id"])
    assert updated_sn["seva_start_date"] == "2025-12-01"
    assert updated_sn["seva_end_date"] == "2027-11-30"
    assert updated_sn["receipt_number"] == "SN-REN-2026"

    rep_after = client.get(
        "/reports?year=2026&month=12&pooja_category=satyanarayana_purnima&include_expired=true"
    ).text
    assert "SN-REN-2026" in rep_after
    assert "No seva devotees with pending renewal found for this month." in rep_after
