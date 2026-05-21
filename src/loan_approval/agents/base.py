"""Common helpers used by all four agents.

Each agent owns an in-memory FastMCP `Client` connected to its assigned
server object. Because the server and client live in the same process the
client uses FastMCP's in-memory transport — no stdio or sockets involved.
"""
from __future__ import annotations

from typing import Any

from fastmcp import Client, FastMCP


class AgentError(RuntimeError):
    """Raised when an agent cannot complete its task."""


async def call_tool(server: FastMCP, tool: str, **kwargs: Any) -> Any:
    """Open an in-memory client against `server`, invoke `tool`, return its data.

    FastMCP's `Client(server_instance)` constructor detects a server object and
    uses an in-memory transport that bypasses stdio / network. Each call opens
    and closes the connection — the cost is negligible in-process and keeps
    the code resilient to misuse of long-lived clients.
    """
    async with Client(server) as client:
        result = await client.call_tool(tool, kwargs)
    data = getattr(result, "data", None)
    if data is None:
        structured = getattr(result, "structured_content", None)
        if structured is not None:
            data = structured
    if data is None:
        content = getattr(result, "content", None)
        if content:
            first = content[0]
            data = getattr(first, "text", None) or getattr(first, "data", None)
    return data
