from types import SimpleNamespace as Fake

import httpx2
import pytest
from google.genai import errors

from app.core.exceptions import DomainError
from app.integrations import voice


def sound(data: bytes) -> Fake:
    part = Fake(inline_data=Fake(data=data))
    return Fake(candidates=[Fake(content=Fake(parts=[part]))])


def gemini(monkeypatch, *outcomes) -> list:
    """Each call takes the next outcome: an error to raise, or the sounds to stream."""
    calls, left = [], list(outcomes)

    async def generate_content_stream(**kwargs):
        calls.append(kwargs)
        outcome = left.pop(0)
        if isinstance(outcome, Exception):
            raise outcome

        async def stream():
            for data in outcome:
                yield sound(data)

        return stream()

    models = Fake(generate_content_stream=generate_content_stream)
    monkeypatch.setattr(voice, "_client", lambda: Fake(aio=Fake(models=models)))
    return calls


async def test_the_reply_is_passed_on_in_order(monkeypatch):
    gemini(monkeypatch, [b"ab", b"cd", b"ef"])
    assert [piece async for piece in await voice.speak("hello")] == [b"ab", b"cd", b"ef"]


async def test_a_dropped_connection_is_tried_again(monkeypatch):
    calls = gemini(monkeypatch, httpx2.ReadError("dropped"), [b"ab"])
    assert [piece async for piece in await voice.speak("hello")] == [b"ab"]
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("outcomes", "tries"),
    [
        ([httpx2.ReadError("dropped"), httpx2.ReadError("dropped")], 2),
        ([errors.ClientError(429, {"error": {"message": "quota"}})], 1),
    ],
)
async def test_failures_are_reported_plainly(monkeypatch, outcomes, tries):
    calls = gemini(monkeypatch, *outcomes)
    with pytest.raises(DomainError) as e:
        await voice.speak("hello")
    assert e.value.code == "VOICE_FAILED" and len(calls) == tries


async def test_silence_from_gemini_is_an_error(monkeypatch):
    gemini(monkeypatch, [])
    with pytest.raises(DomainError):
        await voice.speak("hello")
