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


_SOUNDS = (("x", "ks"), ("q", "k"), ("w", "v"), ("z", "j"), ("f", "p"), ("c", "k"))


def phonetic_key(latin: str) -> str:
    """Fold close spellings onto one key: Sreenivasa/Srinivasa, Ramana/Ramanna, Laxmi/Lakshmi.

    Vowels and h are dropped, a few letters that sound alike are folded together,
    and doubled letters count once. This also collapses some real differences.
    """
    lowered = latin.casefold()
    for old, new in _SOUNDS:
        lowered = lowered.replace(old, new)
    key = ""
    for char in lowered:
        if not char.isalpha() or char in "aeiouhy":
            continue
        if not key or key[-1] != char:
            key += char
    return key
