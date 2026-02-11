"""Promo information extraction."""

import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

from openai import AsyncOpenAI

from mail_butler.config.models import LLMConfig
from mail_butler.core.attachment_parser import AttachmentParseResult
from mail_butler.core.mail_types import MailItem

LOGGER = logging.getLogger("mail_butler")


@dataclass(frozen=True)
class PromoMetadata:
    """Promotion metadata extracted from email."""

    is_promo: bool
    product: Optional[str]
    discount: Optional[str]
    valid_until: Optional[str]
    time_expression: Optional[str]

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "is_promo": self.is_promo,
            "product": self.product,
            "discount": self.discount,
            "valid_until": self.valid_until,
            "time_expression": self.time_expression,
        }


class PromoExtractor:
    """Extract promotion information from emails."""

    def __init__(self, llm_config: LLMConfig, timeout_seconds: int = 60) -> None:
        if timeout_seconds <= 0:
            raise ValueError("抽取超时必须为正整数")
        self._client = AsyncOpenAI(
            api_key=llm_config.api_key,
            base_url=llm_config.api_base,
            timeout=timeout_seconds,
        )
        self._model = llm_config.model

    async def extract(
        self, email: MailItem, attachments: list[AttachmentParseResult]
    ) -> PromoMetadata:
        """Extract promo metadata from email."""
        prompt = _build_prompt(email, attachments)
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {
                    "role": "system",
                    "content": "你是结构化信息抽取助手，必须严格输出 JSON 对象，不要输出其它文字。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or ""
        parsed = _parse_json(content)
        return _normalize_metadata(parsed)


def _build_prompt(email: MailItem, attachments: list[AttachmentParseResult]) -> str:
    """Build extraction prompt."""
    reference_time = email.date.isoformat() if email.date else ""
    subject = email.subject or ""
    body = (email.text or "").strip()
    body = body[:4000]

    attachment_texts: list[str] = []
    for attachment in attachments:
        if attachment.text:
            attachment_texts.append(f"{attachment.filename}: {attachment.text[:1500]}")
    attachment_block = "\n".join(attachment_texts)

    return (
        "请从邮件中抽取促销/折扣信息，并统一时间格式。\n"
        "如果是相对时间（今天/明天/本周五/今晚24点），请以参考时间为基准换算。\n"
        "输出 JSON，字段如下：\n"
        "{\n"
        '  "is_promo": true/false,\n'
        '  "product": "商品名称或服务",\n'
        '  "discount": "折扣描述，如25%或8折",\n'
        '  "valid_until": "ISO8601时间或null",\n'
        '  "time_expression": "原始时间表述或null"\n'
        "}\n"
        "规则：如果没有促销信息，is_promo=false，其它字段为null。\n"
        f"参考时间：{reference_time}\n"
        f"主题：{subject}\n"
        f"正文：{body}\n"
        f"附件内容：{attachment_block}\n"
    )


def _parse_json(content: str) -> Any:
    """Parse JSON from LLM response."""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    obj_start = content.find("{")
    obj_end = content.rfind("}")
    if obj_start >= 0 and obj_end > obj_start:
        return json.loads(content[obj_start : obj_end + 1])

    arr_start = content.find("[")
    arr_end = content.rfind("]")
    if arr_start >= 0 and arr_end > arr_start:
        return json.loads(content[arr_start : arr_end + 1])

    raise json.JSONDecodeError("无法解析抽取结果", content, 0)


def _normalize_metadata(data: Any) -> PromoMetadata:
    """Normalize extracted metadata."""
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise RuntimeError("抽取结果不是对象")

    def _get_text(key: str) -> Optional[str]:
        value = data.get(key)
        if value is None:
            return None
        if isinstance(value, str):
            return value.strip() or None
        return str(value)

    is_promo_value = data.get("is_promo")
    if isinstance(is_promo_value, str):
        normalized = is_promo_value.strip().lower()
        is_promo = normalized in {"true", "yes", "y", "是", "有"}
    else:
        is_promo = bool(is_promo_value)

    return PromoMetadata(
        is_promo=is_promo,
        product=_get_text("product"),
        discount=_get_text("discount"),
        valid_until=_get_text("valid_until"),
        time_expression=_get_text("time_expression"),
    )


def is_promo_extraction_enabled() -> bool:
    """Check if promo extraction is enabled."""
    value = os.getenv("PROMO_EXTRACT_ENABLED", "1").strip().lower()
    return value in {"1", "true", "yes", "on"}


def get_promo_extract_timeout() -> int:
    """Get promo extraction timeout."""
    value = os.getenv("PROMO_EXTRACT_TIMEOUT_SECONDS", "60")
    try:
        timeout = int(value)
    except ValueError as exc:
        raise ValueError("PROMO_EXTRACT_TIMEOUT_SECONDS 配置错误") from exc
    if timeout <= 0:
        raise ValueError("PROMO_EXTRACT_TIMEOUT_SECONDS 必须为正整数")
    return timeout
