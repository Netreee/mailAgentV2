"""Attachment parsing utilities."""

import io
import logging
import mimetypes
import os
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import List

import fitz
from unstructured.partition.auto import partition

from mail_butler.config.models import LLMConfig
from mail_butler.core.mail_types import MailAttachment
from mail_butler.llm.vision import VisionClient

LOGGER = logging.getLogger("mail_butler")


@dataclass(frozen=True)
class AttachmentParseResult:
    """Result of attachment parsing."""

    filename: str
    content_type: str
    text: str
    parser: str


class AttachmentParser:
    """Parser for email attachments."""

    def __init__(self, llm_config: LLMConfig, vision_enabled: bool = True) -> None:
        self.vision_client = VisionClient(llm_config)
        self.vision_enabled = vision_enabled
        self.zip_enabled = os.getenv("ZIP_EXTRACT_ENABLED", "1").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        self.zip_max_files = self._read_int("ZIP_MAX_FILES", 20)
        self.zip_max_bytes = self._read_int("ZIP_MAX_BYTES", 20 * 1024 * 1024)

    def parse_attachments(self, attachments: List[MailAttachment]) -> List[AttachmentParseResult]:
        """Parse multiple attachments."""
        results: List[AttachmentParseResult] = []
        for attachment in attachments:
            if not attachment.payload:
                raise RuntimeError(f"附件为空：{attachment.filename}")
            result = self._parse_attachment(attachment)
            results.append(result)
        return results

    def _parse_attachment(self, attachment: MailAttachment) -> AttachmentParseResult:
        """Parse a single attachment."""
        filename = attachment.filename
        content_type = (attachment.content_type or "").lower()

        if content_type == "application/pdf" or filename.lower().endswith(".pdf"):
            text = self._parse_pdf(attachment.payload)
            return AttachmentParseResult(
                filename=filename,
                content_type=attachment.content_type,
                text=text,
                parser="pdf",
            )

        if content_type.startswith("image/"):
            if not self.vision_enabled:
                LOGGER.warning("视觉能力已关闭，跳过图片解析：%s", filename)
                text = ""
            else:
                text = self.vision_client.describe_image(attachment.payload, content_type)
            return AttachmentParseResult(
                filename=filename,
                content_type=attachment.content_type,
                text=text,
                parser="image" if self.vision_enabled else "image_disabled",
            )

        if self._is_zip_payload(attachment.payload):
            office_suffix = self._detect_office_suffix(filename, content_type, attachment.payload)
            if office_suffix:
                virtual_name = (
                    filename
                    if filename.lower().endswith(office_suffix)
                    else f"{filename}{office_suffix}"
                )
                text = self._parse_with_unstructured(attachment.payload, virtual_name)
                return AttachmentParseResult(
                    filename=filename,
                    content_type=attachment.content_type,
                    text=text,
                    parser="unstructured_office_zip",
                )
            if (
                content_type in {"application/zip", "application/x-zip-compressed"}
                or filename.lower().endswith(".zip")
            ):
                return self._parse_zip(attachment)
            LOGGER.warning("检测到 ZIP 二进制但文件名/类型不明确，转为 ZIP 解析：%s", filename)
            return self._parse_zip(attachment)

        text = self._parse_with_unstructured(attachment.payload, filename)
        return AttachmentParseResult(
            filename=filename,
            content_type=attachment.content_type,
            text=text,
            parser="unstructured",
        )

    def _parse_pdf(self, payload: bytes) -> str:
        """Parse PDF document."""
        doc = fitz.open(stream=payload, filetype="pdf")
        try:
            text_parts: List[str] = []
            for page in doc:
                page_text = page.get_text().strip()
                if page_text:
                    text_parts.append(page_text)
            text = "\n".join(text_parts)

            if self._is_scanned_pdf(doc, text):
                if not self.vision_enabled:
                    LOGGER.warning("检测到扫描版 PDF，但视觉能力已关闭：%s", "pdf")
                else:
                    LOGGER.info("检测到扫描版 PDF，开始使用视觉模型提取文字。")
                    text = self._ocr_pdf(doc)
            return text
        finally:
            doc.close()

    @staticmethod
    def _is_scanned_pdf(doc: fitz.Document, text: str) -> bool:
        """Check if PDF is a scanned document."""
        if len(text.strip()) >= 30:
            return False
        for page in doc:
            if page.get_images(full=True):
                return True
        return True

    def _ocr_pdf(self, doc: fitz.Document, max_pages: int = 5, dpi: int = 150) -> str:
        """OCR PDF pages using vision model."""
        results: List[str] = []
        for index, page in enumerate(doc):
            if index >= max_pages:
                LOGGER.warning("PDF 页数超过限制，仅处理前 %s 页。", max_pages)
                break
            pix = page.get_pixmap(dpi=dpi)
            image_bytes = pix.tobytes("png")
            results.append(self.vision_client.ocr_image(image_bytes, "image/png"))
        return "\n".join(results)

    @staticmethod
    def _parse_with_unstructured(payload: bytes, filename: str) -> str:
        """Parse document using unstructured library."""
        suffix = Path(filename).suffix
        with tempfile.NamedTemporaryFile(suffix=suffix) as temp_file:
            temp_file.write(payload)
            temp_file.flush()
            elements = partition(filename=temp_file.name)
        texts = [element.text for element in elements if element.text]
        return "\n".join(texts)

    def _parse_zip(self, attachment: MailAttachment) -> AttachmentParseResult:
        """Parse ZIP archive."""
        filename = attachment.filename
        if not self.zip_enabled:
            LOGGER.warning("ZIP 解析已关闭，跳过附件：%s", filename)
            return AttachmentParseResult(
                filename=filename,
                content_type=attachment.content_type,
                text="",
                parser="zip_disabled",
            )

        with zipfile.ZipFile(io.BytesIO(attachment.payload)) as zf:
            members = [info for info in zf.infolist() if not info.is_dir()]
            if len(members) > self.zip_max_files:
                LOGGER.warning("ZIP 文件数量过多，仅处理前 %s 个：%s", self.zip_max_files, filename)
                members = members[: self.zip_max_files]

            total_size = sum(info.file_size for info in members)
            if total_size > self.zip_max_bytes:
                raise RuntimeError(f"ZIP 解压内容超过限制：{total_size} bytes")

            texts: list[str] = []
            for info in members:
                inner_name = info.filename
                if inner_name.lower().endswith(".zip"):
                    LOGGER.warning("检测到嵌套 ZIP，已跳过：%s", inner_name)
                    continue
                payload = zf.read(info)
                guessed_type, _ = mimetypes.guess_type(inner_name)
                inner_attachment = MailAttachment(
                    filename=inner_name,
                    content_type=guessed_type or "application/octet-stream",
                    payload=payload,
                )
                try:
                    parsed = self._parse_attachment(inner_attachment)
                except RuntimeError as exc:
                    LOGGER.warning("解析压缩包内文件失败：%s，原因：%s", inner_name, exc)
                    continue
                if parsed.text:
                    texts.append(f"压缩包文件：{inner_name}\n{parsed.text}")

        return AttachmentParseResult(
            filename=filename,
            content_type=attachment.content_type,
            text="\n".join(texts),
            parser="zip",
        )

    @staticmethod
    def _is_zip_payload(payload: bytes) -> bool:
        """Check if payload is a ZIP file."""
        try:
            return zipfile.is_zipfile(io.BytesIO(payload))
        except (zipfile.BadZipFile, ValueError):
            return False

    @staticmethod
    def _detect_office_suffix(filename: str, content_type: str, payload: bytes) -> str:
        """Detect Office document suffix."""
        lower_name = filename.lower()
        if lower_name.endswith(".docx"):
            return ".docx"
        if lower_name.endswith(".pptx"):
            return ".pptx"
        if lower_name.endswith(".xlsx"):
            return ".xlsx"

        if content_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            return ".docx"
        if (
            content_type
            == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        ):
            return ".pptx"
        if content_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            return ".xlsx"

        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile:
            return ""

        if "word/document.xml" in names:
            return ".docx"
        if "ppt/presentation.xml" in names:
            return ".pptx"
        if "xl/workbook.xml" in names:
            return ".xlsx"
        return ""

    @staticmethod
    def _read_int(name: str, default: int) -> int:
        """Read integer from environment variable."""
        value = os.getenv(name)
        if not value:
            return default
        try:
            parsed = int(value)
        except ValueError as exc:
            raise ValueError(f"{name} 配置错误") from exc
        if parsed <= 0:
            raise ValueError(f"{name} 必须为正整数")
        return parsed
