"""Ask questions command."""

import asyncio
import logging

from mail_butler.agent.workflow import run_agent
from mail_butler.config import load_config, load_graphiti_config
from mail_butler.graph.engine import GraphitiEngine
from mail_butler.utils.logging import setup_logging

LOGGER = logging.getLogger("mail_butler")


async def _search_only(query: str, limit: int) -> None:
    """Search without generating insights."""
    config = load_config()
    graphiti_config = load_graphiti_config()
    engine = GraphitiEngine(graphiti_config, config.neo4j)
    try:
        await engine.initialize()
        results = await engine.search(query, limit=limit)
    finally:
        await engine.close()

    if not results:
        print("未检索到结果。")
        return

    print(f"检索结果 {len(results)} 条：")
    for index, item in enumerate(results, start=1):
        print(f"{index}. {item}")


async def _ask_agent(query: str) -> None:
    """Ask agent for answer."""
    answer = await run_agent(query)
    print(f"回答：{answer}")


def run(query: str, limit: int = 5, use_agent: bool = True) -> None:
    """Ask questions about emails."""
    if not query or not query.strip():
        print("请提供查询文本。")
        return

    log_file = setup_logging()
    LOGGER.info("查询：%s", query)

    if use_agent:
        asyncio.run(_ask_agent(query))
    else:
        asyncio.run(_search_only(query, limit))

    print(f"详情已写入日志：{log_file}")
