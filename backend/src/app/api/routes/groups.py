from typing import Annotated

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from app.api.dependencies import CurrentUser
from app.schemas.commerce import CartOut, DishOut
from app.services import groups

router = APIRouter(prefix="/groups", tags=["group orders"])
MemberId = Annotated[str, Header(alias="X-Member-Id")]


class CreateIn(BaseModel):
    restaurant_id: str
    per_person_limit: int | None = Field(default=None, ge=1, le=100_000)  # Food only. None means no limit


@router.post("", status_code=201)
async def create(user: CurrentUser, data: CreateIn) -> dict:
    group, member_id = await groups.create(user, data.restaurant_id, data.per_person_limit)
    return {"group": group, "member_id": member_id}


@router.get("/{code}")
async def view(code: str) -> groups.GroupOut:
    return await groups.view(code)


@router.post("/{code}/join")
async def join(code: str, data: groups.JoinIn) -> dict:
    return {"member_id": await groups.join(code, data)}


@router.get("/{code}/menu")
async def menu(code: str, member_id: MemberId) -> list[DishOut]:
    return await groups.member_menu(code, member_id)


@router.post("/{code}/picks")
async def pick(code: str, data: groups.Pick, member_id: MemberId) -> groups.GroupOut:
    return await groups.pick(code, member_id, data)


@router.post("/{code}/checkout")
async def checkout(user: CurrentUser, code: str) -> CartOut:
    return await groups.checkout(user, code)
