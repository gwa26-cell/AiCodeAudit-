"""Исправленный слой работы с пользователями и паролями."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator, Iterable, Optional

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "users.db")))


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def connect(db_path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    path = db_path or DB_PATH
    _ensure_parent(path)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]',
                password_hash TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


def add_user(name: str, tags: Optional[Iterable[str]] = None) -> int:
    """Добавляет пользователя. Возвращает числовой id."""
    if not name or not str(name).strip():
        raise ValueError("name is required")
    tag_list = list(tags) if tags is not None else []
    # не мутируем входной список вызывающего
    if "new" not in tag_list:
        tag_list = [*tag_list, "new"]

    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (name, tags) VALUES (?, ?)",
            (name.strip(), json.dumps(tag_list, ensure_ascii=False)),
        )
        user_id = cur.lastrowid
        if user_id is None:
            raise RuntimeError("failed to insert user")
        return int(user_id)


def get_user(user_id: int) -> Optional[dict[str, Any]]:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, name, tags, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "tags": json.loads(row["tags"]),
        "created_at": row["created_at"],
    }


def list_users(limit: int = 100) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 500))
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, name, tags, created_at FROM users ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "tags": json.loads(r["tags"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def _hash_password(password: str, *, salt: Optional[bytes] = None) -> str:
    if not password:
        raise ValueError("password is required")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256$120000${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations_s, salt_hex, digest_hex = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iterations_s)
        salt = bytes.fromhex(salt_hex)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


def store_password(user_id: int, password: str) -> None:
    """Сохраняет PBKDF2-хеш пароля в БД (не в plaintext-файл)."""
    password_hash = _hash_password(password)
    with connect() as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (password_hash, user_id),
        )
        if cur.rowcount == 0:
            raise LookupError(f"user {user_id} not found")
