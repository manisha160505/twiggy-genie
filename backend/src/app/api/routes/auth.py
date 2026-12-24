from fastapi import APIRouter, Response

from app.api.dependencies import COOKIE, CurrentUser, throttle
from app.config.constants import AREAS, DIETS
from app.config.settings import get_settings
from app.repositories import users
from app.schemas.auth import EvalProfileIn, LogInIn, ProfileIn, SignUpIn, TokenOut, UserOut
from app.services import auth

router = APIRouter(tags=["auth"])


def _start_session(response: Response, user: dict) -> UserOut:
    settings = get_settings()
    response.set_cookie(
        COOKIE,
        auth.session_token(user),
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return auth.to_out(user)


@router.post("/auth/signup", status_code=201)
async def sign_up(data: SignUpIn, response: Response) -> UserOut:
    return _start_session(response, await auth.sign_up(data))


@router.post("/auth/login")
async def log_in(data: LogInIn, response: Response) -> UserOut:
    throttle(f"login:{data.email.strip().lower()}", 8, 60)
    return _start_session(response, await auth.log_in(data.email, data.password))


@router.post("/auth/logout", status_code=204)
async def log_out(response: Response) -> None:
    response.delete_cookie(COOKIE)


@router.get("/auth/me")
async def me(user: CurrentUser) -> UserOut:
    return auth.to_out(user)


@router.put("/profile")
async def update_profile(data: ProfileIn, user: CurrentUser) -> UserOut:
    return auth.to_out(await auth.update_profile(user, data))


@router.get("/profile/options")
async def profile_options() -> dict:
    return {"diets": DIETS, "areas": {city: list(areas) for city, areas in AREAS.items()}}


@router.post("/auth/mcp-token")
async def create_mcp_token(user: CurrentUser) -> dict:
    """A personal bearer token for Claude, Cursor or MCP Inspector."""
    return {"token": auth.mcp_token(user), "url": f"{get_settings().public_api_url}/mcp"}


@router.post("/auth/revoke-tokens", status_code=204)
async def revoke_tokens(user: CurrentUser, response: Response) -> None:
    """Invalidates every token and session, including this one."""
    await users.bump_token_version(user["_id"])
    response.delete_cookie(COOKIE)


@router.post("/eval/token", tags=["evaluation"])
async def eval_token(data: EvalProfileIn | None = None) -> TokenOut:
    _, token = await auth.create_test_user(data or EvalProfileIn())
    return TokenOut(token=token)
