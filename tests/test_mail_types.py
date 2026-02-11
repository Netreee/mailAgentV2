"""Tests for mail data types."""

from datetime import datetime
from mail_butler.core.mail_types import MailItem, MailAttachment


def test_mail_attachment_creation():
    """Test MailAttachment dataclass creation."""
    attachment = MailAttachment(
        filename="test.pdf",
        content_type="application/pdf",
        payload=b"test content",
    )
    assert attachment.filename == "test.pdf"
    assert attachment.content_type == "application/pdf"
    assert attachment.payload == b"test content"


def test_mail_item_creation():
    """Test MailItem dataclass creation."""
    now = datetime.now()
    item = MailItem(
        uid="123",
        uid_validity="456",
        message_id="<msg@example.com>",
        sender="sender@example.com",
        subject="Test Subject",
        date=now,
        text="Test body",
        attachments=[],
        fingerprint="abc123",
    )
    assert item.uid == "123"
    assert item.subject == "Test Subject"
    assert item.date == now


def test_mail_item_with_attachments():
    """Test MailItem with attachments."""
    attachment = MailAttachment(
        filename="test.pdf",
        content_type="application/pdf",
        payload=b"test",
    )
    item = MailItem(
        uid="123",
        uid_validity=None,
        message_id=None,
        sender="sender@example.com",
        subject="Test",
        date=None,
        text="",
        attachments=[attachment],
        fingerprint=None,
    )
    assert len(item.attachments) == 1
    assert item.attachments[0].filename == "test.pdf"
