"""Ingest emails to graph command."""

import asyncio
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, List

from mail_butler.config import load_config, load_graphiti_config, load_mail_accounts
from mail_butler.core.attachment_parser import AttachmentParser, AttachmentParseResult
from mail_butler.core.ingest_state import IngestState
from mail_butler.core.mail_client import MailClient
from mail_butler.core.mail_types import MailItem
from mail_butler.graph.engine import GraphitiEngine
from mail_butler.llm.extractor import PromoExtractor, is_promo_extraction_enabled, get_promo_extract_timeout
from mail_butler.utils.logging import setup_logging

LOGGER = logging.getLogger("mail_butler")


def _parse_ingest_limit() -> int:
    """Parse ingest limit from environment."""
    value = os.getenv("INGEST_LIMIT", "10")
    try:
        limit = int(value)
    except ValueError as exc:
        raise ValueError(f"入库数量配置错误：{value}") from exc
    if limit <= 0:
        raise ValueError("入库数量必须为正整数")
    return limit


def _get_ingest_timeout() -> int:
    """Get ingest timeout from environment."""
    try:
        timeout = int(os.getenv("INGEST_TIMEOUT_SECONDS", "60"))
    except ValueError as exc:
        raise ValueError("入库超时配置错误") from exc
    if timeout <= 0:
        raise ValueError("入库超时必须为正整数")
    return timeout


def _get_ingest_workers() -> int:
    """Get ingest workers from environment."""
    try:
        workers = int(os.getenv("INGEST_WORKERS", "1"))
    except ValueError as exc:
        raise ValueError("入库并发配置错误") from exc
    if workers <= 0:
        raise ValueError("入库并发必须为正整数")
    return workers


def _is_force_ingest() -> bool:
    """Check if force ingest is enabled."""
    return os.getenv("INGEST_FORCE", "0").strip().lower() in {"1", "true", "yes", "on"}


def _get_failed_path() -> str:
    """Get failed ingest path."""
    return os.getenv("FAILED_INGEST_PATH", "failed_ingest.jsonl")


_EXPIRY_KEYWORDS = (
    "截止",
    "到期",
    "结束",
    "失效",
    "有效期",
    "促销",
    "折扣",
    "优惠",
    "Steam",
    "STEAM",
    "Sale",
    "sale",
)

_DATE_TIME_PATTERN = re.compile(
    r"(?P<year>20\d{2})[年/\-.](?P<month>\d{1,2})[月/\-.](?P<day>\d{1,2})[日号]?[\s\u3000]*(?P<hour>\d{1,2})[:：](?P<minute>\d{1,2})"
)
_DATE_PATTERN = re.compile(
    r"(?P<year>20\d{2})[年/\-.](?P<month>\d{1,2})[月/\-.](?P<day>\d{1,2})[日号]?"
)


def _collect_expiry_text(email: MailItem, attachments: List[AttachmentParseResult]) -> str:
    """Collect text for expiry detection."""
    parts = [email.subject, email.text]
    for attachment in attachments:
        if attachment.text:
            parts.append(attachment.text[:1000])
    return "\n".join([part for part in parts if part])


def _infer_valid_until(text: str) -> Optional[datetime]:
    """Infer valid_until date from text."""
    if not any(keyword in text for keyword in _EXPIRY_KEYWORDS):
        return None

    match = _DATE_TIME_PATTERN.search(text)
    if match:
        try:
            return datetime(
                int(match.group("year")),
                int(match.group("month")),
                int(match.group("day")),
                int(match.group("hour")),
                int(match.group("minute")),
            )
        except ValueError:
            return None

    match = _DATE_PATTERN.search(text)
    if not match:
        return None

    try:
        return datetime(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day")),
            23,
            59,
        )
    except ValueError:
        return None


def _parse_attachments(
    parser: AttachmentParser,
    email: MailItem,
) -> List[AttachmentParseResult]:
    """Parse email attachments."""
    if not email.attachments:
        return []
    return parser.parse_attachments(email.attachments)


def _build_failed_record(account_label: str, email: MailItem, reason: str) -> dict:
    """Build failed ingest record."""
    return {
        "account": account_label,
        "uid": email.uid,
        "uid_validity": email.uid_validity,
        "message_id": email.message_id,
        "subject": email.subject,
        "date": email.date.isoformat() if email.date else None,
        "reason": reason,
    }


