"""Vision LLM client."""

import base64
import os
from dataclasses import dataclass
from typing import Any, Dict, List

from litellm import completion
from openai import OpenAI

from mail_butler.config.models import LLMConfig


@dataclass(frozen=True)
class VisionClient:
    """Client for vision model operations."""

    config: LLMConfig
    timeout: int = 60
    api_mode: str = ""

    def describe_image(self, image_bytes: bytes, content_type: str = "image/png") -> str:
        """Describe image content."""
        if self._use_responses_api():
            return self._describe_image_with_responses(image_bytes, content_type)
        return self._describe_image_with_chat(image_bytes, content_type)

    def ocr_image(self, image_bytes: bytes, content_type: str = "image/png") -> str:
        """Extract text from image."""
        if self._use_responses_api():
            return self._ocr_image_with_responses(image_bytes, content_type)
        return self._ocr_image_with_chat(image_bytes, content_type)

    def _describe_image_with_chat(self, image_bytes: bytes, content_type: str) -> str:
        """Describe image using chat API."""
        data_url = self._to_data_url(image_bytes, content_type)
        messages = [
            {"role": "system", "content": "你是严谨的图像分析助手，必须用中文输出。"},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请详细描述图像内容，包含关键信息与文字。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        response = completion(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            messages=messages,
            temperature=0,
            timeout=self.timeout,
        )
        return self._extract_text(response)

    def _ocr_image_with_chat(self, image_bytes: bytes, content_type: str) -> str:
        """OCR image using chat API."""
        data_url = self._to_data_url(image_bytes, content_type)
        messages = [
            {"role": "system", "content": "你是严谨的文字识别助手，必须用中文输出。"},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请逐字提取图像中的文字，保持原有行序与标点。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        response = completion(
            model=self.config.model,
            api_base=self.config.api_base,
            api_key=self.config.api_key,
            messages=messages,
            temperature=0,
            timeout=self.timeout,
        )
        return self._extract_text(response)

    def _describe_image_with_responses(self, image_bytes: bytes, content_type: str) -> str:
        """Describe image using responses API."""
        data_url = self._to_data_url(image_bytes, content_type)
        prompt = "你是严谨的图像分析助手，必须用中文输出。请详细描述图像内容，包含关键信息与文字。"
        response = self._responses_create(prompt, data_url)
        return self._extract_responses_text(response)

    def _ocr_image_with_responses(self, image_bytes: bytes, content_type: str) -> str:
        """OCR image using responses API."""
        data_url = self._to_data_url(image_bytes, content_type)
        prompt = "你是严谨的文字识别助手，必须用中文输出。请逐字提取图像中的文字，保持原有行序与标点。"
        response = self._responses_create(prompt, data_url)
        return self._extract_responses_text(response)

    def _responses_create(self, prompt: str, data_url: str):
        """Create response using responses API."""
        client = OpenAI(api_key=self.config.api_key, base_url=self.config.api_base)
        return client.responses.create(
            model=self.config.model,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": data_url},
                    ],
                }
            ],
        )

    def _use_responses_api(self) -> bool:
        """Check if responses API should be used."""
        if self.api_mode:
            return self.api_mode.strip().lower() == "responses"
        env_mode = os.getenv("VISION_API_MODE")
        if env_mode:
            return env_mode.strip().lower() == "responses"
        return "ark" in (self.config.api_base or "").lower()

    @staticmethod
    def _to_data_url(image_bytes: bytes, content_type: str) -> str:
        """Convert image bytes to data URL."""
        encoded = base64.b64encode(image_bytes).decode("utf-8")
        return f"data:{content_type};base64,{encoded}"

    @staticmethod
    def _extract_text(response: Dict[str, Any]) -> str:
        """Extract text from chat response."""
        choices: List[Dict[str, Any]] = response.get("choices", [])
        if not choices:
            raise RuntimeError("模型返回内容为空")
        message = choices[0].get("message")
        if not message:
            raise RuntimeError("模型响应结构异常")
        content = message.get("content")
        if not content:
            raise RuntimeError("模型未返回文本内容")
        return str(content).strip()

    @staticmethod
    def _extract_responses_text(response) -> str:
        """Extract text from responses API response."""
        text = getattr(response, "output_text", None)
        if text:
            return str(text).strip()
        output = getattr(response, "output", None)
        if not output:
            raise RuntimeError("模型返回内容为空")
        for item in output:
            content = getattr(item, "content", None) or item.get("content")
            if not content:
                continue
            for part in content:
                part_type = getattr(part, "type", None) or part.get("type")
                if part_type in {"output_text", "text"}:
                    value = getattr(part, "text", None) or part.get("text")
                    if value:
                        return str(value).strip()
        raise RuntimeError("模型未返回文本内容")
