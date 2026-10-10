"""Offline Telugu-to-Latin akshara map. Not a linguistic transliterator."""

_INDEPENDENT = {
    "అ": "a",
    "ఆ": "a",
    "ఇ": "i",
    "ఈ": "i",
    "ఉ": "u",
    "ఊ": "u",
    "ఋ": "ru",
    "ఎ": "e",
    "ఏ": "e",
    "ఐ": "ai",
    "ఒ": "o",
    "ఓ": "o",
    "ఔ": "au",
}
_SIGNS = {
    "ా": "a",
    "ి": "i",
    "ీ": "i",
    "ు": "u",
    "ూ": "u",
    "ృ": "ru",
    "ె": "e",
    "ే": "e",
    "ై": "ai",
    "ొ": "o",
    "ో": "o",
    "ౌ": "au",
}
_CONS = {
    "క": "k",
    "ఖ": "kh",
    "గ": "g",
    "ఘ": "gh",
    "ఙ": "ng",
    "చ": "ch",
    "ఛ": "chh",
    "జ": "j",
    "ఝ": "jh",
    "ఞ": "ny",
    "ట": "t",
    "ఠ": "t",
    "డ": "d",
    "ఢ": "d",
    "ణ": "n",
    "త": "t",
    "థ": "th",
    "ద": "d",
    "ధ": "dh",
    "న": "n",
    "ప": "p",
    "ఫ": "ph",
    "బ": "b",
    "భ": "bh",
    "మ": "m",
    "య": "y",
    "ర": "r",
    "ల": "l",
    "వ": "v",
    "శ": "sh",
    "ష": "sh",
    "స": "s",
    "హ": "h",
    "ళ": "l",
    "ఱ": "r",
}
_VIRAMA = "్"
_ANUSVARA = "ం"


def transliterate(text: str) -> tuple[str, bool]:
    """Return Latin letters and whether any Telugu akshara was converted."""
    pieces: list[str] = []
    machine = False
    chars = list(text)
    index = 0
    while index < len(chars):
        char = chars[index]
        if char.isspace() or char in ".,;:/|-":
            pieces.append(" ")
            index += 1
            continue
        if char in _INDEPENDENT:
            pieces.append(_INDEPENDENT[char])
            machine = True
            index += 1
            continue
        if char in _CONS:
            base = _CONS[char]
            machine = True
            index += 1
            if index < len(chars) and chars[index] == _VIRAMA:
                pieces.append(base)
                index += 1
            else:
                vowel = "a"
                if index < len(chars) and chars[index] in _SIGNS:
                    vowel = _SIGNS[chars[index]]
                    index += 1
                pieces.append(base + vowel)
            if index < len(chars) and chars[index] == _ANUSVARA:
                pieces.append("n")
                index += 1
            continue
        if char == _ANUSVARA:
            pieces.append("n")
            machine = True
            index += 1
            continue
        if char.isascii() and char.isalnum():
            pieces.append(char.lower())
        index += 1
    latin = " ".join("".join(pieces).split())
    return latin, machine


def phonetic_key(latin: str) -> str:
    """Drop vowels and h so close spellings share a key. This also collapses real differences."""
    return "".join(char for char in latin.casefold() if char.isalpha() and char not in "aeiouh")
