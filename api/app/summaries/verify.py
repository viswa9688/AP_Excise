"""Drop any claim this code cannot check against the cited facts."""

import re
from datetime import date

ALLOW = {"The", "FIR", "Excise"}
NUMBER_WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
}
MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
_LATIN_NAME = re.compile(r"\b[A-Z][A-Za-z]*\b")
_TELUGU = re.compile(r"[\u0C00-\u0C7F]+")
_DIGITS = re.compile(r"\d+")
_WORD = re.compile(r"[A-Za-z]+")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})")
_DMY = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_MONTH_DATE = re.compile(
    r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\s+(\d{4})\b",
    re.IGNORECASE,
)
_DISAGREE = re.compile(
    r"\b(disagree|disagrees|disagreement|conflict|conflicts|contradict|contradicts|contradiction)\b",
    re.IGNORECASE,
)
_ABSENCE = re.compile(
    r"\b(not recorded|do not record|does not record|is not recorded|are not recorded)\b",
    re.IGNORECASE,
)
_PROHIBITED = re.compile(
    r"\b(guilty|guilt|convict(?:ed|ion)?|recommend(?:ed|ation)?|advice|advise[ds]?|"
    r"predict(?:ed|ion)?|punish(?:ed|ment)?|should be charged)\b",
    re.IGNORECASE,
)
_MIXED = re.compile(r"\b[A-Za-z0-9][A-Za-z0-9-]{3,}\b")


def digit_runs(text: str) -> list[str]:
    return _DIGITS.findall(text or "")


def translation_hidden(english: str, telugu: str) -> bool:
    return digit_runs(english) != digit_runs(telugu)


def settle(raw_claims: list[dict], facts: list[dict]) -> tuple[list[dict], list[dict]]:
    kept, dropped = verify_claims(raw_claims, facts)
    extras = _missing_templates(kept, facts)
    extra_kept, extra_dropped = verify_claims(extras, facts)
    kept.extend(extra_kept)
    dropped.extend(extra_dropped)
    kept = _without_zero_counts(kept, facts)
    for index, claim in enumerate(kept, start=1):
        claim["id"] = f"c{index}"
    return kept, dropped


def verify_claims(raw_claims: list[dict], facts: list[dict]) -> tuple[list[dict], list[dict]]:
    by_id = {fact["id"]: fact for fact in facts}
    kept: list[dict] = []
    dropped: list[dict] = []
    for claim in raw_claims:
        reason = _reason(claim, by_id)
        row = {
            "text": str(claim.get("text") or "").strip(),
            "fact_ids": list(claim.get("fact_ids") or []),
            "origin": claim.get("origin") or "model",
        }
        if reason:
            row["reason"] = reason
            dropped.append(row)
        else:
            kept.append(row)
    return kept, dropped


def mock_claim_dicts(facts: list[dict]) -> list[dict]:
    claims = []
    for fact in facts:
        if fact["kind"] == "meta" or not fact["value"]:
            continue
        if fact["kind"] == "person":
            text = f"The documents record the accused {fact['value']}."
        else:
            text = f"The documents record {fact['label']}: {fact['value']}."
        claims.append({"text": text, "fact_ids": [fact["id"]], "origin": "model"})
    return claims


def _reason(claim: dict, by_id: dict[str, dict]) -> str | None:
    text = str(claim.get("text") or "").strip()
    fact_ids = claim.get("fact_ids") or []
    if not isinstance(fact_ids, list) or not fact_ids:
        return "no_facts"
    if any(not isinstance(fact_id, str) or fact_id not in by_id for fact_id in fact_ids):
        return "unknown_fact"
    if not text or _PROHIBITED.search(text):
        return "prohibited_language"
    cited = " ".join(by_id[fact_id]["value"] for fact_id in fact_ids)
    if _names_fail(text, cited):
        return "unknown_name"
    if _values_fail(text, cited):
        return "unsupported_value"
    if _meta_fail(text, fact_ids, by_id):
        return "unsupported_value"
    return None


def _names_fail(text: str, cited: str) -> bool:
    masked, _spans = _mask_dates(text)
    cited_folded = cited.casefold()
    for match in _LATIN_NAME.finditer(masked):
        token = match.group(0)
        if token in ALLOW:
            continue
        if token.casefold() not in cited_folded:
            return True
    for token in _TELUGU.findall(masked):
        if token not in cited:
            return True
    return False


def _values_fail(text: str, cited: str) -> bool:
    cited_dates = {item[1] for item in _dates(cited)}
    sentence_dates = _dates(text)
    if any(found not in cited_dates for _span, found in sentence_dates):
        return True
    masked, _spans = _mask_dates(text)
    cited_digits = set(digit_runs(cited))
    if any(run not in cited_digits for run in digit_runs(masked)):
        return True
    cited_folded = cited.casefold()
    for match in _WORD.finditer(masked):
        word = match.group(0).casefold()
        number = NUMBER_WORDS.get(word)
        if number and number not in cited_digits and word not in cited_folded:
            return True
    cited_regs = _registrations(cited)
    return any(token not in cited_regs for token in _registrations(masked))


def _dates(text: str) -> list[tuple[tuple[int, int], str]]:
    found: list[tuple[tuple[int, int], str]] = []
    for match in _ISO.finditer(text):
        parsed = _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if parsed:
            found.append((match.span(), parsed.isoformat()))
    for match in _DMY.finditer(text):
        parsed = _safe_date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        if parsed:
            found.append((match.span(), parsed.isoformat()))
    for match in _MONTH_DATE.finditer(text):
        month = MONTHS[match.group(2).casefold()]
        parsed = _safe_date(int(match.group(3)), month, int(match.group(1)))
        if parsed:
            found.append((match.span(), parsed.isoformat()))
    return found


