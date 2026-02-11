"""Fetch emails command."""

import logging

from mail_butler.config import load_config, load_mail_accounts
from mail_butler.core.mail_client import MailClient
from mail_butler.utils.logging import setup_logging

LOGGER = logging.getLogger("mail_butler")


def _log_emails(emails, account_label: str) -> None:
    """Log fetched emails."""
    if not emails:
        LOGGER.info("账号 %s 未找到任何邮件。", account_label)
        return

    LOGGER.info("账号 %s 已获取最近 %s 封邮件：", account_label, len(emails))
    for index, email in enumerate(emails, start=1):
        date_text = email.date.strftime("%Y-%m-%d %H:%M:%S") if email.date else ""
        LOGGER.info("第 %s 封", index)
        LOGGER.info("发件人：%s", email.sender)
        LOGGER.info("时间：%s", date_text)
        LOGGER.info("标题：%s", email.subject)
        LOGGER.info("正文：%s", email.text[:200] if email.text else "")
        LOGGER.info("--------------------")


def run(limit: int = 10) -> None:
    """Fetch recent emails from all configured accounts."""
    log_file = setup_logging()
    config = load_config()
    accounts = load_mail_accounts()
    if not accounts:
        accounts = [config.mail]

    total = 0
    for account in accounts:
        label = account.label or account.user
        LOGGER.info("开始拉取账号：%s", label)
        client = MailClient(
            account.server,
            account.user,
            account.password,
            port=account.port,
            backend=account.backend,
        )
        emails = client.fetch_recent_emails(limit=limit)
        _log_emails(emails, label)
        total += len(emails)

    summary = f"已拉取 {total} 封邮件（{len(accounts)} 个账号），详情已写入日志：{log_file}"
    print(summary)
    LOGGER.info(summary)
