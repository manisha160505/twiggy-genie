from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.dependencies import CurrentUser, throttle
from app.core.exceptions import DomainError
from app.integrations import voice

router = APIRouter(prefix="/voice", tags=["voice"])
MAX_AUDIO = 1_500_000  # About 45 seconds of what the web app records


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


@router.post("/transcribe")
async def transcribe(user: CurrentUser, request: Request) -> dict:
    """The body is a WAV recording. Empty text means nobody clearly spoke."""
    throttle(f"hear:{user['_id']}", 20, 60)
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_AUDIO:
            raise DomainError("TOO_LONG", "That was too long. Say it in under 30 seconds.", 413)
    if audio[:4] != b"RIFF":
        raise DomainError("BAD_AUDIO", "Send a WAV recording.", 422)
    return {"text": await voice.transcribe(bytes(audio))}


@router.post("/speak")
async def speak(user: CurrentUser, data: SpeakIn) -> StreamingResponse:
    throttle(f"speak:{user['_id']}", 40, 60)
    return StreamingResponse(await voice.speak(data.text), media_type="audio/l16; rate=24000; channels=1")
