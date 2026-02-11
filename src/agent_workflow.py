"""Backward compatibility shim for agent_workflow module.

This module is deprecated. Please use:
    from mail_butler.agent.workflow import run_agent, build_graph, AgentState
"""

import warnings
import sys
from pathlib import Path

# Add mail_butler to path if needed
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

warnings.warn(
    "Import from 'mail_butler.agent.workflow' instead of 'agent_workflow'",
    DeprecationWarning,
    stacklevel=2,
)

# Re-export for backward compatibility
from mail_butler.agent.workflow import run_agent, build_graph, AgentState


async def main() -> None:
    """Backward compatible main function."""
    import asyncio
    query = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else ""
    if not query:
        print("请提供用户问题")
        return
    answer = await run_agent(query)
    print(f"回答：{answer}")


__all__ = ["run_agent", "build_graph", "AgentState", "main"]

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
