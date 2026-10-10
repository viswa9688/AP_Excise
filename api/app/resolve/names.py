"""Name normalisation for matching. Honorifics and relation words are removed."""

import re
from dataclasses import dataclass

from app.providers.transliterate import phonetic_key, transliterate

_HONORIFICS = {
    "sri",
    "shri",
    "mr",
    "mrs",
    "smt",
    "dr",
    "sir",
    "late",
    "శ్రీ",
    "శ్రీమతి",
}
_RELATION = re.compile(
    r"\b(s/o|d/o|w/o|c/o|son of|daughter of|wife of|husband of)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NameToken:
    latin: str
    phonetic: str
    initial: bool
    machine: bool


def name_tokens(value: str | None) -> list[NameToken]:
    if not value:
        return []
    cleaned = _RELATION.sub(" ", value)
    cleaned = cleaned.replace(".", " ")
    tokens: list[NameToken] = []
    for raw in cleaned.split():
        piece = raw.strip(".,;:()[]")
        if not piece or piece.casefold() in _HONORIFICS or piece in _HONORIFICS:
            continue
        latin, machine = transliterate(piece)
        latin = "".join(char for char in latin if char.isalpha() or char == " ")
        latin = latin.strip()
        if not latin:
            continue
        letters = "".join(char for char in latin if char.isalpha())
        tokens.append(
            NameToken(
                latin=latin,
                phonetic=phonetic_key(latin),
                initial=len(letters) == 1,
                machine=machine,
            )
        )
    return tokens
