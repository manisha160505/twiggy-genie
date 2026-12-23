from contextlib import asynccontextmanager

from app.mcp_server.client import connect, error_code, error_text


class Mcp:
    def __init__(self, client):
        self.client = client

    async def ok(self, tool, **args) -> dict:
        result = await self.client.call_tool(tool, args)
        assert not result.is_error, error_text(result)
        return result.structured_content

    async def refused(self, tool, **args) -> str:
        result = await self.client.call_tool(tool, args)
        assert result.is_error, result.structured_content
        return error_code(error_text(result))


@asynccontextmanager
async def mcp(token):
    async with connect(token) as client:
        yield Mcp(client)
