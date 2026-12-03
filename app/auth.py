"""Administrator authentication, encrypted secret storage, rate limiting, and OAuth state helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from typing import Any

from fastapi import Request

SESSION_COOKIE_NAME = "tvp_admin_session"
OAUTH_STATE_COOKIE_NAME = "tvp_oauth_state"
SESSION_TTL_SECONDS = 12 * 3600  # 12 hours
OAUTH_STATE_TTL_SECONDS = 600    # 10 minutes
MIN_PASSWORD_LENGTH = 8


def hash_password(password: str) -> str:
    """Hash password with salted scrypt (memory-hard KDF)."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def validate_password_strength(password: str) -> str | None:
    """Return error message if password violates policy, else None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must include at least one letter and one number."
    return None


def _derive_key_pair(secret_key: str) -> tuple[bytes, bytes]:
    enc_key = hashlib.sha256(f"{secret_key}:enc:v1".encode("utf-8")).digest()
    mac_key = hashlib.sha256(f"{secret_key}:mac:v1".encode("utf-8")).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    blocks: list[bytes] = []
    counter = 0
    while sum(len(b) for b in blocks) < length:
        blocks.append(hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest())
        counter += 1
    return b"".join(blocks)[:length]


def encrypt_secret(plaintext: str, secret_key: str) -> str:
    """Authenticated encryption (Encrypt-then-MAC) for storing OAuth secrets at rest."""
    if not plaintext:
        return ""
    enc_key, mac_key = _derive_key_pair(secret_key)
    nonce = secrets.token_bytes(16)
    pt_bytes = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt_bytes))
    ct = bytes(a ^ b for a, b in zip(pt_bytes, ks))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    return (
        "enc:v1$"
        f"{base64.urlsafe_b64encode(nonce).decode('ascii')}$"
        f"{base64.urlsafe_b64encode(ct).decode('ascii')}$"
        f"{base64.urlsafe_b64encode(tag).decode('ascii')}"
    )


def decrypt_secret(stored_value: str, secret_key: str) -> str:
    """Decrypt a secret encrypted with encrypt_secret; returns '' if invalid/empty."""
    if not stored_value:
        return ""
    if not stored_value.startswith("enc:v1$"):
        return stored_value
    try:
        _, nonce_b64, ct_b64, tag_b64 = stored_value.split("$", 3)
        nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
        ct = base64.urlsafe_b64decode(ct_b64.encode("ascii"))
        tag = base64.urlsafe_b64decode(tag_b64.encode("ascii"))
        enc_key, mac_key = _derive_key_pair(secret_key)
        expected_tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected_tag):
            return ""
        ks = _keystream(enc_key, nonce, len(ct))
        pt = bytes(a ^ b for a, b in zip(ct, ks))
        return pt.decode("utf-8")
    except Exception:
        return ""


def _derive_backup_keys(secret_key: str, passphrase: str, salt: bytes) -> tuple[bytes, bytes, str]:
    """Derive 256-bit enc_key and mac_key for encrypted DB & settings backups."""
    cleaned_pass = passphrase.strip()
    if cleaned_pass:
        master = hashlib.pbkdf2_hmac(
            "sha256", cleaned_pass.encode("utf-8"), salt, 100_000, dklen=64
        )
        return master[:32], master[32:], "pbkdf2"
    enc_key = hashlib.sha256(salt + secret_key.encode("utf-8") + b":backup:enc:v1").digest()
    mac_key = hashlib.sha256(salt + secret_key.encode("utf-8") + b":backup:mac:v1").digest()
    return enc_key, mac_key, "app_secret"


def encrypt_backup_bytes(plaintext: str | bytes, secret_key: str, passphrase: str = "") -> bytes:
    """Encrypt DB/settings JSON snapshot using Encrypt-then-MAC (SHA-256 CTR + HMAC-SHA256)."""
    pt_bytes = plaintext.encode("utf-8") if isinstance(plaintext, str) else plaintext
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key, kdf_mode = _derive_backup_keys(secret_key, passphrase, salt)
    ks = _keystream(enc_key, nonce, len(pt_bytes))
    ct = bytes(a ^ b for a, b in zip(pt_bytes, ks))
    header_info = f"tvp_bak:v1:{kdf_mode}".encode("ascii")
    tag = hmac.new(mac_key, header_info + salt + nonce + ct, hashlib.sha256).digest()
    envelope = {
        "format": "tvp_encrypted_backup_v1",
        "kdf": kdf_mode,
        "salt": base64.urlsafe_b64encode(salt).decode("ascii"),
        "nonce": base64.urlsafe_b64encode(nonce).decode("ascii"),
        "tag": base64.urlsafe_b64encode(tag).decode("ascii"),
        "ciphertext": base64.urlsafe_b64encode(ct).decode("ascii"),
    }
    return json.dumps(envelope, indent=2).encode("utf-8")


def decrypt_backup_bytes(raw_bytes: bytes, secret_key: str, passphrase: str = "") -> str:
    """Authenticate and decrypt a .tvpbak backup file created by encrypt_backup_bytes."""
    try:
        envelope = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(envelope, dict) or envelope.get("format") != "tvp_encrypted_backup_v1":
            raise ValueError("Unsupported or invalid backup file format.")
        kdf_mode = str(envelope.get("kdf", ""))
        if kdf_mode not in ("pbkdf2", "app_secret"):
            raise ValueError("Unsupported backup key-derivation mode.")
        if kdf_mode == "pbkdf2" and not passphrase.strip():
            raise ValueError("This backup file requires the encryption passphrase used during export.")
        salt = base64.urlsafe_b64decode(str(envelope["salt"]).encode("ascii"))
        nonce = base64.urlsafe_b64decode(str(envelope["nonce"]).encode("ascii"))
        tag = base64.urlsafe_b64decode(str(envelope["tag"]).encode("ascii"))
        ct = base64.urlsafe_b64decode(str(envelope["ciphertext"]).encode("ascii"))
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Corrupted backup file envelope: {exc}") from exc

    use_pass = passphrase if kdf_mode == "pbkdf2" else ""
    enc_key, mac_key, _ = _derive_backup_keys(secret_key, use_pass, salt)
    header_info = f"tvp_bak:v1:{kdf_mode}".encode("ascii")
    expected_tag = hmac.new(mac_key, header_info + salt + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Decryption failed: wrong passphrase, mismatched SECRET_KEY, or tampered backup.")
    ks = _keystream(enc_key, nonce, len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    try:
        return pt.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("Decrypted backup is corrupted or not valid UTF-8.") from exc


def _sign_payload(payload: dict[str, Any], secret_key: str) -> str:
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(
        secret_key.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{payload_b64}.{sig}"


def _verify_signed_payload(token: str | None, secret_key: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(
            secret_key.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def create_session_token(
    username: str,
    display_name: str,
    secret_key: str,
    token_version: int = 1,
    provider: str = "local",
) -> str:
    payload = {
        "u": username,
        "name": display_name,
        "tv": token_version,
        "prov": provider,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    return _sign_payload(payload, secret_key)


def verify_session_token(token: str | None, secret_key: str) -> dict[str, Any] | None:
    return _verify_signed_payload(token, secret_key)


def get_current_admin(request: Request, secret_key: str) -> dict[str, Any] | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    return verify_session_token(token, secret_key)


def create_oauth_state_token(provider: str, next_url: str, secret_key: str) -> tuple[str, str]:
    """Return (state_nonce, signed_cookie_token) for CSRF-safe OAuth2 redirects."""
    nonce = secrets.token_urlsafe(24)
    payload = {
        "nonce": nonce,
        "provider": provider,
        "next": next_url if next_url.startswith("/") else "/",
        "exp": int(time.time()) + OAUTH_STATE_TTL_SECONDS,
    }
    return nonce, _sign_payload(payload, secret_key)


def verify_oauth_state_token(
    cookie_token: str | None, returned_state: str | None, provider: str, secret_key: str
) -> dict[str, Any] | None:
    payload = _verify_signed_payload(cookie_token, secret_key)
    if not payload or not returned_state:
        return None
    if payload.get("provider") != provider:
        return None
    if not hmac.compare_digest(str(payload.get("nonce", "")), str(returned_state)):
        return None
    return payload


class LoginRateLimiter:
    """Sliding-window brute-force protection for administrator logins."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 900) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def is_blocked(self, key: str) -> tuple[bool, int]:
        now = time.time()
        cutoff = now - self.window_seconds
        with self._lock:
            attempts = [ts for ts in self._failures.get(key, []) if ts > cutoff]
            if attempts:
                self._failures[key] = attempts
            else:
                self._failures.pop(key, None)
            if len(attempts) >= self.max_attempts:
                retry_after = max(1, int(self.window_seconds - (now - attempts[0])))
                return True, retry_after
            return False, 0

    def record_failure(self, key: str) -> None:
        now = time.time()
        cutoff = now - self.window_seconds
        with self._lock:
            attempts = [ts for ts in self._failures.get(key, []) if ts > cutoff]
            attempts.append(now)
            self._failures[key] = attempts

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