def _parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    """Parse ISO datetime string."""
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text.replace("Z", "+00:00")
    if len(text) == 10:
        text = text + "T23:59:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


async def _run_ingest(limit: int, force: bool) -> None:
    """Run the ingest process."""
    log_file = setup_logging()
    config = load_config()
    graphiti_config = load_graphiti_config()
    ingest_state = IngestState.from_env()

    ingest_timeout = _get_ingest_timeout()
    ingest_workers = _get_ingest_workers()
    failed_path = Path(_get_failed_path())

    attachment_parser = AttachmentParser(config.llm, vision_enabled=config.vision_enabled)
    promo_extractor = None
    if is_promo_extraction_enabled():
        promo_extractor = PromoExtractor(config.llm, timeout_seconds=get_promo_extract_timeout())
    mail_accounts = load_mail_accounts()
    if not mail_accounts:
        mail_accounts = [config.mail]

    account_emails: List[tuple] = []
    total_emails = 0
    for account in mail_accounts:
        account_label = account.label or account.user
        LOGGER.info("开始拉取账号：%s", account_label)
        mail_client = MailClient(
            account.server,
            account.user,
            account.password,
            port=account.port,
            backend=account.backend,
        )
        emails = mail_client.fetch_recent_emails(limit=limit, include_attachments=True)
        account_emails.append((account, emails))
        total_emails += len(emails)

    if total_emails == 0:
        summary = f"未找到任何邮件，详情已写入日志：{log_file}"
        print(summary)
        LOGGER.info(summary)
        return

    engine = GraphitiEngine(graphiti_config, config.neo4j)
    try:
        await engine.initialize()
        queue: asyncio.Queue = asyncio.Queue()
        ingest_lock = asyncio.Lock()
        failed_lock = asyncio.Lock()

        async def worker(worker_id: int) -> None:
            while True:
                item = await queue.get()
                try:
                    if item is None:
                        return
                    account_label, email, index = item
                    parsed_attachments = _parse_attachments(attachment_parser, email)
                    promo_metadata = None
                    valid_until_from_llm = None
                    if promo_extractor:
                        promo = await promo_extractor.extract(email, parsed_attachments)
                        promo_metadata = promo.to_dict()
                        valid_until_from_llm = _parse_iso_datetime(promo.valid_until)
                    expiry_text = _collect_expiry_text(email, parsed_attachments)
                    valid_until = valid_until_from_llm or _infer_valid_until(expiry_text)
                    LOGGER.info("Worker %s 开始处理账号 %s 的第 %s 封邮件", worker_id, account_label, index)
                    try:
                        await asyncio.wait_for(
                            engine.ingest_email(
                                email,
                                parsed_attachments,
                                valid_until,
                                account_label=account_label,
                                promo_metadata=promo_metadata,
                            ),
                            timeout=ingest_timeout,
                        )
                    except TimeoutError:
                        record = _build_failed_record(account_label, email, "TimeoutError")
                        async with failed_lock:
                            with failed_path.open("a", encoding="utf-8") as handle:
                                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                        LOGGER.warning("账号 %s 邮件入库超时，已记录失败项。", account_label)
                        continue
                    async with ingest_lock:
                        ingest_state.mark_ingested(account_label, email)
                finally:
                    queue.task_done()

        async with asyncio.TaskGroup() as task_group:
            for worker_id in range(1, ingest_workers + 1):
                task_group.create_task(worker(worker_id))

            for account, emails in account_emails:
                account_label = account.label or account.user
                if not emails:
                    LOGGER.info("账号 %s 未找到邮件，跳过入库。", account_label)
                    continue
                for index, email in enumerate(emails, start=1):
                    if not force and not ingest_state.should_ingest(account_label, email):
                        continue
                    await queue.put((account_label, email, index))

            for _ in range(ingest_workers):
                await queue.put(None)
    finally:
        await engine.close()

    summary = f"已写入 {total_emails} 封邮件到 Graphiti 图谱，详情已写入日志：{log_file}"
    print(summary)
    LOGGER.info(summary)


def run(limit: int = 10, force: bool = False) -> None:
    """Ingest emails to the knowledge graph."""
    if limit <= 0:
        limit = _parse_ingest_limit()
    if not force:
        force = _is_force_ingest()
    asyncio.run(_run_ingest(limit, force))
