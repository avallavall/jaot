"""The origin a solve records when its caller names none: the channel it came in by.

Custom Solve in the app names no origin, and neither does a script calling the
API or an agent calling an MCP tool. All three were stored alike, so the
execution page could not say where a run came from.

- An origin the caller names is kept.
- A call forwarded by the MCP server carries ``MCP_CHANNEL_HEADER`` and is an
  ``mcp`` run. The MCP server authenticates with the caller's API key, so this
  check comes before the API-key one.
- Any other call with an API key is an ``api`` run. The browser signs in with a
  session cookie and never sends an API key, so an API key means a program.
- Anything else returns None, and the endpoint applies its own default.
"""

from __future__ import annotations

from fastapi import Request

from app.shared.constants.execution_provenance import (
    MCP_CHANNEL_HEADER,
    ORIGIN_API,
    ORIGIN_MCP,
)


def origin_or_channel(request: Request, origin: str | None) -> str | None:
    """The origin to record: the one the caller named, else the channel it used."""
    if origin:
        return origin
    if request.headers.get(MCP_CHANNEL_HEADER, "").strip().lower() == ORIGIN_MCP:
        return ORIGIN_MCP
    if getattr(request.state, "api_key", None) is not None:
        return ORIGIN_API
    return None
