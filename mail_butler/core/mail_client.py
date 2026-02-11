"""IMAP mail client."""

import hashlib
import imaplib
import logging
import re
from email import message_from_bytes, policy
from email.header import decode_header
from email.message import Message
from email.utils import parsedate_to_datetime
from datetime import datetime
from typing import List, Optional

from mail_butler.core.mail_types import MailAttachment, MailItem

LOGGER = logging.getLogger("mail_butler")


def _decode_bytes(data: bytes) -> str:
    """Decode bytes with fallback encodings."""
    original_error = None
    for encoding in ("utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError as exc:
            if original_error is None:
                original_error = exc
            continue
    raise original_error


def _decode_fallback(data: bytes, original_error: Optional[Exception]) -> str:
    """Decode bytes with fallback encodings."""
    error = original_error
    for encoding in ("utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError as exc:
            if error is None:
                error = exc
            continue
    raise error


def _decode_bytes_with_charset(data: bytes, charset: Optional[str]) -> str:
    """Decode bytes with specified charset."""
    if charset:
        try:
            return data.decode(charset)
        except (LookupError, UnicodeDecodeError) as exc:
            LOGGER.warning("编码 %s 解码失败，尝试使用 UTF-8 或 GBK。", charset)
            return _decode_fallback(data, exc)
    return _decode_fallback(data, None)


def _decode_header_value(value: Optional[str]) -> str:
    """Decode email header value."""
    if not value:
        return ""
    if not isinstance(value, str):
        value = str(value)
    result: List[str] = []
    for part, charset in decode_header(value):
        if isinstance(part, bytes):
            result.append(_decode_bytes_with_charset(part, charset))
        else:
            result.append(part)
    return "".join(result)


def _normalize_text(text: Optional[str]) -> str:
    """Normalize text content."""
    if text is None:
        return ""
    if isinstance(text, bytes):
        return _decode_bytes(text).strip()
    return str(text).strip()


def _parse_message_date(value: Optional[str]) -> Optional[datetime]:
    """Parse email date header."""
    if not value:
        return None
    return parsedate_to_datetime(value)


def _fetch_uid_validity(client: imaplib.IMAP4_SSL) -> Optional[str]:
    """Fetch UIDVALIDITY from IMAP server."""
    status, data = client.status("INBOX", "(UIDVALIDITY)")
    if status != "OK":
        raise RuntimeError("无法获取 UIDVALIDITY")
    if not data or not data[0]:
        LOGGER.warning("未获取到 UIDVALIDITY，将仅使用 UID/Message-ID 去重。")
        return None
    match = re.search(br"UIDVALIDITY\s+(\d+)", data[0])
    if not match:
        LOGGER.warning("UIDVALIDITY 解析失败，将仅使用 UID/Message-ID 去重。")
        return None
    return match.group(1).decode()


def _extract_text_from_message(message: Message) -> str:
    """Extract text content from email message."""
    text_parts: List[str] = []
    html_parts: List[str] = []

    for part in message.walk():
        if part.is_multipart():
            continue
        content_disposition = part.get_content_disposition()
        if content_disposition == "attachment" or part.get_filename():
            continue
        content_type = part.get_content_type()
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        charset = part.get_content_charset()
        decoded = _decode_bytes_with_charset(payload, charset)
        if content_type == "text/plain":
            text_parts.append(decoded)
        elif content_type == "text/html":
            html_parts.append(decoded)

    if text_parts:
        return _normalize_text("\n".join(text_parts))
    if html_parts:
        return _normalize_text("\n".join(html_parts))
    return ""


def _extract_attachments_from_message(message: Message) -> List[MailAttachment]:
    """Extract attachments from email message."""
    attachments: List[MailAttachment] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        content_disposition = part.get_content_disposition()
        filename = part.get_filename()
        if content_disposition != "attachment" and not filename:
            continue
        payload = part.get_payload(decode=True) or b""
        decoded_name = _decode_header_value(filename) if filename else "未命名附件"
        content_type = part.get_content_type() or "application/octet-stream"
        attachments.append(
            MailAttachment(
                filename=decoded_name,
                content_type=content_type,
                payload=payload,
            )
        )
    return attachments


def _compute_fingerprint_from_fields(
    sender: str, subject: str, date: Optional[datetime], text: str, message_id: Optional[str]
) -> str:
    """Compute fingerprint from email fields."""
    date_text = date.isoformat() if date else ""
    base = "\n".join([sender, subject, date_text, message_id or "", text[:4000]])
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


class MailClient:
    """IMAP mail client."""

    def __init__(
        self,
        server: str,
        user: str,
        password: str,
        port: Optional[int] = None,
        backend: Optional[str] = None,
    ) -> None:
        self.server = server
        self.user = user
        self.password = password
        self.port = port
        self.backend = (backend or "imaplib").lower()

    def fetch_recent_emails(
        self, limit: int = 10, include_attachments: bool = False
    ) -> List[MailItem]:
        """Fetch recent emails from IMAP server."""
        if limit <= 0:
            raise ValueError("数量必须为正整数")

        if self.backend == "imaplib":
            return self._fetch_with_imaplib(limit, include_attachments)
        if self.backend == "imap_tools":
            return self._fetch_with_imap_tools(limit, include_attachments)
        raise RuntimeError(f"不支持的邮箱后端：{self.backend}")

    def _fetch_with_imaplib(self, limit: int, include_attachments: bool) -> List[MailItem]:
        """Fetch emails using imaplib."""
        emails: List[MailItem] = []
        if self.port:
            client = imaplib.IMAP4_SSL(self.server, self.port)
        else:
            client = imaplib.IMAP4_SSL(self.server)

        logged_in = False
        try:
            client.login(self.user, self.password)
            logged_in = True
            select_status, _ = client.select("INBOX")
            if select_status != "OK":
                raise RuntimeError("无法选择收件箱")
            uid_validity = _fetch_uid_validity(client)

            search_status, data = client.uid("search", None, "ALL")
            if search_status != "OK":
                raise RuntimeError("无法搜索邮件")
            if not data or not data[0]:
                return []

            uids = data[0].split()
            recent_uids = list(reversed(uids[-limit:]))
            for uid in recent_uids:
                fetch_status, msg_data = client.uid("fetch", uid, "(RFC822)")
                if fetch_status != "OK":
                    raise RuntimeError("无法拉取邮件内容")
                message_bytes = None
                for item in msg_data:
                    if isinstance(item, tuple):
                        message_bytes = item[1]
                        break
                if not message_bytes:
                    raise RuntimeError("邮件内容为空")

                message = message_from_bytes(message_bytes, policy=policy.default)
                sender = _decode_header_value(message.get("From"))
                subject = _decode_header_value(message.get("Subject"))
                date = _parse_message_date(message.get("Date"))
                message_id = _decode_header_value(message.get("Message-ID"))
                if not message_id:
                    message_id = None
                text = _extract_text_from_message(message)
                attachments = (
                    _extract_attachments_from_message(message) if include_attachments else []
                )
                fingerprint = hashlib.sha256(message_bytes).hexdigest()
                emails.append(
                    MailItem(
                        uid=uid.decode() if isinstance(uid, bytes) else str(uid),
                        uid_validity=uid_validity,
                        message_id=message_id,
                        sender=sender,
                        subject=subject,
                        date=date,
                        text=text,
                        attachments=attachments,
                        fingerprint=fingerprint,
                    )
                )
        finally:
            if logged_in:
                client.logout()
        return emails

    def _fetch_with_imap_tools(self, limit: int, include_attachments: bool) -> List[MailItem]:
        """Fetch emails using imap_tools."""
        from imap_tools import MailBox

        emails: List[MailItem] = []
        if self.port:
            mailbox = MailBox(self.server, port=self.port)
        else:
            mailbox = MailBox(self.server)

        with mailbox.login(self.user, self.password, initial_folder="INBOX") as inbox:
            for message in inbox.fetch(limit=limit, reverse=True):
                sender = _decode_header_value(message.from_)
                subject = _decode_header_value(message.subject)
                text = _normalize_text(message.text)
                message_id = None
                if hasattr(message, "message_id"):
                    message_id = message.message_id
                if not message_id and hasattr(message, "headers") and message.headers:
                    message_id = message.headers.get("Message-ID")
                attachments: List[MailAttachment] = []
                if include_attachments:
                    for attachment in message.attachments:
                        attachments.append(
                            MailAttachment(
                                filename=attachment.filename or "未命名附件",
                                content_type=attachment.content_type or "application/octet-stream",
                                payload=attachment.payload,
                            )
                        )
                fingerprint = _compute_fingerprint_from_fields(
                    sender, subject, message.date, text, message_id
                )
                emails.append(
                    MailItem(
                        uid=message.uid,
                        uid_validity=None,
                        message_id=_decode_header_value(message_id) or None,
                        sender=sender,
                        subject=subject,
                        date=message.date,
                        text=text,
                        attachments=attachments,
                        fingerprint=fingerprint,
                    )
                )
        return emails
