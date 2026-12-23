"""Gemini behind a small interface, so the agent can be tested with a scripted model."""

import asyncio
import logging
import random
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import date

from google import genai
from google.genai import errors, types

from app.config.settings import get_settings
from app.core.exceptions import DomainError

log = logging.getLogger(__name__)
_RETRYABLE = {429, 500, 502, 503, 504}

# USD per million tokens (input, output), from Google's pricing page on 2026-12-23.
# 3.8 and 3.6 Flash prices double on 2027-01-01.
_PRICES = {
    "gemini-3.8-flash": ((0.75, 3.75), (1.50, 7.50)),
    "gemini-3.6-flash": ((0.75, 3.75), (1.50, 7.50)),
    "gemini-3.5-flash-lite": ((0.30, 2.50), (0.30, 2.50)),
    "gemini-3.1-flash-lite": ((0.25, 1.50), (0.25, 1.50)),
}


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float | None:
    if model not in _PRICES:
        return None
    price_in, price_out = _PRICES[model][0 if date.today() < date(2027, 1, 1) else 1]
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


@dataclass
class ModelTurn:
    """One finished model reply. `parts` keeps thought signatures, which Gemini needs sent back."""

    parts: list[types.Part] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""

    @property
    def calls(self) -> list[types.FunctionCall]:
        return [p.function_call for p in self.parts if p.function_call]


class GeminiModel:
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.gemini_api_key.strip():
            raise DomainError("LLM_NOT_CONFIGURED", "Genie needs GEMINI_API_KEY to be set on the server.", 503)
        self._client = genai.Client(api_key=settings.gemini_api_key)
        self._models = [settings.gemini_model, settings.gemini_fallback_model]

    async def stream(
        self, system: str, contents: list[types.Content], tools: list[types.FunctionDeclaration]
    ) -> AsyncIterator[str | ModelTurn]:
        """Yield text as it arrives, then the finished ModelTurn."""
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=tools)],
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )
        # Two tries on the main model, then two on the fallback.
        attempts = [m for m in dict.fromkeys(filter(None, self._models)) for _ in range(2)]
        for i, model in enumerate(attempts):
            turn, started = ModelTurn(model=model), False
            try:
                async for chunk in await self._client.aio.models.generate_content_stream(
                    model=model, contents=contents, config=config
                ):
                    if usage := chunk.usage_metadata:
                        turn.tokens_in = usage.prompt_token_count or turn.tokens_in
                        turn.tokens_out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
                    content = chunk.candidates[0].content if chunk.candidates else None
                    for part in (content.parts if content else None) or []:
                        turn.parts.append(part)
                        if part.text and not part.thought:
                            started = True
                            yield part.text
                yield turn
                return
            except errors.APIError as e:
                last = i == len(attempts) - 1
                log.warning("Gemini %s failed with %s", model, e.code)
                if started or last or e.code not in _RETRYABLE:
                    if e.code == 429:
                        raise DomainError("LLM_BUSY", "Genie is over its Gemini quota. Try again shortly.", 503) from e
                    raise DomainError("LLM_FAILED", "Genie's language model didn't respond. Try again.", 502) from e
                await asyncio.sleep(1.5 * (i % 2 + 1) + random.random())