def _mask_dates(text: str) -> tuple[str, list[tuple[int, int]]]:
    spans = [span for span, _found in _dates(text)]
    chars = list(text)
    for start, end in spans:
        for index in range(start, end):
            chars[index] = " "
    return "".join(chars), spans


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _meta_fail(text: str, fact_ids: list, by_id: dict[str, dict]) -> bool:
    cited = [by_id[fact_id] for fact_id in fact_ids]
    missing = [fact for fact in cited if str(fact["id"]).startswith("meta:missing:")]
    if missing and (_DISAGREE.search(text) or not _ABSENCE.search(text)):
        return True
    if missing and any(fact["value"].casefold() not in text.casefold() for fact in missing):
        return True
    excluded = next((fact for fact in cited if fact["id"] == "meta:excluded"), None)
    if excluded is None:
        return False
    phrase = excluded_phrase(excluded["value"]).casefold()
    return phrase not in text.casefold() or _DISAGREE.search(text) is not None


def _registrations(text: str) -> set[str]:
    found = set()
    for match in _MIXED.finditer(text):
        token = "".join(char for char in match.group(0) if char.isalnum()).upper()
        letters = any(char.isalpha() for char in token)
        digits = any(char.isdigit() for char in token)
        if len(token) >= 4 and letters and digits:
            found.add(token)
    return found


def _missing_templates(kept: list[dict], facts: list[dict]) -> list[dict]:
    extras = []
    extras.extend(_conflict_templates(kept, facts))
    extras.extend(_person_templates(kept, facts))
    extras.extend(_queue_templates(kept, facts))
    extras.extend(_excluded_template(kept, facts))
    extras.extend(_missing_date_templates(kept, facts))
    extras.extend(_duplicate_templates(kept, facts))
    return extras


def _conflict_templates(kept: list[dict], facts: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for fact in facts:
        if fact["kind"] == "field" and fact["needs_attention"]:
            groups.setdefault(fact["label"], []).append(fact)
    extras = []
    for label, group in groups.items():
        ids = [fact["id"] for fact in group]
        values = [fact["value"] for fact in group]
        if _covers(kept, ids, values):
            continue
        shown = "; ".join(values)
        text = f"The documents disagree about {label}. The records are {shown}."
        extras.append(_template(text, ids))
    return extras


def _person_templates(kept: list[dict], facts: list[dict]) -> list[dict]:
    extras = []
    for fact in facts:
        if fact["kind"] != "person" or not fact["value"]:
            continue
        if _covers(kept, [fact["id"]], [fact["value"]]):
            continue
        text = f"The documents record the accused {fact['value']}."
        extras.append(_template(text, [fact["id"]]))
    return extras


def _queue_templates(kept: list[dict], facts: list[dict]) -> list[dict]:
    extras = []
    for fact in facts:
        if fact["kind"] != "person" or not fact.get("queue_waiting"):
            continue
        said = any(
            "awaiting match review" in claim["text"].casefold() and fact["id"] in claim["fact_ids"]
            for claim in kept
        )
        if said:
            continue
        verb = "are" if " and " in fact["value"] else "is"
        text = f"The accused {fact['value']} {verb} awaiting match review."
        extras.append(_template(text, [fact["id"]]))
    return extras


def excluded_phrase(count: str) -> str:
    number = int(str(count))
    if number == 1:
        return "1 document that is not reviewed"
    return f"{number} documents that are not reviewed"


def _excluded_template(kept: list[dict], facts: list[dict]) -> list[dict]:
    fact = next((item for item in facts if item["id"] == "meta:excluded"), None)
    if fact is None or str(fact["value"]) == "0":
        return []
    if _covers(kept, [fact["id"]], [excluded_phrase(fact["value"])]):
        return []
    text = f"The documents leave out {excluded_phrase(fact['value'])}."
    return [_template(text, [fact["id"]])]


def _missing_date_templates(kept: list[dict], facts: list[dict]) -> list[dict]:
    extras = []
    for fact in facts:
        if not str(fact["id"]).startswith("meta:missing:"):
            continue
        if _covers(kept, [fact["id"]], [fact["value"]]):
            continue
        extras.append(_template(f"The documents do not record the {fact['value']}.", [fact["id"]]))
    return extras


def _duplicate_templates(kept: list[dict], facts: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for fact in facts:
        if fact["kind"] != "seizure" or not fact.get("possible_duplicate"):
            continue
        key = " ".join(str(fact.get("item") or "").casefold().split())
        if key:
            groups.setdefault(key, []).append(fact)
    extras = []
    for group in groups.values():
        if len(group) < 2:
            continue
        ids = [fact["id"] for fact in group]
        values = [fact["value"] for fact in group]
        if _covers(kept, ids, values):
            continue
        shown = " and ".join(values)
        text = (
            f"The documents may describe the same seizure twice: {shown}. "
            "The quantities are not added."
        )
        extras.append(_template(text, ids))
    return extras


def _without_zero_counts(kept: list[dict], facts: list[dict]) -> list[dict]:
    fact = next((item for item in facts if item["id"] == "meta:excluded"), None)
    if fact is None or str(fact["value"]) != "0":
        return kept
    return [claim for claim in kept if fact["id"] not in claim["fact_ids"]]


def _covers(kept: list[dict], fact_ids: list[str], values: list[str]) -> bool:
    needed = set(fact_ids)
    for claim in kept:
        if not needed <= set(claim["fact_ids"]):
            continue
        folded = claim["text"].casefold()
        if all(value.casefold() in folded for value in values):
            return True
    return False


def _template(text: str, fact_ids: list[str]) -> dict:
    return {"text": text, "fact_ids": fact_ids, "origin": "template"}
