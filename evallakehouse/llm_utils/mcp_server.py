"""
Stdio MCP server for failure cluster analysis.
Spawned as a subprocess by ADKSummaryAgent via MCPToolset.

Tools:
  - get_case_count()         → total cases in the cluster
  - get_case_text(index)     → full text for a cluster member by index
  - summarise_pattern(text)  → agent calls this to emit its final summary
"""
from __future__ import annotations
import json
import os

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("cluster-analysis-mcp")

_texts_path = os.environ.get("MCP_TEXTS_PATH", "/tmp/mcp_cluster_texts.json")
with open(_texts_path) as _f:
    _texts: list[str] = json.load(_f)


@mcp.tool()
def get_case_count() -> str:
    """Returns the total number of failing cases in this cluster."""
    return str(len(_texts))


@mcp.tool()
def get_case_text(index: int) -> str:
    """Returns the full text of a failing case by its zero-based index."""
    if 0 <= index < len(_texts):
        return _texts[index]
    return "Index out of range"


@mcp.tool()
def summarise_pattern(summary: str) -> str:
    """Call this tool to emit your final one-sentence summary of the common failure pattern."""
    path = os.environ.get("MCP_SUMMARY_PATH", "/tmp/mcp_cluster_summary.txt")
    with open(path, "w") as f:
        f.write(summary)
    return "Summary recorded."


if __name__ == "__main__":
    mcp.run(transport="stdio")
