from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _get_secret(key: str, default: str = "") -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return slug or f"critic_{uuid.uuid4().hex[:6]}"


def _hash_local_pw(password: str) -> str:
    return hashlib.sha256(f"boardroom_salt::{password}".encode("utf-8")).hexdigest()


def _valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()))


class SupabaseStore:
    """Online Supabase PostgreSQL + Auth + Storage persistence layer with
    graceful local JSON fallback when Supabase credentials are not yet configured.
    """

    def __init__(self, local_dir: str = "./local_data") -> None:
        self.url = _get_secret("SUPABASE_URL")
        self.key = _get_secret("SUPABASE_KEY")
        self.bucket = _get_secret("SUPABASE_BUCKET", "pitch-pdfs") or "pitch-pdfs"
        self.local_dir = Path(local_dir)
        self.local_dir.mkdir(parents=True, exist_ok=True)

        self.characters_file = self.local_dir / "characters.json"
        self.sessions_file = self.local_dir / "sessions.json"
        self.users_file = self.local_dir / "users.json"
        self.uploads_dir = self.local_dir / "uploads"
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

        self.client = None
        self.connected = False
        self.status_detail = "Using local JSON fallback (set SUPABASE_URL & SUPABASE_KEY for online DB)"

        if self.url and self.key:
            try:
                from supabase import create_client

                self.client = create_client(self.url, self.key)
                # Lightweight connectivity check
                self.client.table("characters").select("slug").limit(1).execute()
                self.connected = True
                self.status_detail = f"Connected to Supabase Postgres ({self.bucket})"
            except Exception as exc:
                self.connected = False
                self.status_detail = f"Supabase unreachable — local fallback active ({str(exc)[:68]})"

    def status(self) -> Dict[str, Any]:
        return {
            "connected": self.connected,
            "mode": "Supabase PostgreSQL" if self.connected else "Local JSON Fallback",
            "detail": self.status_detail,
        }

    # ------------------------------------------------------------------
    # Authentication & Role-Based Access Control (Supabase Auth + Profiles)
    # ------------------------------------------------------------------
    def register_user(
        self, email: str, password: str, full_name: str, role: str = "analyst"
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        email_clean = email.strip().lower()
        name_clean = full_name.strip() or email_clean.split("@")[0]
        role_clean = role if role in ("analyst", "admin") else "analyst"

        if not _valid_email(email_clean):
            return False, "Please enter a valid email address.", None
        if len(password) < 6:
            return False, "Password must be at least 6 characters long.", None

        if self.connected and self.client is not None:
            try:
                res = self.client.auth.sign_up(
                    {
                        "email": email_clean,
                        "password": password,
                        "options": {"data": {"full_name": name_clean, "role": role_clean}},
                    }
                )
                user = getattr(res, "user", None)
                if not user:
                    return False, "Registration did not return a user object. Please try again.", None
                user_id = str(user.id)
                profile = {
                    "id": user_id,
                    "email": email_clean,
                    "full_name": name_clean,
                    "role": role_clean,
                }
                try:
                    self.client.table("profiles").upsert(profile, on_conflict="id").execute()
                except Exception:
                    pass
                return True, "Account created in Supabase Auth!", profile
            except Exception as exc:
                return False, f"Registration failed: {exc}", None

        # Local fallback registration (for offline testing before Supabase keys are added)
        users = self._read_json(self.users_file, {})
        if email_clean in users:
            return False, "An account with this email already exists.", None
        user_id = str(uuid.uuid4())
        profile = {
            "id": user_id,
            "email": email_clean,
            "full_name": name_clean,
            "role": role_clean,
            "password_hash": _hash_local_pw(password),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        users[email_clean] = profile
        self._write_json(self.users_file, users)
        safe_profile = {k: v for k, v in profile.items() if k != "password_hash"}
        return True, "Account registered locally (connect Supabase for online auth).", safe_profile

    def login_user(self, email: str, password: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        email_clean = email.strip().lower()
        if not _valid_email(email_clean):
            return False, "Please enter a valid email address.", None
        if not password:
            return False, "Please enter your password.", None

        if self.connected and self.client is not None:
            try:
                res = self.client.auth.sign_in_with_password(
                    {"email": email_clean, "password": password}
                )
                user = getattr(res, "user", None)
                if not user:
                    return False, "Invalid email or password.", None
                user_id = str(user.id)
                meta = getattr(user, "user_metadata", None) or {}
                profile = {
                    "id": user_id,
                    "email": email_clean,
                    "full_name": meta.get("full_name", email_clean.split("@")[0]),
                    "role": meta.get("role", "analyst"),
                }
                try:
                    p_res = (
                        self.client.table("profiles")
                        .select("*")
                        .eq("id", user_id)
                        .limit(1)
                        .execute()
                    )
                    if p_res.data:
                        profile = p_res.data[0]
                    else:
                        self.client.table("profiles").upsert(profile, on_conflict="id").execute()
                except Exception:
                    pass
                return True, "Signed in via Supabase Auth.", profile
            except Exception as exc:
                return False, f"Login failed: {exc}", None

        users = self._read_json(self.users_file, {})
        record = users.get(email_clean)
        if not record or record.get("password_hash") != _hash_local_pw(password):
            return False, "Invalid email or password.", None
        safe_profile = {k: v for k, v in record.items() if k != "password_hash"}
        return True, "Signed in (local fallback mode).", safe_profile

    def logout_user(self) -> None:
        if self.connected and self.client is not None:
            try:
                self.client.auth.sign_out()
            except Exception:
                pass

    def list_profiles(self) -> List[Dict[str, Any]]:
        if self.connected and self.client is not None:
            try:
                res = self.client.table("profiles").select("*").order("created_at", desc=True).execute()
                return res.data or []
            except Exception:
                pass
        users = self._read_json(self.users_file, {})
        return [{k: v for k, v in u.items() if k != "password_hash"} for u in users.values()]

    # ------------------------------------------------------------------
    # Characters CRUD (Create, Read, Update Favourite, Delete Custom)
    # ------------------------------------------------------------------
    def load_characters(self, starter_personas: List[dict]) -> List[dict]:
        merged: Dict[str, dict] = {}
        for p in starter_personas:
            merged[p["slug"]] = dict(p)

        if self.connected and self.client is not None:
            try:
                res = self.client.table("characters").select("*").execute()
                for row in res.data or []:
                    slug = row["slug"]
                    if slug in merged:
                        merged[slug]["is_favourite"] = bool(row.get("is_favourite", False))
                    else:
                        merged[slug] = {
                            "slug": slug,
                            "name": row["name"],
                            "lens": row["lens"],
                            "style": "Custom Boardroom Critic",
                            "system_instructions": row["system_instructions"],
                            "is_favourite": bool(row.get("is_favourite", False)),
                            "is_custom": bool(row.get("is_custom", True)),
                            "user_id": row.get("user_id"),
                            "source_file": f"supabase:{slug}",
                        }
            except Exception:
                pass
        else:
            local_chars = self._read_json(self.characters_file, {})
            for slug, row in local_chars.items():
                if slug in merged:
                    merged[slug]["is_favourite"] = bool(row.get("is_favourite", False))
                else:
                    merged[slug] = row

        ordered = sorted(
            merged.values(),
            key=lambda c: (not bool(c.get("is_favourite", False)), not bool(c.get("is_custom", False)), c["name"].lower()),
        )
        return ordered

    def toggle_favourite(self, character: dict, is_favourite: bool) -> None:
        slug = character["slug"]
        if self.connected and self.client is not None:
            try:
                payload = {
                    "slug": slug,
                    "name": character["name"],
                    "lens": character["lens"],
                    "system_instructions": character["system_instructions"],
                    "is_favourite": bool(is_favourite),
                    "is_custom": bool(character.get("is_custom", False)),
                }
                self.client.table("characters").upsert(payload, on_conflict="slug").execute()
                return
            except Exception:
                pass

        local_chars = self._read_json(self.characters_file, {})
        entry = dict(character)
        entry["is_favourite"] = bool(is_favourite)
        local_chars[slug] = entry
        self._write_json(self.characters_file, local_chars)

    def save_custom_character(
        self,
        name: str,
        lens: str,
        debate_style: str,
        rubric_notes: str,
        is_favourite: bool = True,
        user_id: Optional[str] = None,
    ) -> dict:
        slug = f"custom_{_slugify(name)}"
        instructions = (
            f"# Name: {name.strip()}\n"
            f"# Lens: {lens.strip()}\n"
            f"# Style: {debate_style.strip()}\n\n"
            f"## Evaluation Rubric\n{rubric_notes.strip()}\n"
        )
        char_obj = {
            "slug": slug,
            "name": name.strip(),
            "lens": lens.strip(),
            "style": debate_style.strip(),
            "system_instructions": instructions,
            "is_favourite": bool(is_favourite),
            "is_custom": True,
            "user_id": user_id,
            "source_file": f"custom:{slug}",
        }

        if self.connected and self.client is not None:
            try:
                db_row = {
                    "slug": slug,
                    "name": char_obj["name"],
                    "lens": char_obj["lens"],
                    "system_instructions": char_obj["system_instructions"],
                    "is_favourite": char_obj["is_favourite"],
                    "is_custom": True,
                }
                if user_id:
                    db_row["user_id"] = user_id
                self.client.table("characters").upsert(db_row, on_conflict="slug").execute()
                return char_obj
            except Exception:
                pass

        local_chars = self._read_json(self.characters_file, {})
        local_chars[slug] = char_obj
        self._write_json(self.characters_file, local_chars)
        return char_obj

    def delete_character(self, slug: str) -> bool:
        if not slug.startswith("custom_"):
            return False
        if self.connected and self.client is not None:
            try:
                self.client.table("characters").delete().eq("slug", slug).execute()
                return True
            except Exception:
                pass
        local_chars = self._read_json(self.characters_file, {})
        if slug in local_chars:
            del local_chars[slug]
            self._write_json(self.characters_file, local_chars)
            return True
        return False

    # ------------------------------------------------------------------
    # PDF Storage Upload
    # ------------------------------------------------------------------
    def upload_pdf(self, doc_name: str, pdf_bytes: bytes) -> str:
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", doc_name)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        object_path = f"{stamp}_{safe_name}"

        if self.connected and self.client is not None:
            try:
                self.client.storage.from_(self.bucket).upload(
                    path=object_path,
                    file=pdf_bytes,
                    file_options={"content-type": "application/pdf"},
                )
                return f"{self.bucket}/{object_path}"
            except Exception:
                pass

        local_pdf = self.uploads_dir / object_path
        local_pdf.write_bytes(pdf_bytes)
        return str(local_pdf)

    # ------------------------------------------------------------------
    # Debate Sessions CRUD (Create, Read, Delete)
    # ------------------------------------------------------------------
    def save_debate_session(
        self,
        doc_name: str,
        pdf_storage_path: str,
        selected_personas: List[str],
        scorecard: dict,
        fact_checks: dict,
        verdict: str,
        rewritten_section: str,
        messages: List[dict],
        user_id: Optional[str] = None,
        user_email: str = "",
    ) -> str:
        session_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()

        if self.connected and self.client is not None:
            try:
                session_row = {
                    "id": session_id,
                    "doc_name": doc_name,
                    "pdf_storage_path": pdf_storage_path,
                    "selected_personas": selected_personas,
                    "scorecard_json": scorecard,
                    "fact_checks_json": fact_checks,
                    "verdict": verdict,
                    "rewritten_section": rewritten_section,
                    "user_email": user_email,
                }
                if user_id:
                    session_row["user_id"] = user_id
                self.client.table("debate_sessions").insert(session_row).execute()

                msg_rows = [
                    {
                        "session_id": session_id,
                        "round_number": int(m.get("round_number", 1)),
                        "speaker": str(m.get("speaker", "Critic")),
                        "target": str(m.get("target", "")),
                        "content": str(m.get("content", "")),
                        "citations_json": m.get("citations", []),
                    }
                    for m in messages
                ]
                if msg_rows:
                    self.client.table("debate_messages").insert(msg_rows).execute()
                return session_id
            except Exception:
                pass

        sessions = self._read_json(self.sessions_file, [])
        sessions.insert(
            0,
            {
                "id": session_id,
                "user_id": user_id,
                "user_email": user_email,
                "doc_name": doc_name,
                "pdf_storage_path": pdf_storage_path,
                "selected_personas": selected_personas,
                "scorecard_json": scorecard,
                "fact_checks_json": fact_checks,
                "verdict": verdict,
                "rewritten_section": rewritten_section,
                "messages": messages,
                "created_at": created_at,
            },
        )
        self._write_json(self.sessions_file, sessions[:50])
        return session_id

    def list_debate_sessions(
        self, limit: int = 20, user_id: Optional[str] = None, is_admin: bool = False
    ) -> List[dict]:
        if self.connected and self.client is not None:
            try:
                q = self.client.table("debate_sessions").select("*").order("created_at", desc=True).limit(limit)
                if user_id and not is_admin:
                    q = q.eq("user_id", user_id)
                res = q.execute()
                return res.data or []
            except Exception:
                pass

        sessions = self._read_json(self.sessions_file, [])
        if user_id and not is_admin:
            sessions = [s for s in sessions if not s.get("user_id") or s.get("user_id") == user_id]
        return sessions[:limit]

    def load_debate_session(self, session_id: str) -> Optional[dict]:
        if self.connected and self.client is not None:
            try:
                s_res = (
                    self.client.table("debate_sessions")
                    .select("*")
                    .eq("id", session_id)
                    .limit(1)
                    .execute()
                )
                if not s_res.data:
                    return None
                sess = dict(s_res.data[0])
                m_res = (
                    self.client.table("debate_messages")
                    .select("*")
                    .eq("session_id", session_id)
                    .order("round_number", desc=False)
                    .execute()
                )
                sess["messages"] = m_res.data or []
                return sess
            except Exception:
                pass

        sessions = self._read_json(self.sessions_file, [])
        for s in sessions:
            if s.get("id") == session_id:
                return s
        return None

    def delete_debate_session(self, session_id: str) -> bool:
        if self.connected and self.client is not None:
            try:
                self.client.table("debate_sessions").delete().eq("id", session_id).execute()
                return True
            except Exception:
                pass
        sessions = self._read_json(self.sessions_file, [])
        new_sessions = [s for s in sessions if s.get("id") != session_id]
        if len(new_sessions) != len(sessions):
            self._write_json(self.sessions_file, new_sessions)
            return True
        return False

    # ------------------------------------------------------------------
    # JSON Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _read_json(path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
