from difflib import SequenceMatcher


def locate(haystack: str, quote: str) -> tuple[int, int] | None:
    text = quote.strip()
    if not text or not haystack:
        return None
    exact = haystack.find(text)
    if exact >= 0:
        return exact, exact + len(text)
    folded = _casefold_find(haystack, text)
    if folded is not None:
        return folded
    squashed = _squash_find(haystack, text)
    if squashed is not None:
        return squashed
    if len(text) < 8:
        return None
    return _fuzzy(haystack, text)


def span_at(spans: list[dict], start: int) -> tuple[object, object]:
    for span in spans:
        span_start = span.get("start_offset")
        span_end = span.get("end_offset")
        if not isinstance(span_start, int) or not isinstance(span_end, int):
            continue
        if span_start <= start < span_end:
            return span.get("page"), span.get("box")
    return None, None


def _casefold_find(haystack: str, quote: str) -> tuple[int, int] | None:
    folded_hay = haystack.casefold()
    folded_quote = quote.casefold()
    if len(folded_hay) != len(haystack) or len(folded_quote) != len(quote):
        return None
    index = folded_hay.find(folded_quote)
    if index < 0:
        return None
    return index, index + len(quote)


def _squash(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    mapping: list[int] = []
    previous_space = False
    for index, char in enumerate(text):
        if char.isspace():
            if chars and not previous_space:
                chars.append(" ")
                mapping.append(index)
            previous_space = True
            continue
        previous_space = False
        chars.append(char)
        mapping.append(index)
    return "".join(chars), mapping


def _squash_find(haystack: str, quote: str) -> tuple[int, int] | None:
    flat_hay, mapping = _squash(haystack)
    flat_quote, _ = _squash(quote)
    folded_hay = flat_hay.casefold()
    folded_quote = flat_quote.casefold()
    if (
        not folded_quote
        or len(folded_hay) != len(flat_hay)
        or len(folded_quote) != len(flat_quote)
    ):
        return None
    index = folded_hay.find(folded_quote)
    if index < 0:
        return None
    start = mapping[index]
    end = mapping[index + len(folded_quote) - 1] + 1
    return start, end


def _fuzzy(haystack: str, quote: str) -> tuple[int, int] | None:
    folded_quote = quote.casefold()
    best_ratio = 0.0
    best: tuple[int, int] | None = None
    for start, window in _windows(haystack, len(quote)):
        folded_window = window.casefold()
        ratio = SequenceMatcher(None, folded_quote, folded_window).ratio()
        if ratio < 0.84 or ratio <= best_ratio:
            continue
        if len(window) <= len(quote) + 8:
            best_ratio = ratio
            best = (start, start + len(window.rstrip("\n")))
            continue
        match = SequenceMatcher(None, folded_quote, folded_window).find_longest_match(
            0, len(folded_quote), 0, len(folded_window)
        )
        if match.size < int(len(folded_quote) * 0.8):
            continue
        best_ratio = ratio
        best = (start + match.b, start + match.b + match.size)
    return best


def _windows(haystack: str, width: int) -> list[tuple[int, str]]:
    windows: list[tuple[int, str]] = []
    offset = 0
    lines = haystack.splitlines(keepends=True)
    for index, line in enumerate(lines):
        windows.append((offset, line))
        if index + 1 < len(lines):
            windows.append((offset, line + lines[index + 1]))
        offset += len(line)
    step = max(4, width // 4)
    limit = max(len(haystack) - width + 1, 1)
    for start in range(0, limit, step):
        windows.append((start, haystack[start : start + width + 4]))
    return windows
