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


_SE_ALLERGY = re.compile(r"([a-z ,]{2,80}?)\s+se\s+(?:\w+\s+)?allerg", re.I)


def _allergens_before_se(text: str) -> set[str]:
    """ "Moongfali aur doodh se allergy hai" gives both. Reads backwards from "se" until a word that isn't one."""
    found: set[str] = set()
    for m in _SE_ALLERGY.finditer(text):
        for word in reversed(re.findall(r"[a-z]+", m.group(1).lower())):
            if hit := lookup_allergen(word):
                found.update(hit)
            elif word not in ("and", "or", "aur", "ya"):
                break
    return found


_ALLERGIC_TO = re.compile(r"\ballergic to\s+(?:any\s+|all\s+|the\s+)?([a-z]+)", re.I)
_NOT_A_FOOD = set("anything nothing something everything it that this these those them some certain many a an".split())


def stated_allergens(text: str) -> set[str]:
    found = _allergens_before_se(text)
    for m in _ALLERGIC_TO.finditer(text):
        # An allergy to something we have no word for still counts. It can't be checked, so nothing gets cleared.
        word = m.group(1).lower()
        if word not in _NOT_A_FOOD and not _leading_allergens(text[m.start(1) :]):
            found.add(word)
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


_ONION = r"(?:onions?|garlic|pya+[jz]|lehsun|lahsun)"
_NO_ONION = re.compile(
    rf"\b(?:no|without|avoid|bina|minus|hold the|don'?t (?:want|add|put))\s+(?:any\s+)?{_ONION}\b"
    rf"|\b{_ONION}(?:\s+(?:and|or|aur)\s+{_ONION})?(?:[\s-]free\b|\s+(?:nahi|ke bina|mat)\b)",
    re.I,
)
_ONION_OK = re.compile(rf"\b{_ONION}\b.{{0,20}}\b(?:fine|ok|okay|chalega|allowed)\b|\bwith {_ONION}\b", re.I)


def onion_garlic(text: str) -> bool | None:
    """True for "no onion", False for "onion is fine", None if the message says neither."""
    if _NO_ONION.search(text):
        return True
    return False if _ONION_OK.search(text) else None


_BILL = re.compile(r"\b\d+\s*×\s|\bTotal\s*:?\s*₹|\bShall I place\b|\bReply yes\b", re.I)


def before_bill(text: str) -> str:
    """The part of a reply before the model starts repeating the bill, which the app shows itself."""
    m = _BILL.search(text)
    return text[: m.start()].rstrip() if m else text


_CAP_CHANGE = re.compile(
    r"\b(increase|raise|extend|add to|reduce|lower|decrease|cut)\b[^.?!\d]{0,30}\b(?:budget|limit)\b\s*(?:by)\s*"
    r"(?:₹|rs\.?)?\s*(\d{1,6})\b",
    re.I,
)


def cap_change(text: str) -> int:
    """ "Increase my budget by ₹100" gives 100. "Lower the limit by 50" gives -50."""
    m = _CAP_CHANGE.search(re.sub(r"(?<=\d),(?=\d)", "", text))
    if not m:
        return 0
    return -int(m.group(2)) if m.group(1).lower() in ("reduce", "lower", "decrease", "cut") else int(m.group(2))


_DROPS_FOOD = re.compile(
    r"\b(?:instead|rather|actually|forget|replace|swap|switch|change|scrap|drop|remove|empty|clear|start over|"
    r"(?:different|another|other|new) (?:restaurant|place|order|cart)|badal|badlo|hatao|hata)\b",
    re.I,
)


def drops_old_food(text: str) -> bool:
    """The user may be giving up what is in the cart. Without this, code won't let it be replaced unasked."""
    return bool(_DROPS_FOOD.search(text))


_UPI = r"(?:upi|g ?pay|google ?pay|phone ?pe|paytm|bhim)"
_CASH = r"(?:cash(?: on delivery)?|c\.?o\.?d)"
_NOT_PAY = re.compile(
    rf"\b(?:no|not|don'?t have|without|instead of|rather than)\s+(?:any\s+)?(?:{_UPI}|{_CASH})\b"
    rf"|\b(?:{_UPI}|{_CASH})\s+(?:nahi|mat)\b",
    re.I,
)
# "Cod" alone is a fish, so it needs a word about paying beside it, or to be the whole message.
_BY_CASH = re.compile(
    r"\bcash\b|\b(?:pay|by|via|through|do|make it)\s+c\.?o\.?d\b|\bc\.?o\.?d\s+(?:karo|kar do|please)\b"
    r"|^\s*c\.?o\.?d\W*$",
    re.I,
)
_PAY_FILLER = set(
    "i i'll i'd ill will want would like to pay paying payment by via with using through on in at delivery the door "
    "please pls yes ok okay no not instead of rather than change switch make do it use my method mode as karo kar do "
    "se ka karunga karungi dunga dungi nahi mat and actually upi gpay google phone phonepe pe paytm bhim cash cod "
    "c.o.d g can".split()
)


def stated_payment(text: str) -> str | None:
    text = _NOT_PAY.sub(" ", text)
    upi, cash = bool(re.search(rf"\b{_UPI}\b", text, re.I)), bool(_BY_CASH.search(text))
    if upi == cash:  # Neither, or both as in "cash or UPI?"
        return None
    return "UPI on delivery" if upi else "Cash on delivery"


def only_about_payment(text: str) -> bool:
    return all(w in _PAY_FILLER for w in _words(text))


def drops_cap(text: str) -> bool:
    return bool(_NO_CAP.search(text))
