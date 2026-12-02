"""Tests for admin calendar/festival management and encrypted DB + settings backup/restore."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.db import DatabaseManager
from app.i18n import CALENDAR_TYPES
from app.main import create_app


def _make_app_and_client(tmp_path: Path, mock_filename: str = "test_db.json") -> tuple[DatabaseManager, TestClient]:
    cfg = AppConfig(
        app_name="Test Temple App",
        secret_key="test-secret-key-admin-manage",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / mock_filename,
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
    return db, TestClient(app)


def _login_admin(client: TestClient) -> None:
    res = client.post(
        "/login",
        data={"username": "admin", "password": "secret123", "next": "/"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_admin_manage_routes_require_auth(tmp_path: Path) -> None:
    _, client = _make_app_and_client(tmp_path)

    for path in ["/admin/manage"]:
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303
        assert "/login" in r.headers["location"]

    for path, data in [
        ("/admin/calendars", {"enabled_calendars": ["lunar_tithi"]}),
        ("/admin/festivals/add", {"label": "Test", "rule_type": "gregorian_date"}),
        ("/admin/festivals/toggle", {"festival_key": "chandramaana_yugadi", "action": "disable"}),
        ("/admin/backup/export", {"backup_passphrase": ""}),
    ]:
        r = client.post(path, data=data, follow_redirects=False)
        assert r.status_code == 303
        assert "/login" in r.headers["location"]

    r_imp = client.post(
        "/admin/backup/import",
        files={"backup_file": ("backup.tvpbak", b"dummy", "application/octet-stream")},
        data={"backup_passphrase": ""},
        follow_redirects=False,
    )
    assert r_imp.status_code == 303
    assert "/login" in r_imp.headers["location"]


def test_enable_disable_calendars_workflow(tmp_path: Path) -> None:
    db, client = _make_app_and_client(tmp_path)
    _login_admin(client)

    # Create an existing Gregorian devotee while Gregorian calendar is enabled.
    res_create = client.post(
        "/devotees/new",
        data={
            "name": "Existing Gregorian Devotee",
            "phone": "9900112233",
            "pooja_name": "Special Archana",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "15",
            "active": "on",
        },
        follow_redirects=False,
    )
    assert res_create.status_code == 303
    created_dev = db.list_devotees()[0]
    dev_id = created_dev["id"]

    # Reject disabling all calendars.
    res_none = client.post(
        "/admin/calendars",
        data={},
        follow_redirects=False,
    )
    assert res_none.status_code == 400
    assert "At least one calendar" in res_none.text

    # Disable gregorian_date and solar_date calendars.
    keep_cals = [k for k, _ in CALENDAR_TYPES if k not in {"gregorian_date", "solar_date"}]
    res_save = client.post(
        "/admin/calendars",
        data={"enabled_calendars": keep_cals},
        follow_redirects=False,
    )
    assert res_save.status_code == 303
    assert "msg=calendars_saved" in res_save.headers["location"]

    # New registration form excludes disabled calendars.
    form_html = client.get("/devotees/new").text
    assert 'value="gregorian_date"' not in form_html
    assert 'value="solar_date"' not in form_html
    assert 'value="lunar_tithi"' in form_html

    # Submitting a new devotee with disabled calendar fails validation.
    res_blocked = client.post(
        "/devotees/new",
        data={
            "name": "Blocked Devotee",
            "phone": "9900112244",
            "pooja_name": "Archana",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "20",
        },
    )
    assert res_blocked.status_code == 400
    assert "disabled" in res_blocked.text.lower()

    # Editing existing devotee keeps their previously assigned disabled calendar marked (Disabled).
    edit_html = client.get(f"/devotees/{dev_id}/edit").text
    assert 'value="gregorian_date"' in edit_html
    assert "(Disabled)" in edit_html

    res_edit_ok = client.post(
        f"/devotees/{dev_id}/edit",
        data={
            "name": "Existing Gregorian Devotee Updated",
            "phone": "9900112233",
            "pooja_name": "Special Archana",
            "calendar_type": "gregorian_date",
            "frequency": "yearly",
            "gregorian_month": "12",
            "gregorian_day": "15",
            "active": "on",
        },
        follow_redirects=False,
    )
    assert res_edit_ok.status_code == 303
    assert db.get_devotee(dev_id)["name"] == "Existing Gregorian Devotee Updated"

    # Re-enable all calendars.
    res_restore = client.post(
        "/admin/calendars",
        data={"enabled_calendars": [k for k, _ in CALENDAR_TYPES]},
        follow_redirects=False,
    )
    assert res_restore.status_code == 303
    assert 'value="gregorian_date"' in client.get("/devotees/new").text


def test_add_custom_festival_and_remove_keeps_disabled_state(tmp_path: Path) -> None:
    _, client = _make_app_and_client(tmp_path)
    _login_admin(client)

    # Add a custom Gregorian festival & a custom Lunar Tithi festival.
    res_add1 = client.post(
        "/admin/festivals/add",
        data={
            "label": "Annual Temple Anniversary",
            "rule_type": "gregorian_date",
            "gregorian_month": "12",
            "gregorian_day": "25",
            "kala": "udaya",
        },
        follow_redirects=False,
    )
    assert res_add1.status_code == 303
    assert "msg=festival_added" in res_add1.headers["location"]

    res_add2 = client.post(
        "/admin/festivals/add",
        data={
            "label": "Kartika Ekadashi Utsava",
            "rule_type": "lunar_tithi",
            "lunar_month": "8",
            "paksha": "shukla",
            "tithi": "11",
            "kala": "udaya",
        },
        follow_redirects=False,
    )
    assert res_add2.status_code == 303

    # Verify active listing on admin manage, Panchanga explorer, and preview API.
    manage_html = client.get("/admin/manage").text
    assert "Annual Temple Anniversary" in manage_html
    assert "Kartika Ekadashi Utsava" in manage_html

    panchanga_html = client.get("/panchanga?year=2026&month=12").text
    assert "Annual Temple Anniversary" in panchanga_html

    prev = client.get(
        "/api/preview-rule",
        params={
            "year": 2026,
            "calendar_type": "festival",
            "festival_key": "custom_annual_temple_anniversary",
        },
    ).json()
    assert [o["date"] for o in prev["occurrences"]] == ["2026-12-25"]

    prev_ek = client.get(
        "/api/preview-rule",
        params={
            "year": 2026,
            "calendar_type": "festival",
            "festival_key": "custom_kartika_ekadashi_utsava",
        },
    ).json()
    assert len(prev_ek["occurrences"]) == 1

    # Remove/disable both a built-in festival and custom festival -> kept in disabled state!
    for fkey in ("chandramaana_yugadi", "custom_annual_temple_anniversary"):
        r_dis = client.post(
            "/admin/festivals/toggle",
            data={"festival_key": fkey, "action": "disable"},
            follow_redirects=False,
        )
        assert r_dis.status_code == 303
        assert "msg=festival_disabled" in r_dis.headers["location"]

    manage_after_disable = client.get("/admin/manage").text
    # Still visible under Disabled Festivals (not permanently purged), with Restore button.
    assert "Annual Temple Anniversary" in manage_after_disable
    assert "Disabled Festivals" in manage_after_disable
    assert 'value="enable"' in manage_after_disable

    # Excluded from Panchanga explorer & devotee registration & preview API while disabled.
    assert "Annual Temple Anniversary" not in client.get("/panchanga?year=2026&month=12").text
    assert 'value="custom_annual_temple_anniversary"' not in client.get("/devotees/new").text

    prev_disabled = client.get(
        "/api/preview-rule",
        params={
            "year": 2026,
            "calendar_type": "festival",
            "festival_key": "custom_annual_temple_anniversary",
        },
    ).json()
    assert prev_disabled["occurrences"] == []

    res_blocked = client.post(
        "/devotees/new",
        data={
            "name": "Disabled Festival Devotee",
            "phone": "9988776655",
            "pooja_name": "Utsava Pooja",
            "calendar_type": "festival",
            "festival_key": "custom_annual_temple_anniversary",
        },
    )
    assert res_blocked.status_code == 400
    assert "disabled" in res_blocked.text.lower()

    # Restore disabled festival -> works everywhere again.
    r_en = client.post(
        "/admin/festivals/toggle",
        data={"festival_key": "custom_annual_temple_anniversary", "action": "enable"},
        follow_redirects=False,
    )
    assert r_en.status_code == 303
    assert "msg=festival_enabled" in r_en.headers["location"]
    assert "Annual Temple Anniversary" in client.get("/panchanga?year=2026&month=12").text


def test_encrypted_backup_export_and_import_roundtrip(tmp_path: Path) -> None:
    db, client = _make_app_and_client(tmp_path)
    _login_admin(client)

    # Populate devotees, override, calendar config, custom festival, and disabled festival.
    client.post(
        "/devotees/new",
        data={
            "name": "Raghavendra Bhat Confidential",
            "phone": "9845098450",
            "gotra": "Bharadwaja",
            "pooja_name": "Shashvata Rudrabhisheka",
            "calendar_type": "lunar_tithi",
            "frequency": "yearly",
            "lunar_month": "1",
            "paksha": "shukla",
            "tithi": "9",
            "adhika_preference": "nija",
            "active": "on",
        },
        follow_redirects=False,
    )
    orig_dev = db.list_devotees()[0]
    db.set_date_override(
        orig_dev["id"],
        2026,
        4,
        "1",
        "2026-04-02",
        resolved_by="admin",
        note="Manual Panchanga Confirmation",
    )
    keep_cals = [k for k, _ in CALENDAR_TYPES if k != "gregorian_date"]
    client.post("/admin/calendars", data={"enabled_calendars": keep_cals}, follow_redirects=False)
    client.post(
        "/admin/festivals/add",
        data={
            "label": "Custom Backup Utsava",
            "rule_type": "gregorian_date",
            "gregorian_month": "11",
            "gregorian_day": "28",
            "kala": "udaya",
        },
        follow_redirects=False,
    )
    r_dis = client.post(
        "/admin/festivals/toggle",
        data={"festival_key": "chandramaana_yugadi", "action": "disable"},
        follow_redirects=False,
    )
    assert r_dis.status_code == 303

    # 1) Export encrypted backup with explicit passphrase.
    passphrase = "TempleVault#2026"
    exp_res = client.post(
        "/admin/backup/export",
        data={"backup_passphrase": passphrase},
    )
    assert exp_res.status_code == 200
    assert ".tvpbak" in exp_res.headers.get("content-disposition", "")
    enc_bytes = exp_res.content
    assert len(enc_bytes) > 64
    # Ciphertext must NOT leak plaintext strings.
    assert b"Raghavendra Bhat Confidential" not in enc_bytes
    assert b"Custom Backup Utsava" not in enc_bytes
    assert b"Bharadwaja" not in enc_bytes

    # 2) Export encrypted backup with empty passphrase (uses app secret key).
    exp_default_res = client.post(
        "/admin/backup/export",
        data={"backup_passphrase": ""},
    )
    assert exp_default_res.status_code == 200
    enc_default_bytes = exp_default_res.content
    assert b"Raghavendra Bhat Confidential" not in enc_default_bytes

    # Mutate live DB completely to verify restore recovers everything.
    db.delete_devotee(orig_dev["id"])
    db.create_devotee({
        "name": "Temporary Devotee",
        "phone": "1111111111",
        "pooja_name": "Temp",
        "schedule": {"calendar_type": "gregorian_date", "frequency": "yearly", "gregorian_month": 1, "gregorian_day": 1},
    })
    db.update_settings({
        "disabled_calendars": [],
        "disabled_festivals": [],
        "custom_festivals": [],
    })

    # 3) Wrong passphrase must fail without overwriting current DB.
    bad_pass_res = client.post(
        "/admin/backup/import",
        files={"backup_file": ("backup.tvpbak", enc_bytes, "application/octet-stream")},
        data={"backup_passphrase": "WrongPassword"},
    )
    assert bad_pass_res.status_code == 400
    assert "Backup restore failed" in bad_pass_res.text
    assert [d["name"] for d in db.list_devotees()] == ["Temporary Devotee"]

    # 4) Tampered ciphertext must fail HMAC verification without overwriting current DB.
    tampered = bytearray(enc_bytes)
    tampered[-10] ^= 0xFF
    tampered_res = client.post(
        "/admin/backup/import",
        files={"backup_file": ("backup.tvpbak", bytes(tampered), "application/octet-stream")},
        data={"backup_passphrase": passphrase},
    )
    assert tampered_res.status_code == 400
    assert [d["name"] for d in db.list_devotees()] == ["Temporary Devotee"]

    # 5) Valid passphrase decrypts and restores full DB + settings.
    imp_res = client.post(
        "/admin/backup/import",
        files={"backup_file": ("backup.tvpbak", enc_bytes, "application/octet-stream")},
        data={"backup_passphrase": passphrase},
        follow_redirects=False,
    )
    assert imp_res.status_code == 303
    assert "msg=backup_restored" in imp_res.headers["location"]

    restored_devs = db.list_devotees()
    assert len(restored_devs) == 1
    assert restored_devs[0]["name"] == "Raghavendra Bhat Confidential"
    restored_ovr = db.get_overrides_for_month(2026, 4).get((orig_dev["id"], "1"))
    assert restored_ovr is not None
    assert restored_ovr["selected_date"] == "2026-04-02"

    restored_settings = db.get_settings()
    assert "gregorian_date" in restored_settings["disabled_calendars"]
    assert "chandramaana_yugadi" in restored_settings["disabled_festivals"]
    assert any(cf["label"] == "Custom Backup Utsava" for cf in restored_settings["custom_festivals"])

    # 6) Verify default-key backup (empty passphrase) also restores cleanly.
    db.delete_devotee(orig_dev["id"])
    imp_default_res = client.post(
        "/admin/backup/import",
        files={"backup_file": ("backup_default.tvpbak", enc_default_bytes, "application/octet-stream")},
        data={"backup_passphrase": ""},
        follow_redirects=False,
    )
    assert imp_default_res.status_code == 303
    assert len(db.list_devotees()) == 1
