"""Connect to our own MCP server over HTTP with a user's token, as any outside client would."""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.config.settings import get_settings


@asynccontextmanager
async def connect(token: str) -> AsyncIterator[Client]:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        async with Client(streamable_http_client(get_settings().mcp_url, http_client=http)) as mcp:
            yield mcp


def error_text(result) -> str:
    """The refusal as "CODE: reason", without the prefix the SDK puts in front of it."""
    text = " ".join(getattr(c, "text", "") for c in result.content).strip()
    return re.sub(r"^Error executing tool \w+: ", "", text)


def error_code(text: str) -> str:
    head = text.split(":", 1)[0].strip()
    return head if head.isupper() and " " not in head else "TOOL_ERROR"
