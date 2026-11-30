"""Tests for SMTP email configuration, encrypted password storage, test email, and monthly report emailing."""

from __future__ import annotations

import json
from email.message import EmailMessage
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.config import AppConfig
from app.db import DatabaseManager
from app.email_service import EmailSettings, parse_recipients
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg = AppConfig(
        app_name="Test Email App",
        secret_key="test-email-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_email_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "email_db.json",
        default_admin_username="admin",
        default_admin_password="secret123",
        default_temple_name="Sri Temple Trust",
        default_temple_name_kn="",
        default_temple_name_sa="",
        default_organization_type="trust",
        default_organization_name="",
        default_temple_address="Mysuru Road",
        default_temple_phone="+91 821 2400100",
        default_temple_email="office@temple.org",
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


def test_parse_recipients_validation() -> None:
    assert parse_recipients("a@temple.org; b@temple.org, A@temple.org") == [
        "a@temple.org",
        "b@temple.org",
    ]
    with pytest.raises(ValueError):
        parse_recipients("not-an-email")
    with pytest.raises(ValueError):
        parse_recipients("evil@example.com\r\nBcc: victim@example.com")
    with pytest.raises(ValueError):
        parse_recipients("   ")


def test_smtp_settings_test_email_and_monthly_report_email(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    app = client.app

    # Auth required for /reports/email and /settings/email
    assert client.post("/reports/email", data={"year": "2026", "month": "11", "to_emails": "a@b.com"}, follow_redirects=False).status_code == 303

    assert client.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303

    # Register a Kannada devotee with Satyanarayana Purnima + Receipt #
    assert client.post(
        "/devotees/new",
        data={
            "name": "ಶ್ರೀ ರಾಘವೇಂದ್ರ",
            "gotra": "ಭಾರದ್ವಾಜ",
            "phone": "9845011223",
            "preferred_language": "kn",
            "pooja_category": "masika",
            "pooja_name": "Satyanarayana Pooja",
            "receipt_number": "RCPT-2026-888",
            "active": "true",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
        },
        follow_redirects=False,
    ).status_code == 303

    # Configure SMTP settings via /settings/email
    save_smtp = client.post(
        "/settings/email",
        data={
            "smtp_enabled": "true",
            "smtp_host": "smtp.zoho.in",
            "smtp_port": "587",
            "smtp_security": "starttls",
            "smtp_username": "office@temple.org",
            "smtp_password": "app-secret-password-99",
            "smtp_from_email": "office@temple.org",
            "smtp_from_name": "Sri Temple Office",
            "default_report_recipients": "priest@temple.org, trustee@temple.org",
        },
        follow_redirects=False,
    )
    assert save_smtp.status_code == 303
    assert "email_saved" in save_smtp.headers["location"]

    # SMTP password must be encrypted at rest in DB
    raw_settings = app.state.db.get_settings()
    assert raw_settings["smtp_password_enc"].startswith("enc:v1$")
    assert "app-secret-password-99" not in json.dumps(raw_settings, default=str)

    # Capture sent emails via app.state.email_sender
    sent_messages: list[tuple[EmailMessage, EmailSettings]] = []

    def fake_sender(msg: EmailMessage, cfg_obj: EmailSettings) -> None:
        if not cfg_obj.is_ready:
            raise ValueError("SMTP not ready")
        sent_messages.append((msg, cfg_obj))

    app.state.email_sender = fake_sender

    # 1. Send test email
    test_resp = client.post(
        "/settings/email/test",
        data={"test_recipient": "priest@temple.org"},
        follow_redirects=False,
    )
    assert test_resp.status_code == 303
    assert "email_tested" in test_resp.headers["location"]
    assert len(sent_messages) == 1
    assert "SMTP Email Integration Test" in sent_messages[0][0]["Subject"]
    assert sent_messages[0][1].password == "app-secret-password-99"

    # 2. Send Monthly Report email with CSV attachment
    rep_email_resp = client.post(
        "/reports/email",
        data={
            "year": "2026",
            "month": "11",
            "to_emails": "priest@temple.org, trustee@temple.org",
            "custom_note": "November Sankalpa list",
            "attach_csv": "true",
        },
        follow_redirects=False,
    )
    assert rep_email_resp.status_code == 303
    assert "msg=emailed" in rep_email_resp.headers["location"]
    assert len(sent_messages) == 2

    rep_msg, _ = sent_messages[1]
    assert "November 2026" in rep_msg["Subject"]
    assert "priest@temple.org" in rep_msg["To"]
    assert "trustee@temple.org" in rep_msg["To"]

    # Verify plain text, HTML body, and UTF-8 CSV attachment
    plain_part = rep_msg.get_body(preferencelist=("plain",))
    html_part = rep_msg.get_body(preferencelist=("html",))
    assert plain_part is not None and "ಶ್ರೀ ರಾಘವೇಂದ್ರ" in plain_part.get_content()
    assert html_part is not None and "RCPT-2026-888" in html_part.get_content()
    assert "November Sankalpa list" in html_part.get_content()

    attachments = list(rep_msg.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "varshika_pooja_report_2026_11.csv"
    csv_bytes = attachments[0].get_payload(decode=True).decode("utf-8")
    assert "ಶ್ರೀ ರಾಘವೇಂದ್ರ" in csv_bytes
    assert "RCPT-2026-888" in csv_bytes

    # 3. Invalid recipient returns 400 error without sending
    bad_resp = client.post(
        "/reports/email",
        data={"year": "2026", "month": "11", "to_emails": "bad-email"},
    )
    assert bad_resp.status_code == 400
    assert "Invalid email address" in bad_resp.text
