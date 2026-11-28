"""Tests for password update, encrypted storage, security hardening, and Google/Zoho OAuth2 SSO."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient

from app.auth import decrypt_secret, encrypt_secret, validate_password_strength
from app.config import AppConfig
from app.db import DatabaseManager
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg = AppConfig(
        app_name="Test Security App",
        secret_key="super-secret-test-key-32bytes",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_sec_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "sec_db.json",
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
    return TestClient(app)


def test_secret_encryption_and_tamper_detection() -> None:
    key = "unit-test-secret-key"
    raw = "GOCSPX-my-real-oauth-secret"
    enc = encrypt_secret(raw, key)
    assert enc.startswith("enc:v1$")
    assert raw not in enc
    assert decrypt_secret(enc, key) == raw

    # Tampering with ciphertext invalidates HMAC tag
    parts = enc.split("$")
    parts[2] = parts[2][:-2] + ("AA" if not parts[2].endswith("AA") else "BB")
    assert decrypt_secret("$".join(parts), key) == ""


def test_password_strength_policy() -> None:
    assert validate_password_strength("short1") is not None
    assert validate_password_strength("onlyletters") is not None
    assert validate_password_strength("12345678") is not None
    assert validate_password_strength("Temple2026!") is None


def test_admin_password_update_invalidates_old_sessions(tmp_path: Path) -> None:
    client_a = _make_client(tmp_path)
    # Create second client sharing the same DB/app to simulate a second browser session
    app = client_a.app
    client_b = TestClient(app)

    assert client_a.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303
    assert client_b.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303

    # Wrong current password rejected
    bad_cur = client_a.post(
        "/account/password",
        data={
            "current_password": "wrong999",
            "new_password": "NewPassword99",
            "confirm_password": "NewPassword99",
        },
    )
    assert bad_cur.status_code == 400

    # Weak password rejected
    weak = client_a.post(
        "/account/password",
        data={
            "current_password": "secret123",
            "new_password": "weak",
            "confirm_password": "weak",
        },
    )
    assert weak.status_code == 400

    # Valid update succeeds and refreshes client_a's cookie
    ok = client_a.post(
        "/account/password",
        data={
            "current_password": "secret123",
            "new_password": "TempleAdmin2026",
            "confirm_password": "TempleAdmin2026",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert "password_updated" in ok.headers["location"]

    # client_a stays authenticated with refreshed session
    assert client_a.get("/account").status_code == 200

    # client_b's old session cookie is immediately invalidated by token_version bump!
    b_check = client_b.get("/account", follow_redirects=False)
    assert b_check.status_code == 303
    assert "/login" in b_check.headers["location"]

    # Old password fails, new password works
    assert client_b.post("/login", data={"username": "admin", "password": "secret123"}).status_code == 401
    assert client_b.post("/login", data={"username": "admin", "password": "TempleAdmin2026"}, follow_redirects=False).status_code == 303


def test_login_rate_limiter_and_security_headers(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    login_get = client.get("/login")
    assert login_get.headers.get("x-content-type-options") == "nosniff"
    assert login_get.headers.get("x-frame-options") == "DENY"
    assert "no-store" in login_get.headers.get("cache-control", "")

    # Cross-origin POST rejected
    cross = client.post(
        "/login",
        data={"username": "admin", "password": "secret123"},
        headers={"Origin": "https://evil.example", "Host": "testserver"},
    )
    assert cross.status_code == 403

    # 5 failed attempts trigger 429 lockout on the 6th
    for _ in range(5):
        r = client.post("/login", data={"username": "admin", "password": "badpassword"})
        assert r.status_code == 401
    locked = client.post("/login", data={"username": "admin", "password": "secret123"})
    assert locked.status_code == 429


def test_google_and_zoho_oauth_sso_flows(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    app = client.app

    # Log in locally to configure Google & Zoho SSO
    assert client.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303

    save_oauth = client.post(
        "/account/oauth",
        data={
            "display_name": "Main Trustee",
            "admin_email": "main@temple.org",
            "oauth_allowed_emails": "trustee@gmail.com, priest@zohomail.in",
            "google_enabled": "true",
            "google_client_id": "google-cid-123",
            "google_client_secret": "google-sec-456",
            "zoho_enabled": "true",
            "zoho_accounts_domain": "https://accounts.zoho.in",
            "zoho_client_id": "zoho-cid-789",
            "zoho_client_secret": "zoho-sec-012",
        },
        follow_redirects=False,
    )
    assert save_oauth.status_code == 303

    # Secrets must be encrypted in DB (never stored plaintext)
    raw_settings = app.state.db.get_settings()
    assert raw_settings["google_client_secret_enc"].startswith("enc:v1$")
    assert "google-sec-456" not in json.dumps(raw_settings, default=str)
    assert raw_settings["zoho_client_secret_enc"].startswith("enc:v1$")
    assert "zoho-sec-012" not in json.dumps(raw_settings, default=str)

    # Logout and verify login page shows both SSO options
    client.get("/logout")
    login_page = client.get("/login")
    assert "Sign in with Google" in login_page.text
    assert "Sign in with Zoho" in login_page.text

    # Mock OAuth token & userinfo endpoints
    oauth_user_email = {"value": "stranger@gmail.com"}

    def mock_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://oauth2.googleapis.com/token":
            return httpx.Response(200, json={"access_token": "g-tok"})
        if url == "https://openidconnect.googleapis.com/v1/userinfo":
            return httpx.Response(
                200,
                json={"email": oauth_user_email["value"], "email_verified": True, "name": "Google User"},
            )
        if url == "https://accounts.zoho.in/oauth/v2/token":
            return httpx.Response(200, json={"access_token": "z-tok"})
        if url == "https://accounts.zoho.in/oauth/user/info":
            return httpx.Response(
                200,
                json={"Email": "priest@zohomail.in", "Display_Name": "Temple Archaka"},
            )
        return httpx.Response(404)

    app.state.http_client_factory = lambda: httpx.AsyncClient(transport=httpx.MockTransport(mock_handler))

    # 1. Google Login redirect + unauthorized email rejected
    g_redir = client.get("/auth/google/login?next=/devotees", follow_redirects=False)
    assert g_redir.status_code == 302
    g_state = parse_qs(urlparse(g_redir.headers["location"]).query)["state"][0]

    g_unauth = client.get(f"/auth/google/callback?code=abc&state={g_state}", follow_redirects=False)
    assert g_unauth.status_code == 303
    assert "not+authorized" in g_unauth.headers["location"]

    # 2. Google Login with authorized email succeeds
    oauth_user_email["value"] = "trustee@gmail.com"
    g_redir2 = client.get("/auth/google/login?next=/devotees", follow_redirects=False)
    g_state2 = parse_qs(urlparse(g_redir2.headers["location"]).query)["state"][0]
    g_ok = client.get(f"/auth/google/callback?code=abc&state={g_state2}", follow_redirects=False)
    assert g_ok.status_code == 303
    assert g_ok.headers["location"] == "/devotees"
    assert client.get("/account").status_code == 200

    # 3. Logout & Zoho Login succeeds for authorized Zoho email
    client.get("/logout")
    z_redir = client.get("/auth/zoho/login?next=/reports", follow_redirects=False)
    assert z_redir.status_code == 302
    assert z_redir.headers["location"].startswith("https://accounts.zoho.in/oauth/v2/auth")
    z_state = parse_qs(urlparse(z_redir.headers["location"]).query)["state"][0]
    z_ok = client.get(f"/auth/zoho/callback?code=xyz&state={z_state}", follow_redirects=False)
    assert z_ok.status_code == 303
    assert z_ok.headers["location"] == "/reports"
    assert client.get("/settings").status_code == 200
