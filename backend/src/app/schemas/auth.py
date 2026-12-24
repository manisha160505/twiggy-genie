from typing import Literal

from pydantic import BaseModel, Field, field_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Payment = Literal["Cash on delivery", "UPI on delivery"]


class ProfileIn(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    budget: int = Field(default=500, ge=1, le=100_000)
    city: str = "Bengaluru"
    area: str = "City centre"
    address_line: str = Field(default="", max_length=160)
    payment: Payment = "Cash on delivery"

    @field_validator("diet", mode="before")
    @classmethod
    def _diet(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        key = value.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
        return {"vegetarian": "veg", "nonvegetarian": "nonveg", "egg": "eggetarian"}.get(key, key)


class EvalProfileIn(BaseModel):
    """The contract for POST /api/eval/token. Every field may be left out."""

    diet: Diet = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int | None = Field(default=500, ge=1)

    _diet = field_validator("diet", mode="before")(ProfileIn._diet.__func__)


class SignUpIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=128)
    profile: ProfileIn = ProfileIn()


class LogInIn(BaseModel):
    email: str
    password: str


class ProfileOut(ProfileIn):
    lat: float
    lng: float


class UserOut(BaseModel):
    id: str
    name: str
    email: str | None
    profile: ProfileOut


class TokenOut(BaseModel):
    token: str
