"""
ADK-backed failure cluster summarisation.
The agent uses MCP tools to inspect cluster members before writing its summary.
"""
from __future__ import annotations
import asyncio
import json
import os
import sys
import tempfile

from google.adk.agents import LlmAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioConnectionParams
from mcp import StdioServerParameters
from google.genai.types import Content, Part


_MCP_SERVER_PATH = os.path.join(os.path.dirname(__file__), "mcp_server.py")


async def _run_summary_agent(texts: list[str], model: str) -> str:
    # Write texts to a temp file so the MCP server subprocess can read them
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
        json.dump(texts, tf)
        texts_path = tf.name

    summary_path = tempfile.mktemp(suffix=".txt")

    env = {
        **os.environ,
        "MCP_TEXTS_PATH": texts_path,
        "MCP_SUMMARY_PATH": summary_path,
    }

    toolset = MCPToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=[_MCP_SERVER_PATH],
                env=env,
            )
        )
    )
    try:
        tools = await toolset.get_tools()
        if model.startswith("openai/"):
            from google.adk.models.lite_llm import LiteLlm
            llm = LiteLlm(model=model)
        else:
            llm = model
        agent = LlmAgent(
            model=llm,
            name="cluster_summary_agent",
            instruction=(
                "You analyse clusters of failing LLM evaluation cases. "
                "Use get_case_count to see how many cases exist, then use get_case_text to read "
                "several cases. Each case shows the question, the agent's actual answer, and its correctness score. "
                "You MUST always finish by calling summarise_pattern with a single "
                "concise sentence describing the common failure pattern."
            ),
            tools=tools,
        )

        session_service = InMemorySessionService()
        runner = Runner(agent=agent, app_name="evallakehouse_clustering", session_service=session_service)
        session = await session_service.create_session(app_name="evallakehouse_clustering", user_id="clustering")

        async for _ in runner.run_async(
            user_id="clustering",
            session_id=session.id,
            new_message=Content(
                parts=[Part(text=f"Analyse this cluster of {len(texts)} failing cases and summarise the common failure pattern.")],
                role="user",
            ),
        ):
            pass  # agent drives itself via tools; result is written via summarise_pattern tool
    finally:
        await toolset.close()

    # Read summary written by the summarise_pattern tool
    if os.path.exists(summary_path):
        with open(summary_path) as f:
            summary = f.read().strip()
        os.unlink(summary_path)
    else:
        summary = f"Cluster of {len(texts)} failing cases"

    os.unlink(texts_path)
    return summary


def generate_cluster_summary_adk(texts: list[str], model: str) -> str:
    return asyncio.run(_run_summary_agent(texts, model))



