"""Graphiti-compatible LLM client."""

import json
import logging
from typing import Any, get_args, get_origin

import openai
from pydantic import BaseModel

from graphiti_core.llm_client.openai_generic_client import (
    OpenAIGenericClient,
    DEFAULT_MODEL,
)
from graphiti_core.llm_client.errors import RateLimitError
from graphiti_core.llm_client.config import ModelSize
from graphiti_core.prompts.models import Message

LOGGER = logging.getLogger("mail_butler")


class CompatOpenAIGenericClient(OpenAIGenericClient):
    """Graphiti-compatible OpenAI client with enhanced JSON handling."""

    async def _generate_response(
        self,
        messages: list[Message],
        response_model: type[BaseModel] | None = None,
        max_tokens: int = 0,
        model_size: ModelSize = ModelSize.medium,
    ) -> dict[str, Any]:
        """Generate response with enhanced JSON normalization."""
        effective_max_tokens = max_tokens or self.max_tokens
        openai_messages: list[dict[str, Any]] = []
        for m in messages:
            m.content = self._clean_input(m.content)
            if m.role == "user":
                openai_messages.append({"role": "user", "content": m.content})
            elif m.role == "system":
                openai_messages.append({"role": "system", "content": m.content})

        try:
            response_format: dict[str, Any] = {"type": "json_object"}
            if response_model is not None:
                schema_name = getattr(response_model, "__name__", "structured_response")
                json_schema = response_model.model_json_schema()
                response_format = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "schema": json_schema,
                    },
                }

            response = await self.client.chat.completions.create(
                model=self.model or DEFAULT_MODEL,
                messages=openai_messages,
                temperature=self.temperature,
                max_tokens=effective_max_tokens,
                response_format=response_format,  # type: ignore[arg-type]
            )
            result = response.choices[0].message.content or ""
            parsed = self._parse_json(result)
            wrapped = self._normalize_response(parsed, response_model)
            if isinstance(wrapped, dict):
                return wrapped
            raise RuntimeError("模型返回的 JSON 类型不符合预期")
        except openai.RateLimitError as exc:
            raise RateLimitError from exc
        except Exception as exc:
            LOGGER.error("生成结构化 JSON 失败：%s", exc)
            raise

    @staticmethod
    def _normalize_response(parsed: Any, response_model: type[BaseModel] | None) -> Any:
        """Normalize response to match expected schema."""
        if response_model is None:
            if isinstance(parsed, list):
                return {"items": parsed}
            return parsed

        field_name, field_type = CompatOpenAIGenericClient._infer_single_field(response_model)
        if not field_name:
            if isinstance(parsed, list):
                return {"items": parsed}
            return parsed

        normalized = CompatOpenAIGenericClient._normalize_single_field(parsed, field_name, field_type)
        return normalized

    @staticmethod
    def _infer_single_field(response_model: type[BaseModel]) -> tuple[str, Any]:
        """Infer single field from response model."""
        fields = getattr(response_model, "model_fields", None)
        if fields and len(fields) == 1:
            name = next(iter(fields.keys()))
            return name, fields[name].annotation
        legacy_fields = getattr(response_model, "__fields__", None)
        if legacy_fields and len(legacy_fields) == 1:
            name = next(iter(legacy_fields.keys()))
            return name, legacy_fields[name].type_
        return "", None

    @staticmethod
    def _normalize_single_field(parsed: Any, field_name: str, field_type: Any) -> Any:
        """Normalize parsed data to match single field schema."""
        if isinstance(parsed, list):
            LOGGER.warning("模型返回列表，自动封装为字段：%s", field_name)
            value = CompatOpenAIGenericClient._normalize_field_value(parsed, field_name, field_type)
            return {field_name: value}

        if isinstance(parsed, dict):
            if field_name in parsed:
                value = CompatOpenAIGenericClient._normalize_field_value(
                    parsed.get(field_name), field_name, field_type
                )
                parsed[field_name] = value
                return parsed
            if len(parsed) == 1:
                only_value = next(iter(parsed.values()))
                value = CompatOpenAIGenericClient._normalize_field_value(
                    only_value, field_name, field_type
                )
                return {field_name: value}
            return parsed

        value = CompatOpenAIGenericClient._normalize_field_value(parsed, field_name, field_type)
        return {field_name: value}

    @staticmethod
    def _normalize_field_value(value: Any, field_name: str, field_type: Any) -> Any:
        """Normalize field value to match expected type."""
        if CompatOpenAIGenericClient._is_list_type(field_type):
            return CompatOpenAIGenericClient._normalize_list_value(value, field_name)
        if CompatOpenAIGenericClient._is_str_type(field_type):
            return CompatOpenAIGenericClient._normalize_str_value(value, field_name)
        return value

    @staticmethod
    def _normalize_list_value(value: Any, field_name: str) -> Any:
        """Normalize list value."""
        if isinstance(value, dict) and field_name in value:
            return value[field_name]
        if isinstance(value, list):
            if all(isinstance(item, dict) and field_name in item for item in value):
                merged: list[Any] = []
                for item in value:
                    inner = item.get(field_name)
                    if isinstance(inner, list):
                        merged.extend(inner)
                    elif inner is not None:
                        merged.append(inner)
                value = merged
            return CompatOpenAIGenericClient._sanitize_list_items(value, field_name)
        return [value]

    @staticmethod
    def _sanitize_list_items(items: Any, field_name: str) -> list[Any]:
        """Sanitize list items based on field name."""
        if not isinstance(items, list):
            return [items]
        if field_name == "edges":
            return CompatOpenAIGenericClient._filter_edges(items)
        if field_name == "extracted_entities":
            return CompatOpenAIGenericClient._filter_entities(items)
        return items

    @staticmethod
    def _filter_edges(items: list[Any]) -> list[dict[str, Any]]:
        """Filter and validate edge items."""
        cleaned: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            source_id = item.get("source_entity_id")
            target_id = item.get("target_entity_id")
            relation_type = item.get("relation_type")
            fact = item.get("fact")
            if source_id is None or target_id is None or not relation_type or not fact:
                LOGGER.warning("检测到无效关系边，已丢弃：%s", item)
                continue
            try:
                item["source_entity_id"] = int(source_id)
                item["target_entity_id"] = int(target_id)
            except (TypeError, ValueError):
                LOGGER.warning("关系边实体 ID 格式异常，已丢弃：%s", item)
                continue
            cleaned.append(item)
        return cleaned

    @staticmethod
    def _filter_entities(items: list[Any]) -> list[dict[str, Any]]:
        """Filter and validate entity items."""
        cleaned: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            entity_type_id = item.get("entity_type_id")
            if not name or entity_type_id is None:
                LOGGER.warning("检测到无效实体，已丢弃：%s", item)
                continue
            try:
                item["entity_type_id"] = int(entity_type_id)
            except (TypeError, ValueError):
                LOGGER.warning("实体类型 ID 格式异常，已丢弃：%s", item)
                continue
            cleaned.append(item)
        return cleaned

    @staticmethod
    def _normalize_str_value(value: Any, field_name: str) -> str:
        """Normalize string value."""
        if isinstance(value, dict):
            if field_name in value:
                return str(value[field_name])
            if len(value) == 1:
                return str(next(iter(value.values())))
            return json.dumps(value, ensure_ascii=False)
        if isinstance(value, list):
            if not value:
                return ""
            first = value[0]
            if isinstance(first, dict) and field_name in first:
                return str(first[field_name])
            if len(value) == 1:
                return str(first)
            return "\n".join([str(item) for item in value])
        return str(value)

    @staticmethod
    def _is_list_type(field_type: Any) -> bool:
        """Check if field type is a list."""
        origin = get_origin(field_type)
        return origin is list

    @staticmethod
    def _is_str_type(field_type: Any) -> bool:
        """Check if field type is a string."""
        if field_type is str:
            return True
        origin = get_origin(field_type)
        if origin is None:
            return False
        args = get_args(field_type)
        return str in args

    @staticmethod
    def _parse_json(text: str) -> Any:
        """Parse JSON from text."""
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        obj_start = text.find("{")
        obj_end = text.rfind("}")
        if obj_start >= 0 and obj_end > obj_start:
            try:
                return json.loads(text[obj_start : obj_end + 1])
            except json.JSONDecodeError:
                pass

        arr_start = text.find("[")
        arr_end = text.rfind("]")
        if arr_start >= 0 and arr_end > arr_start:
            return json.loads(text[arr_start : arr_end + 1])

        raise json.JSONDecodeError("无法解析 JSON", text, 0)
