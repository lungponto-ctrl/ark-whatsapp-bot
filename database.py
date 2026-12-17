import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from config import Config


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def hash_phone(phone: str) -> str:
    """Gera um identificador pseudonimizado para logs sem expor o número puro."""
    clean = "".join(ch for ch in (phone or "") if ch.isdigit())
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12]


class BotDatabase:
    def __init__(self, db_path=Config.DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS processed_messages (
                    wamid TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    phone TEXT PRIMARY KEY,
                    bot_enabled INTEGER NOT NULL DEFAULT 1,
                    opt_out INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (phone) REFERENCES conversations(phone) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_phone_id
                    ON messages(phone, id DESC);
                """
            )

    def is_duplicate_message(self, wamid: str) -> bool:
        if not wamid:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO processed_messages (wamid, created_at) VALUES (?, ?)",
                (wamid, _iso(_utcnow())),
            )
            return cur.rowcount == 0

    def ensure_conversation(self, phone: str):
        now = _iso(_utcnow())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (phone, bot_enabled, opt_out, updated_at)
                VALUES (?, 1, 0, ?)
                ON CONFLICT(phone) DO UPDATE SET updated_at = excluded.updated_at
                """,
                (phone, now),
            )

    def can_bot_reply(self, phone: str) -> bool:
        self.ensure_conversation(phone)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT bot_enabled, opt_out FROM conversations WHERE phone = ?",
                (phone,),
            ).fetchone()
            if not row:
                return False
            return bool(row["bot_enabled"]) and not bool(row["opt_out"])

    def set_bot_enabled(self, phone: str, enabled: bool):
        self.ensure_conversation(phone)
        with self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET bot_enabled = ?, updated_at = ? WHERE phone = ?",
                (1 if enabled else 0, _iso(_utcnow()), phone),
            )

    def set_opt_out(self, phone: str, opted_out: bool):
        self.ensure_conversation(phone)
        with self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET opt_out = ?, bot_enabled = ?, updated_at = ? WHERE phone = ?",
                (1 if opted_out else 0, 0 if opted_out else 1, _iso(_utcnow()), phone),
            )

    def delete_user_data(self, phone: str):
        """Permite atender pedido de exclusão de dados (privacidade/LGPD)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE phone = ?", (phone,))
            conn.execute("DELETE FROM conversations WHERE phone = ?", (phone,))

    def add_message(self, phone: str, role: str, content: str):
        self.ensure_conversation(phone)
        sanitized = (content or "").strip()[:2000]
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (phone, role, content, created_at) VALUES (?, ?, ?, ?)",
                (phone, role, sanitized, _iso(_utcnow())),
            )

    def get_recent_messages(self, phone: str, limit: int = Config.MAX_HISTORY_MESSAGES):
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content FROM messages
                WHERE phone = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (phone, limit),
            ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def purge_old_data(self, days: int = Config.DATA_RETENTION_DAYS):
        cutoff = _iso(_utcnow() - timedelta(days=days))
        with self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE created_at < ?", (cutoff,))
            conn.execute("DELETE FROM processed_messages WHERE created_at < ?", (cutoff,))