"""Graphiti-compatible embedder with batching support."""

import logging

from graphiti_core.embedder.openai import OpenAIEmbedder, OpenAIEmbedderConfig
from openai import AsyncOpenAI

LOGGER = logging.getLogger("mail_butler")


class BatchedOpenAIEmbedder(OpenAIEmbedder):
    """OpenAI embedder with batching support."""

    def __init__(
        self,
        config: OpenAIEmbedderConfig,
        client: AsyncOpenAI,
        batch_size: int = 10,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("Embedding 批次大小必须为正整数")
        super().__init__(config=config, client=client)
        self.batch_size = batch_size

    async def create_batch(self, input_data_list: list[str]) -> list[list[float]]:
        """Create embeddings in batches."""
        results: list[list[float]] = []
        for start in range(0, len(input_data_list), self.batch_size):
            batch = input_data_list[start : start + self.batch_size]
            result = await self.client.embeddings.create(
                input=batch, model=self.config.embedding_model
            )
            results.extend(
                [embedding.embedding[: self.config.embedding_dim] for embedding in result.data]
            )
        return results
