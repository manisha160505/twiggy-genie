"""The parts of understanding a message that must not depend on a language model.

These decide when an order may be placed, and pull out hard limits so every tool call carries them.
"""

import re

from app.services.guardrails import lookup_allergen

_YES = set("yes yeah yep yup yea y haan haa han ha ji confirm confirmed sure ok okay proceed हाँ हां जी".split())
_YES_PHRASES = ("go ahead", "place it", "place the order", "place order", "place my order", "order it", "order kar do",
                "kar do", "do it", "theek hai", "thik hai", "sounds good", "looks good")  # fmt: skip
_YES_FILLER = set("please pls the it that order now go ahead place my do kar do hai theek thik i and sounds looks good "
                  "bhai yaar again thanks thank you karo".split())  # fmt: skip
_NO = set("no nope nah nahi nahin mat cancel stop नहीं".split())
_NO_FILLER = set("please pls it that the order don't dont do place thanks thank you not now karo".split())


def _words(text: str) -> list[str]:
    return re.findall(r"[^\s.,!?;:।]+", text.lower())


def is_yes(text: str) -> bool:
    """True only when the whole message is agreement. "Yes but make it two" is an edit, not a yes."""
    words = _words(text)
    if not words or len(words) > 8 or "?" in text:
        return False
    agreed = any(w in _YES for w in words) or any(p in " ".join(words) for p in _YES_PHRASES)
    return agreed and all(w in _YES or w in _YES_FILLER for w in words)


def is_no(text: str) -> bool:
    words = _words(text)
    return (
        bool(words)
        and any(w in _NO or w in ("don't", "dont") for w in words)
        and all(w in _NO or w in _NO_FILLER for w in words)
    )


_REFERS_BACK = re.compile(
    r"^\s*(please\s+)?(make|change|swap|remove|double|increase|cancel)\s+(it|that|them|this)\b"
    r"|^\s*(one|two|1|2)\s+more\b|^\s*add\s+(one|another|1)(\s+more)?\s*$",
    re.I,
)


def refers_to_nothing(text: str, cart_empty: bool, first_message: bool) -> bool:
    """ "Make it two" with no cart and no conversation: there is no "it", so ask."""
    return cart_empty and first_message and bool(_REFERS_BACK.search(text))


_SAYS_NOTHING = set(
    "i i'm im me my we am is are feel feeling want would like need get give order have a an the some something "
    "anything whatever food khana kuch mujhe chahiye bhook lagi hai nice good great tasty yummy delicious nicely "
    "hungry starving eat to for please pls can you could now today bhai yaar accha achha".split()
)


def gives_nothing_to_go_on(text: str) -> bool:
    """ "Something nice", "I'm hungry": no dish, cuisine, taste, price or time, so a search would be a guess."""
    words = _words(text)
    return bool(words) and all(w in _SAYS_NOTHING for w in words)


_AVOID_LEAD = re.compile(
    r"\b(?:allergic to|allergy to|allergies to|allergic|no|without|avoid|avoiding|bina|minus)\s+(.{2,60})",
    re.I,
)
_AVOID_TAIL = re.compile(r"\b([a-z]+(?:\s[a-z]+)?)(?:[\s-]free|\s+allergy|\s+nahi|\s+ke bina|\s+mat)\b", re.I)


def _leading_allergens(text: str) -> set[str]:
    """Allergens in an unbroken list from the start: "peanuts, eggs or soy and make it hot" gives three."""
    found: set[str] = set()
    words = re.findall(r"[a-z]+", text.lower())
    i = 0
    while i < len(words):
        pair = lookup_allergen(" ".join(words[i : i + 2])) if i + 1 < len(words) else ()
        single = lookup_allergen(words[i])
        if pair or single:
            found.update(pair or single)
            i += 2 if pair else 1
        elif found and words[i] in ("and", "or", "aur", "ya"):
            i += 1
        elif not found and i == 0 and words[i] in ("any", "to"):
            i += 1
        else:
            break
    return found


def stated_allergens(text: str) -> set[str]:
    found: set[str] = set()
    for m in _AVOID_LEAD.finditer(text):
        found |= _leading_allergens(m.group(1))
    for m in _AVOID_TAIL.finditer(text):
        phrase = m.group(1)
        found.update(lookup_allergen(phrase) or lookup_allergen(phrase.split()[-1]))
    return found


_NOT_MONEY = r"(?!\s*(?:min|km|hour|hr|cal|kcal|people|each|per\b|%))"
_CAP = re.compile(
    r"\b(?:under|below|within|less than|upto|up to|max|maximum|at most|budget(?: is| of)?|limit(?: is| of| to)?)"
    r"\s*(?:₹|rs\.?|inr|rupees)?\s*(\d{2,6})\b" + _NOT_MONEY,
    re.I,
)
_CAP_HINDI = re.compile(r"(?:₹|rs\.?)?\s*\b(\d{2,6})\s*(?:rs|rupees|rupaye)?\s*(?:ke andar|se kam|tak)\b", re.I)
_NO_CAP = re.compile(r"\b(?:no|any|ignore|forget|remove|drop)\b.{0,12}\b(?:limit|budget|cap)\b", re.I)


def stated_cap(text: str) -> int | None:
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    m = _CAP.search(text) or _CAP_HINDI.search(text)
    return int(m.group(1)) if m else None


def drops_cap(text: str) -> bool:
    return bool(_NO_CAP.search(text))
