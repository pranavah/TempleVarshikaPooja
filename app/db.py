"""MongoDB database layer with PyMongo + persistent JSON-backed mongomock fallback."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import mongomock
from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.errors import PyMongoError

from app.auth import encrypt_secret, hash_password
from app.config import AppConfig


def _json_default(obj: Any) -> Any:
    if isinstance(obj, ObjectId):
        return {"$oid": str(obj)}
    if isinstance(obj, datetime):
        return {"$date": obj.isoformat()}
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def _json_object_hook(dct: dict[str, Any]) -> Any:
    if "$oid" in dct and len(dct) == 1:
        return ObjectId(dct["$oid"])
    if "$date" in dct and len(dct) == 1:
        return datetime.fromisoformat(dct["$date"])
    return dct


class DatabaseManager:
    """Manages MongoDB connection and collections, with optional persistent mongomock fallback."""

    COLLECTIONS = ("devotees", "date_overrides", "observance_overrides", "settings", "admins")

    def __init__(self, cfg: AppConfig, force_mock: bool = False) -> None:
        self.cfg = cfg
        self._lock = threading.Lock()
        self._settings_cache: dict[str, Any] | None = None
        self.is_mock = False
        self.mode_label = "MongoDB"

        if not force_mock:
            try:
                client = MongoClient(cfg.mongodb_uri, serverSelectionTimeoutMS=2000)
                client.admin.command("ping")
                self.client = client
                self.db = client[cfg.mongodb_db]
                self.is_mock = False
                self.mode_label = f"MongoDB ({cfg.mongodb_db})"
            except PyMongoError:
                if not cfg.use_mock_fallback:
                    raise
                self._init_mock()
        else:
            self._init_mock()

        self._ensure_indexes()
        self._seed_defaults()

    def _init_mock(self) -> None:
        self.client = mongomock.MongoClient()
        self.db = self.client[self.cfg.mongodb_db]
        self.is_mock = True
        self.mode_label = f"Local JSON + Mongomock ({self.cfg.mock_data_file.name})"
        self._load_mock_snapshot()

    def _load_mock_snapshot(self) -> None:
        path: Path = self.cfg.mock_data_file
        if not path.exists():
            return
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw, object_hook=_json_object_hook)
            for col_name in self.COLLECTIONS:
                docs = data.get(col_name, [])
                if docs:
                    self.db[col_name].insert_many(docs)
        except Exception:
            # Start clean if snapshot is unreadable/corrupted
            pass

    def persist(self) -> None:
        """Persist mongomock collections to JSON on disk when running in fallback mode."""
        if not self.is_mock:
            return
        path: Path = self.cfg.mock_data_file
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            payload = {col: list(self.db[col].find({})) for col in self.COLLECTIONS}
            tmp_path = path.with_suffix(".tmp")
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default),
                encoding="utf-8",
            )
            tmp_path.replace(path)

    def _ensure_indexes(self) -> None:
        self.db["admins"].create_index([("username", ASCENDING)], unique=True)
        self.db["admins"].create_index([("email", ASCENDING)])
        self.db["devotees"].create_index([("name", ASCENDING)])
        self.db["devotees"].create_index([("created_at", DESCENDING)])
        self.db["devotees"].create_index([("active", ASCENDING), ("schedule.calendar_type", ASCENDING)])
        self.db["date_overrides"].create_index(
            [
                ("devotee_id", ASCENDING),
                ("year", ASCENDING),
                ("month", ASCENDING),
                ("occurrence_key", ASCENDING),
            ],
            unique=True,
        )
        self.db["observance_overrides"].create_index(
            [
                ("observance_type", ASCENDING),
                ("year", ASCENDING),
                ("month", ASCENDING),
                ("occurrence_key", ASCENDING),
            ],
            unique=True,
        )

    def _seed_defaults(self) -> None:
        seeded = False
        if self.db["admins"].count_documents({}) == 0:
            self.db["admins"].insert_one({
                "username": self.cfg.default_admin_username,
                "password_hash": hash_password(self.cfg.default_admin_password),
                "display_name": "Temple Administrator",
                "email": self.cfg.default_temple_email.strip().lower(),
                "role": "admin",
                "token_version": 1,
                "auth_provider": "local",
                "created_at": datetime.now(timezone.utc),
            })
            seeded = True
        if self.db["settings"].count_documents({"_id": "temple_settings"}) == 0:
            self.db["settings"].insert_one({
                "_id": "temple_settings",
                "temple_name": self.cfg.default_temple_name,
                "temple_name_en": self.cfg.default_temple_name,
                "temple_name_kn": self.cfg.default_temple_name_kn,
                "temple_name_sa": self.cfg.default_temple_name_sa,
                "organization_type": self.cfg.default_organization_type,
                "organization_name": self.cfg.default_organization_name,
                "temple_address": self.cfg.default_temple_address,
                "temple_phone": self.cfg.default_temple_phone,
                "temple_email": self.cfg.default_temple_email,
                "city": self.cfg.default_city,
                "latitude": self.cfg.default_latitude,
                "longitude": self.cfg.default_longitude,
                "elevation": self.cfg.default_elevation,
                "timezone": self.cfg.default_timezone,
                "ayanamsa": self.cfg.default_ayanamsa,
                "solar_rule": self.cfg.default_solar_rule,
                "default_ui_lang": "en",
                "google_enabled": bool(self.cfg.google_client_id and self.cfg.google_client_secret),
                "google_client_id": self.cfg.google_client_id,
                "google_client_secret_enc": encrypt_secret(self.cfg.google_client_secret, self.cfg.secret_key),
                "zoho_enabled": bool(self.cfg.zoho_client_id and self.cfg.zoho_client_secret),
                "zoho_client_id": self.cfg.zoho_client_id,
                "zoho_client_secret_enc": encrypt_secret(self.cfg.zoho_client_secret, self.cfg.secret_key),
                "zoho_accounts_domain": self.cfg.zoho_accounts_domain,
                "oauth_allowed_emails": self.cfg.oauth_allowed_emails,
                "smtp_enabled": bool(self.cfg.smtp_host and (self.cfg.smtp_from_email or self.cfg.smtp_username)),
                "smtp_host": self.cfg.smtp_host,
                "smtp_port": self.cfg.smtp_port,
                "smtp_security": self.cfg.smtp_security,
                "smtp_username": self.cfg.smtp_username,
                "smtp_password_enc": encrypt_secret(self.cfg.smtp_password, self.cfg.secret_key),
                "smtp_from_email": self.cfg.smtp_from_email,
                "smtp_from_name": self.cfg.smtp_from_name,
                "default_report_recipients": self.cfg.default_report_recipients,
                "updated_at": datetime.now(timezone.utc),
            })
            seeded = True
        if seeded:
            self.persist()

    # --- Settings ---
    def get_settings(self) -> dict[str, Any]:
        if self._settings_cache is None:
            doc = self.db["settings"].find_one({"_id": "temple_settings"})
            self._settings_cache = dict(doc) if doc else {}
        return self._settings_cache

    def update_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = datetime.now(timezone.utc)
        self.db["settings"].update_one(
            {"_id": "temple_settings"},
            {"$set": updates},
            upsert=True,
        )
        self._settings_cache = None
        self.persist()
        return self.get_settings()

    # --- Admins ---
    def get_admin_by_username(self, username: str) -> dict[str, Any] | None:
        return self.db["admins"].find_one({"username": username})

    def get_admin_by_email(self, email: str) -> dict[str, Any] | None:
        norm = email.strip().lower()
        if not norm:
            return None
        return self.db["admins"].find_one({"email": norm})

    def update_admin_password(self, username: str, new_password_hash: str) -> int:
        now = datetime.now(timezone.utc)
        self.db["admins"].update_one(
            {"username": username},
            {
                "$set": {"password_hash": new_password_hash, "password_updated_at": now},
                "$inc": {"token_version": 1},
            },
        )
        self.persist()
        doc = self.get_admin_by_username(username)
        return int(doc.get("token_version", 1)) if doc else 1

    def update_admin_profile(self, username: str, display_name: str, email: str) -> None:
        self.db["admins"].update_one(
            {"username": username},
            {
                "$set": {
                    "display_name": display_name.strip() or username,
                    "email": email.strip().lower(),
                    "updated_at": datetime.now(timezone.utc),
                }
            },
        )
        self.persist()

    def upsert_oauth_admin(self, email: str, display_name: str, provider: str) -> dict[str, Any]:
        norm_email = email.strip().lower()
        existing = self.get_admin_by_email(norm_email) or self.get_admin_by_username(norm_email)
        now = datetime.now(timezone.utc)
        if existing:
            self.db["admins"].update_one(
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "email": norm_email,
                        "display_name": display_name.strip() or existing.get("display_name", norm_email),
                        "last_oauth_provider": provider,
                        "last_login_at": now,
                    }
                },
            )
            self.persist()
            return self.db["admins"].find_one({"_id": existing["_id"]}) or existing

        doc = {
            "username": norm_email,
            "password_hash": "",
            "display_name": display_name.strip() or norm_email,
            "email": norm_email,
            "role": "admin",
            "token_version": 1,
            "auth_provider": provider,
            "last_oauth_provider": provider,
            "created_at": now,
            "last_login_at": now,
        }
        self.db["admins"].insert_one(doc)
        self.persist()
        return doc

    # --- Devotees ---
    def create_devotee(self, data: dict[str, Any]) -> str:
        now = datetime.now(timezone.utc)
        doc = {**data, "created_at": now, "updated_at": now}
        res = self.db["devotees"].insert_one(doc)
        self.persist()
        return str(res.inserted_id)

    def create_devotees_bulk(self, items: list[dict[str, Any]]) -> int:
        if not items:
            return 0
        now = datetime.now(timezone.utc)
        docs = [{**item, "created_at": now, "updated_at": now} for item in items]
        self.db["devotees"].insert_many(docs)
        self.persist()
        return len(docs)

    def update_devotee(self, devotee_id: str, data: dict[str, Any]) -> bool:
        try:
            oid = ObjectId(devotee_id)
        except Exception:
            return False
        data["updated_at"] = datetime.now(timezone.utc)
        res = self.db["devotees"].update_one({"_id": oid}, {"$set": data})
        self.persist()
        return res.matched_count > 0

    def delete_devotee(self, devotee_id: str) -> bool:
        try:
            oid = ObjectId(devotee_id)
        except Exception:
            return False
        res = self.db["devotees"].delete_one({"_id": oid})
        self.db["date_overrides"].delete_many({"devotee_id": devotee_id})
        self.persist()
        return res.deleted_count > 0

    def get_devotee(self, devotee_id: str) -> dict[str, Any] | None:
        try:
            oid = ObjectId(devotee_id)
        except Exception:
            return None
        doc = self.db["devotees"].find_one({"_id": oid})
        if doc:
            doc["id"] = str(doc["_id"])
        return doc

    def list_devotees(
        self,
        search: str = "",
        active_only: bool = False,
        calendar_type: str = "",
        pooja_category: str = "",
        sort_by_created: bool = True,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {}
        if active_only:
            query["active"] = True
        if calendar_type:
            query["schedule.calendar_type"] = calendar_type
        if pooja_category:
            query["pooja_category"] = pooja_category
        cursor = self.db["devotees"].find(query)
        if sort_by_created:
            cursor = cursor.sort([("created_at", -1), ("_id", -1)])
        q_lower = search.strip().lower()
        results: list[dict[str, Any]] = []
        for d in cursor:
            if q_lower and not any(
                q_lower in str(d.get(field, "")).lower()
                for field in ("name", "gotra", "phone", "pooja_name", "sankalpa_notes")
            ):
                continue
            d["id"] = str(d["_id"])
            results.append(d)
        return results

    # --- Date Overrides ---
    def get_overrides_for_month(self, year: int, month: int) -> dict[tuple[str, str], dict[str, Any]]:
        docs = self.db["date_overrides"].find({"year": year, "month": month})
        mapping: dict[tuple[str, str], dict[str, Any]] = {}
        for d in docs:
            mapping[(str(d["devotee_id"]), str(d.get("occurrence_key", "1")))] = d
        return mapping

    def set_date_override(
        self,
        devotee_id: str,
        year: int,
        month: int,
        occurrence_key: str,
        selected_date: str,
        resolved_by: str,
        note: str = "",
    ) -> None:
        self.db["date_overrides"].update_one(
            {
                "devotee_id": devotee_id,
                "year": year,
                "month": month,
                "occurrence_key": occurrence_key,
            },
            {
                "$set": {
                    "selected_date": selected_date,
                    "resolved_by": resolved_by,
                    "note": note,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )
        self.persist()

    def set_date_overrides_bulk(
        self,
        items: list[tuple[str, str]],
        year: int,
        month: int,
        selected_date: str,
        resolved_by: str,
        note: str = "",
    ) -> int:
        if not items:
            return 0
        now = datetime.now(timezone.utc)
        for devotee_id, occurrence_key in items:
            self.db["date_overrides"].update_one(
                {
                    "devotee_id": devotee_id,
                    "year": year,
                    "month": month,
                    "occurrence_key": occurrence_key,
                },
                {
                    "$set": {
                        "selected_date": selected_date,
                        "resolved_by": resolved_by,
                        "note": note,
                        "updated_at": now,
                    }
                },
                upsert=True,
            )
        self.persist()
        return len(items)

    def clear_date_override(
        self, devotee_id: str, year: int, month: int, occurrence_key: str
    ) -> None:
        self.db["date_overrides"].delete_one({
            "devotee_id": devotee_id,
            "year": year,
            "month": month,
            "occurrence_key": occurrence_key,
        })
        self.persist()

    # --- Annual / Monthly Calendar-Level Observance Confirmations ---
    def list_observance_overrides(
        self,
        year: int | None = None,
        observance_type: str = "",
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {}
        if year is not None:
            query["year"] = int(year)
        if observance_type:
            query["observance_type"] = observance_type
        return list(self.db["observance_overrides"].find(query))

    def get_observance_overrides_by_computed(
        self,
        year: int | None = None,
    ) -> dict[tuple[str, str], dict[str, Any]]:
        """Map (observance_type, computed_date) -> confirmed observance override doc."""
        docs = self.list_observance_overrides(year=year)
        mapping: dict[tuple[str, str], dict[str, Any]] = {}
        for d in docs:
            obs_type = str(d.get("observance_type") or "")
            comp_date = str(d.get("computed_date") or "")
            if obs_type and comp_date:
                mapping[(obs_type, comp_date)] = d
        return mapping

    def set_observance_override(
        self,
        observance_type: str,
        year: int,
        month: int,
        occurrence_key: str,
        computed_date: str,
        confirmed_date: str,
        confirmed_by: str,
        note: str = "",
        published_date: str = "",
    ) -> None:
        self.db["observance_overrides"].update_one(
            {
                "observance_type": observance_type,
                "year": int(year),
                "month": int(month),
                "occurrence_key": str(occurrence_key),
            },
            {
                "$set": {
                    "observance_type": observance_type,
                    "year": int(year),
                    "month": int(month),
                    "occurrence_key": str(occurrence_key),
                    "computed_date": computed_date,
                    "confirmed_date": confirmed_date,
                    "published_date": published_date,
                    "confirmed_by": confirmed_by,
                    "note": note,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
            upsert=True,
        )
        self.persist()

    def set_observance_overrides_bulk(
        self,
        items: list[dict[str, Any]],
        confirmed_by: str,
    ) -> int:
        if not items:
            return 0
        now = datetime.now(timezone.utc)
        for item in items:
            self.db["observance_overrides"].update_one(
                {
                    "observance_type": str(item["observance_type"]),
                    "year": int(item["year"]),
                    "month": int(item["month"]),
                    "occurrence_key": str(item["occurrence_key"]),
                },
                {
                    "$set": {
                        "observance_type": str(item["observance_type"]),
                        "year": int(item["year"]),
                        "month": int(item["month"]),
                        "occurrence_key": str(item["occurrence_key"]),
                        "computed_date": str(item["computed_date"]),
                        "confirmed_date": str(item["confirmed_date"]),
                        "published_date": str(item.get("published_date", "")),
                        "confirmed_by": confirmed_by,
                        "note": str(item.get("note", "")),
                        "updated_at": now,
                    }
                },
                upsert=True,
            )
        self.persist()
        return len(items)

    def clear_observance_override(
        self,
        observance_type: str,
        year: int,
        month: int,
        occurrence_key: str,
    ) -> None:
        self.db["observance_overrides"].delete_one({
            "observance_type": observance_type,
            "year": int(year),
            "month": int(month),
            "occurrence_key": str(occurrence_key),
        })
        self.persist()

    # --- Backup & Restore ---
    def export_backup_json(self) -> str:
        """Serialize all database collections and settings into an Extended-JSON snapshot string."""
        with self._lock:
            collections = {col: list(self.db[col].find({})) for col in self.COLLECTIONS}
        payload = {
            "format": "tvp_db_snapshot_v1",
            "exported_at": datetime.now(timezone.utc),
            "collections": collections,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default)

    def restore_backup_json(self, snapshot_json: str) -> dict[str, int]:
        """Validate and restore collections and settings from a serialized backup snapshot."""
        try:
            data = json.loads(snapshot_json, object_hook=_json_object_hook)
        except Exception as exc:
            raise ValueError(f"Decrypted backup is not valid JSON: {exc}") from exc

        if not isinstance(data, dict) or not isinstance(data.get("collections"), dict):
            raise ValueError("Backup snapshot is missing valid 'collections' structure.")

        collections: dict[str, Any] = data["collections"]
        validated: dict[str, list[dict[str, Any]]] = {}
        for col in self.COLLECTIONS:
            raw_docs = collections.get(col, [])
            if raw_docs is None:
                raw_docs = []
            if not isinstance(raw_docs, list) or not all(isinstance(d, dict) for d in raw_docs):
                raise ValueError(f"Invalid collection list for '{col}' in backup.")
            validated[col] = raw_docs

        counts: dict[str, int] = {}
        with self._lock:
            for col in self.COLLECTIONS:
                docs = validated[col]
                # Never wipe all admin accounts if the backup has an empty admins list
                if col == "admins" and not docs:
                    counts[col] = self.db["admins"].count_documents({})
                    continue
                self.db[col].delete_many({})
                if docs:
                    self.db[col].insert_many(docs)
                counts[col] = len(docs)
            self._settings_cache = None

        self._seed_defaults()
        self.persist()
        return counts
