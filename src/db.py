"""Capa de base de datos dual para FLAImage: SQLite local (WAL) y Turso (libSQL).

Permite trabajar en local con un archivo SQLite clásico (ideal para aprendizaje)
y escalar en Streamlit Community Cloud a Turso sin cambiar las consultas SQL.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from src.config import DATA_DIR, get_secret

_LOCAL_WRITE_LOCK = threading.Lock()


class DatabaseClient:
    """Abstracción unificada sobre `sqlite3` local y `libsql_client` remoto (Turso)."""

    def __init__(self, sqlite_path: Path | None = None, turso_url: str = "", turso_token: str = ""):
        self.turso_url = turso_url or get_secret("TURSO_URL")
        self.turso_token = turso_token or get_secret("TURSO_AUTH_TOKEN")
        self.use_turso = bool(self.turso_url and self.turso_token and sqlite_path is None)
        self.sqlite_path = sqlite_path or (DATA_DIR / "flaimage.db")
        self._turso_client: Any = None

        if self.use_turso:
            import libsql_client

            # `libsql://` usa WebSockets (Hrana), que los servidores actuales de Turso rechazan
            # con el cliente `libsql-client` (error 400 en el handshake). Por HTTPS funciona.
            http_url = self.turso_url.replace("libsql://", "https://", 1)
            self._turso_client = libsql_client.create_client_sync(
                url=http_url,
                auth_token=self.turso_token,
            )
        else:
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            self._configure_sqlite_pragmas()

    @property
    def backend_name(self) -> str:
        return "Turso (libSQL / SQLite Cloud)" if self.use_turso else f"SQLite Local ({self.sqlite_path.name})"

    def _configure_sqlite_pragmas(self) -> None:
        with sqlite3.connect(self.sqlite_path, timeout=15.0) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=5000;")

    @contextmanager
    def _sqlite_conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.sqlite_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
        """Ejecuta una sentencia INSERT/UPDATE/DELETE/DDL y retorna lastrowid o rowcount."""
        if self.use_turso:
            res = self._turso_client.execute(sql, list(params))
            return int(getattr(res, "last_insert_rowid", 0) or 0)

        with _LOCAL_WRITE_LOCK:
            with self._sqlite_conn() as conn:
                cur = conn.execute(sql, params)
                return int(cur.lastrowid or cur.rowcount or 0)

    def fetch_all(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
        """Ejecuta un SELECT y devuelve una lista de diccionarios columna -> valor."""
        if self.use_turso:
            rs = self._turso_client.execute(sql, list(params))
            cols = list(rs.columns)
            return [dict(zip(cols, row)) for row in rs.rows]

        with self._sqlite_conn() as conn:
            cur = conn.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def fetch_one(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> dict[str, Any] | None:
        """Ejecuta un SELECT y devuelve la primera fila como diccionario o `None`."""
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def init_schema(self) -> None:
        """Crea las tablas relacionales si no existen."""
        statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('Usuario', 'Aprobador')),
                accepted_ethics INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS images (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                original_prompt TEXT NOT NULL,
                enhanced_prompt TEXT NOT NULL,
                style_preset TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                aspect_ratio TEXT NOT NULL DEFAULT '1:1',
                encrypted_path TEXT NOT NULL,
                encrypted_b64 TEXT NOT NULL,
                image_sha256 TEXT NOT NULL,
                mime_type TEXT NOT NULL DEFAULT 'image/png',
                status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
                reviewer_id INTEGER,
                review_notes TEXT DEFAULT '',
                reviewed_at TEXT,
                llm_prompt_tokens INTEGER NOT NULL DEFAULT 0,
                llm_completion_tokens INTEGER NOT NULL DEFAULT 0,
                llm_total_tokens INTEGER NOT NULL DEFAULT 0,
                llm_cost_usd REAL NOT NULL DEFAULT 0.0,
                image_credits REAL NOT NULL DEFAULT 0.0,
                image_cost_usd REAL NOT NULL DEFAULT 0.0,
                total_cost_usd REAL NOT NULL DEFAULT 0.0,
                moderation_status TEXT NOT NULL DEFAULT 'passed',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (reviewer_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action_type TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                image_credits REAL NOT NULL DEFAULT 0.0,
                cost_usd REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                event_type TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'info',
                details TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """,
        ]
        for stmt in statements:
            self.execute(stmt)
