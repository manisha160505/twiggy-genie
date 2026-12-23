import asyncio
import contextlib
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings

from app.api.routes import auth, chat, commerce, groups, lab
from app.core.exceptions import DomainError
from app.database import session
from app.mcp_server.server import build_server
from app.services import simulator

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

mcp_server = build_server()
mcp_app = mcp_server.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,
    # Every request needs a bearer token, which a DNS-rebinding page doesn't have, so any Host is fine.
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    await session.create_indexes()
    await session.seed()
    ticking = asyncio.create_task(simulator.run_forever())
    async with mcp_server.session_manager.run():
        yield
    ticking.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await ticking
    await session.close()


app = FastAPI(title="Twiggy Commerce API", version="1.0.0", lifespan=lifespan)


@app.exception_handler(DomainError)
async def domain_error(_: Request, e: DomainError) -> JSONResponse:
    return JSONResponse({"code": e.code, "message": e.message}, status_code=e.status)


@app.get("/healthz", tags=["health"])
async def health() -> dict:
    await session.db().command("ping")
    return {"status": "ok"}


for module in (auth, commerce, chat, groups, lab):
    app.include_router(module.router, prefix="/api")

# Last, because it answers every path the API doesn't: /mcp is the only one that exists.
app.mount("/", mcp_app)
