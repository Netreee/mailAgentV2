"""LangGraph agent workflow."""

import json
import logging
from typing import TypedDict, List, Dict, Any

from langgraph.graph import StateGraph, START, END
from litellm import acompletion

from mail_butler.config import load_config, load_graphiti_config, load_agent_llm_config
from mail_butler.graph.engine import GraphitiEngine

LOGGER = logging.getLogger("mail_butler")


class AgentState(TypedDict):
    """Agent state for LangGraph workflow."""

    query: str
    graphiti_subgraph: List[Dict[str, Any]]
    final_answer: str


def _format_graph_context(subgraph: List[Dict[str, Any]]) -> str:
    """Format graph context for LLM."""
    return json.dumps(subgraph, ensure_ascii=False, indent=2)


async def temporal_search(state: AgentState) -> Dict[str, Any]:
    """Search the knowledge graph."""
    config = load_config()
    graphiti_config = load_graphiti_config()
    engine = GraphitiEngine(graphiti_config, config.neo4j)
    try:
        await engine.initialize()
        subgraph = await engine.search(state["query"], limit=10)
    finally:
        await engine.close()
    return {"graphiti_subgraph": subgraph}


async def generate_insights(state: AgentState) -> Dict[str, Any]:
    """Generate insights using LLM."""
    agent_config = load_agent_llm_config()
    graph_context = _format_graph_context(state.get("graphiti_subgraph", []))

    system_prompt = (
        "你是一名时间敏感的分析助手。你拥有一份带有时间戳和演化关系的事实列表。"
        "回答时优先给出最新有效事实，如果有价值，请解释该事实如何从旧版本演化而来。"
        "如果信息不足，请明确说明缺少哪些关键事实。"
    )
    user_prompt = (
        f"用户问题：{state['query']}\n"
        "以下为时序事实列表：\n"
        f"{graph_context}\n"
        "请给出最终回答。"
    )

    response = await acompletion(
        model=agent_config.model,
        api_base=agent_config.api_base,
        api_key=agent_config.api_key,
        temperature=0.2,
        timeout=60,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    choices = response.get("choices", [])
    if not choices:
        raise RuntimeError("模型未返回结果")
    message = choices[0].get("message")
    if not message or not message.get("content"):
        raise RuntimeError("模型响应内容为空")

    answer = str(message["content"]).strip()
    return {"final_answer": answer}


def build_graph():
    """Build LangGraph workflow."""
    graph = StateGraph(AgentState)
    graph.add_node("时序检索", temporal_search)
    graph.add_node("生成回答", generate_insights)
    graph.add_edge(START, "时序检索")
    graph.add_edge("时序检索", "生成回答")
    graph.add_edge("生成回答", END)
    return graph.compile()


async def run_agent(query: str) -> str:
    """Run the agent workflow."""
    graph = build_graph()
    result = await graph.ainvoke({"query": query})
    return result.get("final_answer", "")
