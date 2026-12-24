from datetime import UTC, datetime, timedelta

from pymongo.errors import DuplicateKeyError

from app.config.constants import AREAS, CITY_ALIASES
from app.config.settings import get_settings
from app.core.exceptions import DomainError
from app.core.security import clean_name, hash_password, issue_token, new_id, read_token, verify_password
from app.repositories import users
from app.schemas.auth import EvalProfileIn, ProfileIn, ProfileOut, SignUpIn, UserOut
from app.services.guardrails import normalize_allergens

EVAL_USER_TTL = timedelta(days=7)
# Checked when the email is unknown, so both failures take about the same time.
_DUMMY_HASH = hash_password("not-a-real-password")


def build_profile(data: ProfileIn) -> dict:
    city = CITY_ALIASES.get(data.city.strip().lower())
    if city is None:
        raise DomainError("UNKNOWN_CITY", f"Twiggy delivers in {', '.join(AREAS)}.", 422)
    area = data.area if data.area in AREAS[city] else "City centre"
    lat, lng = AREAS[city][area]
    return {
        "diet": data.diet,
        "allergens": normalize_allergens(data.allergens),
        "budget": data.budget,
        "city": city,
        "area": area,
        "address_line": data.address_line.strip(" ,"),
        "payment": data.payment,
        "lat": lat,
        "lng": lng,
    }


def to_out(user: dict) -> UserOut:
    return UserOut(id=user["_id"], name=user["name"], email=user.get("email"), profile=ProfileOut(**user["profile"]))


def _new_user(name: str, profile: dict, kind: str) -> dict:
    return {
        "_id": new_id("usr"),
        "kind": kind,
        "name": clean_name(name, 60) or "Guest",
        "profile": profile,
        "token_version": 1,
        "created_at": datetime.now(UTC),
    }


async def sign_up(data: SignUpIn) -> dict:
    user = _new_user(data.name, build_profile(data.profile), "member")
    user["email"] = data.email.strip().lower()
    user["password_hash"] = hash_password(data.password)
    try:
        await users.insert(user)
    except DuplicateKeyError:
        raise DomainError("EMAIL_TAKEN", "An account with this email already exists. Log in instead.") from None
    return user


async def log_in(email: str, password: str) -> dict:
    user = await users.by_email(email.strip().lower())
    if not verify_password(password, user["password_hash"] if user else _DUMMY_HASH) or not user:
        raise DomainError("BAD_CREDENTIALS", "That email and password don't match.", 401)
    return user


async def create_test_user(data: EvalProfileIn, kind: str = "eval") -> tuple[dict, str]:
    """A fresh, self-expiring user and an MCP bearer token for it."""
    profile = ProfileIn(diet=data.diet, city=data.city, budget=min(data.budget or 500, 100_000))
    built = build_profile(profile)
    built["allergens"] = normalize_allergens(data.allergens)
    user = _new_user("Test user", built, kind)
    user["expires_at"] = datetime.now(UTC) + EVAL_USER_TTL
    await users.insert(user)
    return user, issue_token(user["_id"], 1, "mcp", EVAL_USER_TTL)


def session_token(user: dict) -> str:
    ttl = timedelta(hours=get_settings().session_ttl_hours)
    return issue_token(user["_id"], user["token_version"], "session", ttl)


def mcp_token(user: dict, ttl: timedelta | None = None) -> str:
    ttl = ttl or timedelta(hours=get_settings().mcp_token_ttl_hours)
    return issue_token(user["_id"], user["token_version"], "mcp", ttl)


async def user_for_token(token: str) -> dict | None:
    claims = read_token(token)
    if claims is None:
        return None
    user = await users.by_id(claims["sub"])
    if user is None or user["token_version"] != claims["ver"]:
        return None
    return user


async def update_profile(user: dict, data: ProfileIn) -> dict:
    profile = build_profile(data)
    await users.set_profile(user["_id"], profile)
    return {**user, "profile": profile}
