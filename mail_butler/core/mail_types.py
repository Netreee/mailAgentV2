"""Mail data types."""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional


@dataclass(frozen=True)
class MailAttachment:
    """Email attachment data."""

    filename: str
    content_type: str
    payload: bytes


@dataclass(frozen=True)
class MailItem:
    """Email item data."""

    uid: Optional[str]
    uid_validity: Optional[str]
    message_id: Optional[str]
    sender: str
    subject: str
    date: Optional[datetime]
    text: str
    attachments: List[MailAttachment]
    fingerprint: Optional[str]
