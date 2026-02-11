"""Ingest state management for idempotent processing."""

import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from mail_butler.core.mail_types import MailItem

LOGGER = logging.getLogger("mail_butler")


@dataclass(frozen=True)
class IngestKey:
    """Unique key for identifying an email."""

    value: str


class IngestState:
    """SQLite-based state tracking for email ingestion."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    @staticmethod
    def _default_path() -> Path:
        """Get default database path."""
        return Path(__file__).resolve().parent.parent.parent / "data" / ".mail_state.sqlite"

    @classmethod
    def from_env(cls) -> "IngestState":
        """Create instance from environment variable."""
        value = os.getenv("INGEST_STATE_DB")
        if value:
            return cls(Path(value))
        return cls(cls._default_path())

    def should_ingest(self, account_label: str, email: MailItem) -> bool:
        """Check if email should be ingested."""
        ingest_key = self._build_key(email)
        with self._connect() as conn:
            cursor = conn.execute(
                "SELECT 1 FROM ingested_emails WHERE account_label=? AND ingest_key=?",
                (account_label, ingest_key.value),
            )
            exists = cursor.fetchone() is not None
        if exists:
            LOGGER.info("账号 %s 已处理过邮件，跳过：%s", account_label, ingest_key.value)
            return False
        return True

    def mark_ingested(self, account_label: str, email: MailItem) -> None:
        """Mark email as ingested."""
        ingest_key = self._build_key(email)
        now = datetime.now().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ingested_emails (
                    account_label,
                    ingest_key,
                    uid,
                    uid_validity,
                    message_id,
                    subject,
                    date,
                    fingerprint,
                    ingested_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account_label,
                    ingest_key.value,
                    email.uid,
                    email.uid_validity,
                    email.message_id,
                    email.subject,
                    email.date.isoformat() if email.date else None,
                    email.fingerprint,
                    now,
                ),
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        """Connect to SQLite database."""
        return sqlite3.connect(self.db_path)

    def _ensure_schema(self) -> None:
        """Ensure database schema exists."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ingested_emails (
                    account_label TEXT NOT NULL,
                    ingest_key TEXT NOT NULL,
                    uid TEXT,
                    uid_validity TEXT,
                    message_id TEXT,
                    subject TEXT,
                    date TEXT,
                    fingerprint TEXT,
                    ingested_at TEXT NOT NULL,
                    PRIMARY KEY (account_label, ingest_key)
                )
                """
            )
            conn.commit()

    @staticmethod
    def _build_key(email: MailItem) -> IngestKey:
        """Build unique key for email."""
        if email.uid and email.uid_validity:
            return IngestKey(f"uid:{email.uid_validity}:{email.uid}")
        if email.uid:
            return IngestKey(f"uid:{email.uid}")
        if email.message_id:
            return IngestKey(f"msgid:{email.message_id}")
        if email.fingerprint:
            return IngestKey(f"hash:{email.fingerprint}")
        raise RuntimeError("无法生成邮件唯一键")
