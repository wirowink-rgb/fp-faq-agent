import sqlite3
import os
from datetime import datetime


class Database:
    def __init__(self, db_path=None):
        # Default to same directory as this file
        if db_path is None:
            db_path = os.path.join(os.path.dirname(__file__), "faq_agent.db")
        self.db_path = db_path
        self.init_db()

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        """Create tables if they don't exist."""
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone_number TEXT    NOT NULL,
                    role        TEXT    NOT NULL,   -- 'cm' or 'assistant'
                    content     TEXT    NOT NULL,
                    timestamp   DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sessions (
                    phone_number  TEXT PRIMARY KEY,
                    cm_name       TEXT,
                    last_active   DATETIME,
                    message_count INTEGER DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone_number   TEXT,
                    inbound        TEXT,
                    classification TEXT,
                    faq_id         TEXT,
                    faq_hit        BOOLEAN DEFAULT 0,
                    response_sent  TEXT,
                    escalated      BOOLEAN DEFAULT 0,
                    timestamp      DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

    # ── Message memory ────────────────────────────────────────────────────────

    def store_message(self, phone_number: str, role: str, content: str):
        """Store a single message and update session metadata."""
        with self.get_connection() as conn:
            conn.execute(
                "INSERT INTO messages (phone_number, role, content) VALUES (?, ?, ?)",
                (phone_number, role, content)
            )
            conn.execute("""
                INSERT INTO sessions (phone_number, last_active, message_count)
                VALUES (?, ?, 1)
                ON CONFLICT(phone_number) DO UPDATE SET
                    last_active   = excluded.last_active,
                    message_count = message_count + 1
            """, (phone_number, datetime.now().isoformat()))
            conn.commit()

    def get_recent_messages(self, phone_number: str, limit: int = 10) -> list:
        """Return the last N messages for a phone number, oldest first."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT role, content, timestamp
                FROM messages
                WHERE phone_number = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (phone_number, limit)
            )
            rows = cursor.fetchall()
        # Reverse so oldest is first (better context for Claude)
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    # ── Session info ──────────────────────────────────────────────────────────

    def get_session(self, phone_number: str) -> dict | None:
        """Return session metadata for a phone number, or None if not found."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM sessions WHERE phone_number = ?",
                (phone_number,)
            )
            row = cursor.fetchone()
        return dict(row) if row else None

    def set_cm_name(self, phone_number: str, name: str):
        """Store the CM's name once we know it."""
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO sessions (phone_number, cm_name, last_active, message_count)
                VALUES (?, ?, ?, 0)
                ON CONFLICT(phone_number) DO UPDATE SET cm_name = excluded.cm_name
                """,
                (phone_number, name, datetime.now().isoformat())
            )
            conn.commit()

    # ── Interaction logging ───────────────────────────────────────────────────

    def log_interaction(
        self,
        phone_number: str,
        inbound: str,
        classification: str,
        response: str,
        faq_id: str = None,
        faq_hit: bool = False,
        escalated: bool = False
    ):
        """Log every interaction for review and future training data."""
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO logs
                    (phone_number, inbound, classification, faq_id, faq_hit, response_sent, escalated)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (phone_number, inbound, classification, faq_id, faq_hit, response, escalated)
            )
            conn.commit()

    # ── Review helpers ────────────────────────────────────────────────────────

    def get_recent_logs(self, limit: int = 50) -> list:
        """Pull recent logs for review — useful for spotting failures."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM logs
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,)
            )
            rows = cursor.fetchall()
        return [dict(r) for r in rows]

    def get_escalations(self, limit: int = 20) -> list:
        """Pull all escalated interactions so you know what to handle manually."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM logs
                WHERE escalated = 1
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,)
            )
            rows = cursor.fetchall()
        return [dict(r) for r in rows]
