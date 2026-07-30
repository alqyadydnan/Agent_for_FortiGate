"""
MCP (Model Context Protocol) server for FortiGuardian.

Exposes the tools defined in `tools.py` over stdio using the official
`mcp` Python SDK, so this process can be registered as an MCP server in
Claude Desktop, other MCP clients, or FortiGuardian's own agent runtime.

Run directly:
    python -m app.agent.mcp_server

Register in an MCP client config (example, Claude Desktop style):
    {
      "mcpServers": {
        "fortiguardian": {
          "command": "python",
          "args": ["-m", "app.agent.mcp_server"]
        }
      }
    }
"""
from __future__ import annotations

import asyncio
import json

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from app.agent.tools import TOOL_REGISTRY, TOOL_SCHEMAS
from app.db.database import AsyncSessionLocal, init_db

server = Server("fortiguardian")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(name=t["name"], description=t["description"], inputSchema=t["input_schema"])
        for t in TOOL_SCHEMAS
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name not in TOOL_REGISTRY:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]

    async with AsyncSessionLocal() as session:
        result = await TOOL_REGISTRY[name](session, **(arguments or {}))

    return [TextContent(type="text", text=json.dumps(result, default=str, ensure_ascii=False))]


async def main() -> None:
    await init_db()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
