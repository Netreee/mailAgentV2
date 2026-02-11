import asyncio
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from memory_engine import GraphitiEngine
from runtime import init_logging, load_config, load_graphiti_config, print_summary


def _get_query(argv: list[str]) -> str:
    if len(argv) >= 2:
        return " ".join(argv[1:]).strip()
    return ""


async def _run(query: str, limit: int) -> None:
    config = load_config()
    graphiti_config = load_graphiti_config()
    engine = GraphitiEngine(graphiti_config, config.neo4j)
    try:
        await engine.initialize()
        results = await engine.search(query, limit=limit)
    finally:
        await engine.close()

    if not results:
        print_summary("未检索到结果。")
        return

    print_summary(f"检索结果 {len(results)} 条：")
    for index, item in enumerate(results, start=1):
        print_summary(f"{index}. {item}")


def main() -> None:
    log_file = init_logging()
    query = _get_query(sys.argv)
    if not query:
        print_summary("请提供查询文本，例如：python qa_test.py \"考试 时间 地点\"")
        return

    try:
        limit = int(os.getenv("QA_LIMIT", "5"))
    except ValueError as exc:
        raise ValueError("QA_LIMIT 配置错误") from exc
    if limit <= 0:
        raise ValueError("QA_LIMIT 必须为正整数")

    asyncio.run(_run(query, limit))
    print_summary(f"详情已写入日志：{log_file}")


if __name__ == "__main__":
    main()
