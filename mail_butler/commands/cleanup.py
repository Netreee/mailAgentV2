"""Cleanup command."""

import logging
from pathlib import Path

from neo4j import GraphDatabase

from mail_butler.config import load_config
from mail_butler.utils.logging import setup_logging

LOGGER = logging.getLogger("mail_butler")


def run() -> None:
    """Clear graph database and state."""
    log_file = setup_logging()
    config = load_config()

    LOGGER.info("开始清理图数据库。")
    driver = GraphDatabase.driver(
        config.neo4j.uri, auth=(config.neo4j.user, config.neo4j.password)
    )
    with driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")
    driver.close()
    LOGGER.info("图数据库清理完成。")

    # Clean state database
    state_path = Path(__file__).resolve().parent.parent.parent / "data" / ".mail_state.sqlite"
    if state_path.exists():
        state_path.unlink()
        LOGGER.info("已删除幂等数据库：%s", state_path)
    else:
        LOGGER.info("幂等数据库不存在，跳过：%s", state_path)

    # Also check legacy path
    legacy_path = Path(__file__).resolve().parent.parent.parent / ".mail_state.sqlite"
    if legacy_path.exists():
        legacy_path.unlink()
        LOGGER.info("已删除旧版幂等数据库：%s", legacy_path)

    summary = f"清理完成，详情已写入日志：{log_file}"
    print(summary)
    LOGGER.info(summary)
