"""Graphiti knowledge graph engine."""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List, Dict, Any

from graphiti_core import Graphiti
from graphiti_core.nodes import EpisodeType
from graphiti_core.llm_client.config import LLMConfig as GraphitiLLMConfig
from graphiti_core.embedder.openai import OpenAIEmbedderConfig
from graphiti_core.cross_encoder.openai_reranker_client import OpenAIRerankerClient
from openai import AsyncOpenAI

from mail_butler.config.models import GraphitiConfig, Neo4jConfig
from mail_butler.core.attachment_parser import AttachmentParseResult
from mail_butler.core.mail_types import MailItem
from mail_butler.graph.compat_llm import CompatOpenAIGenericClient
from mail_butler.graph.compat_embedder import BatchedOpenAIEmbedder

LOGGER = logging.getLogger("mail_butler")


@dataclass(frozen=True)
class EpisodePayload:
    """Payload for Graphiti episode."""

    name: str
    body: str
    reference_time: datetime
    valid_until: Optional[datetime]


def _truncate_text(text: str, limit: int) -> str:
    """Truncate text to limit."""
    if len(text) <= limit:
        return text
    return text[:limit]


def build_episode_payload(
    email: MailItem,
    attachments: List[AttachmentParseResult],
    valid_until: Optional[datetime],
    account_label: Optional[str] = None,
    promo_metadata: Optional[Dict[str, Any]] = None,
) -> EpisodePayload:
    """Build episode payload from email data."""
    if email.date is None:
        raise RuntimeError("邮件缺少时间，无法入库")

    email_id = email.uid or f"{email.sender}|{email.subject}|{email.date}"
    title = email.subject or "无标题"
    date_text = email.date.strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        f"邮件编号：{email_id}",
        f"邮箱账号：{account_label}" if account_label else "邮箱账号：未知",
        f"发件人：{email.sender}",
        f"标题：{title}",
        f"时间：{date_text}",
        "正文：",
        email.text or "（空）",
    ]
    if attachments:
        lines.append("附件内容：")
        for attachment in attachments:
            lines.append(f"附件：{attachment.filename} 类型：{attachment.content_type}")
            lines.append(_truncate_text(attachment.text, 2000))

    if promo_metadata:
        lines.append("促销结构化信息：")
        is_promo = promo_metadata.get("is_promo")
        promo_flag = "是" if is_promo else "否"
        lines.append(f"促销标记：{promo_flag}")
        lines.append(f"商品：{promo_metadata.get('product') or ''}")
        lines.append(f"折扣：{promo_metadata.get('discount') or ''}")
        lines.append(f"有效期至：{promo_metadata.get('valid_until') or ''}")
        lines.append(f"时间原文：{promo_metadata.get('time_expression') or ''}")

    if valid_until:
        lines.append(f"有效期至：{valid_until.isoformat()}")

    body = "\n".join(lines)
    name = f"邮件:{title}"
    return EpisodePayload(
        name=name,
        body=_truncate_text(body, 12000),
        reference_time=email.date,
        valid_until=valid_until,
    )


class GraphitiEngine:
    """Graphiti knowledge graph engine."""

    def __init__(self, graphiti_config: GraphitiConfig, neo4j_config: Neo4jConfig) -> None:
        llm_config = GraphitiLLMConfig(
            api_key=graphiti_config.api_key,
            model=graphiti_config.model,
            small_model=graphiti_config.small_model,
            base_url=graphiti_config.api_base,
            temperature=0,
        )
        embedder_config = OpenAIEmbedderConfig(
            api_key=graphiti_config.embedding_api_key,
            embedding_model=graphiti_config.embedding_model,
            embedding_dim=graphiti_config.embedding_dim,
            base_url=graphiti_config.embedding_api_base,
        )
        llm_async_client = AsyncOpenAI(
            api_key=graphiti_config.api_key,
            base_url=graphiti_config.api_base,
            timeout=graphiti_config.llm_timeout_seconds,
        )
        embedding_async_client = AsyncOpenAI(
            api_key=graphiti_config.embedding_api_key,
            base_url=graphiti_config.embedding_api_base,
            timeout=graphiti_config.embedding_timeout_seconds,
        )
        llm_client = CompatOpenAIGenericClient(config=llm_config, client=llm_async_client)
        embedder = BatchedOpenAIEmbedder(
            config=embedder_config,
            client=embedding_async_client,
            batch_size=graphiti_config.embedding_batch_size,
        )
        cross_encoder = OpenAIRerankerClient(client=llm_async_client, config=llm_config)

        self._graphiti = Graphiti(
            uri=neo4j_config.uri,
            user=neo4j_config.user,
            password=neo4j_config.password,
            llm_client=llm_client,
            embedder=embedder,
            cross_encoder=cross_encoder,
        )
        self._group_id = graphiti_config.group_id
        self._init_schema = graphiti_config.init_schema

    async def initialize(self) -> None:
        """Initialize Graphiti indices and constraints."""
        if self._init_schema:
            LOGGER.info("开始初始化 Graphiti 索引与约束。")
            await self._graphiti.build_indices_and_constraints()
            LOGGER.info("Graphiti 索引与约束初始化完成。")

    async def close(self) -> None:
        """Close Graphiti connection."""
        await self._graphiti.close()

    async def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search the knowledge graph."""
        if not query:
            raise ValueError("查询内容不能为空")
        group_ids = [self._group_id] if self._group_id else None
        edges = await self._graphiti.search(query=query, group_ids=group_ids, num_results=limit)
        return [self._serialize_edge(edge) for edge in edges]

    async def ingest_email(
        self,
        email: MailItem,
        attachments: List[AttachmentParseResult],
        valid_until: Optional[datetime],
        account_label: Optional[str] = None,
        promo_metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Ingest email into the knowledge graph."""
        payload = build_episode_payload(email, attachments, valid_until, account_label, promo_metadata)

        instructions = "请严格输出符合 Schema 的 JSON，实体必须包含 name 字段。"
        if payload.valid_until:
            instructions = (
                instructions + " 文本中包含有效期，请抽取并在相关实体上标记有效期时间。"
            )
        if promo_metadata:
            instructions = (
                instructions
                + " 文本包含促销结构化信息，请在对应实体 attributes 中写入 discount/valid_until/product 字段。"
            )

        kwargs = {
            "name": payload.name,
            "episode_body": payload.body,
            "source": EpisodeType.text,
            "source_description": "邮件",
            "reference_time": payload.reference_time,
            "custom_extraction_instructions": instructions,
        }
        if self._group_id:
            kwargs["group_id"] = self._group_id
        if payload.valid_until:
            LOGGER.info("已在文本中标注有效期，并提供抽取提示。")

        await self._graphiti.add_episode(**kwargs)

    @staticmethod
    def _serialize_edge(edge) -> Dict[str, Any]:
        """Serialize edge to dictionary."""
        return {
            "事实": edge.fact,
            "关系": edge.name,
            "来源节点": edge.source_node_uuid,
            "目标节点": edge.target_node_uuid,
            "开始时间": edge.valid_at.isoformat() if edge.valid_at else None,
            "结束时间": edge.invalid_at.isoformat() if edge.invalid_at else None,
            "创建时间": edge.created_at.isoformat() if edge.created_at else None,
            "失效时间": edge.expired_at.isoformat() if edge.expired_at else None,
            "属性": edge.attributes,
        }
