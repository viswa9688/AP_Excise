"""Explainable appearance scoring. Weighted rules, no linkage library."""

from dataclasses import dataclass, field

from app.providers.transliterate import phonetic_key
from app.resolve.names import NameToken, name_tokens

PHONE_WEIGHT = 50
VEHICLE_WEIGHT = 45
NAME_WEIGHT = 25
INITIAL_WEIGHT = 10
INITIAL_CONFLICT = -25
NAME_CAP = 30
FATHER_WEIGHT = 20
FATHER_CONFLICT = -40
AGE_WEIGHT = 10
AGE_CONFLICT = -30
ADDRESS_WEIGHT = 20
_ADDRESS_STOP = {"andhra", "pradesh", "district", "india", "village", "street", "road", "nagar"}


@dataclass(frozen=True)
class Thresholds:
    auto_min: int = 85
    review_min: int = 45
    autolink: bool = False


@dataclass
class Score:
    total: int = 0
    reasons: list[str] = field(default_factory=list)
    against: list[str] = field(default_factory=list)
    hard_against: bool = False
    strong: bool = False
    name_support: bool = False
    non_name: bool = False


@dataclass
class Judgement:
    kind: str
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    against: list[str] = field(default_factory=list)
    match_key: str | None = None
    contradicts_key: str | None = None


def _digits(value: str) -> str:
    digits = "".join(char for char in value if char.isdigit())
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def _phones(facts: dict) -> set[str]:
    return {phone for phone in (_digits(str(item)) for item in facts.get("phones") or []) if phone}


def _vehicles(facts: dict) -> set[str]:
    found = set()
    for item in facts.get("vehicles") or []:
        cleaned = "".join(char for char in str(item).upper() if char.isalnum())
        if cleaned:
            found.add(cleaned)
    return found


def _age(facts: dict) -> int | None:
    value = facts.get("age")
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    digits = "".join(char for char in str(value) if char.isdigit())
    return int(digits) if digits else None


def _year(facts: dict) -> int | None:
    value = facts.get("offence_year")
    if isinstance(value, int):
        return value
    return None


def _labels(facts: dict) -> list[str]:
    return [str(item) for item in (facts.get("names") or []) + (facts.get("aliases") or []) if item]


def _address_tokens(facts: dict, district_tokens: set[str]) -> set[str]:
    address = facts.get("address") or ""
    tokens = set()
    for raw in str(address).replace(",", " ").split():
        token = "".join(char for char in raw.casefold() if char.isalnum())
        if len(token) >= 4 and token not in _ADDRESS_STOP and token not in district_tokens:
            tokens.add(token)
    return tokens


def _name_agreement(
    left: list[NameToken], right: list[NameToken]
) -> tuple[bool, bool, bool]:
    substantial_left = [token for token in left if not token.initial and token.phonetic]
    substantial_right = [token for token in right if not token.initial and token.phonetic]
    # Every full word of the shorter name has to appear in the other one.
    # One shared word, such as a family name or "Rao", is not a name match.
    shorter, longer = sorted((substantial_left, substantial_right), key=len)
    keys = {token.phonetic for token in longer} | {token.latin for token in longer}
    matched = bool(shorter) and all(
        token.phonetic in keys or token.latin in keys for token in shorter
    )
    initial = False
    conflict = False
    for side, other_side in ((left, right), (right, left)):
        own = {token.phonetic for token in side if not token.initial}
        # Words on the other side that this name does not already spell out.
        spare = [token for token in other_side if not token.initial and token.phonetic not in own]
        for one in side:
            if not one.initial:
                continue
            letter = one.latin[:1]
            if any(token.latin.startswith(letter) for token in spare):
                initial = True
            elif spare:
                # "R. Venkata Ramana" cannot be "Sadhu Venkata Ramana".
                conflict = True
    return matched, initial and not conflict, conflict


# Common endings of a father's given name. Sharing one says nothing.
_FATHER_STOP = {"r", "rd", "nd", "bb", "kmr", "svm", "rj"}


def _father_keys(facts: dict) -> set[str]:
    return {
        token.phonetic
        for token in name_tokens(facts.get("father"))
        if not token.initial and token.phonetic
    }


def _own_keys(facts: dict) -> set[str]:
    return {token.phonetic for token in name_tokens_of(facts) if not token.initial}


def _father_relation(left: dict, right: dict) -> str | None:
    left_keys = _father_keys(left)
    right_keys = _father_keys(right)
    if not left_keys or not right_keys:
        return None
    # A father and son share the family name, so it says nothing about the father.
    own = _own_keys(left) | _own_keys(right)
    if left_keys - own and right_keys - own:
        left_keys, right_keys = left_keys - own, right_keys - own
    if left_keys - _FATHER_STOP and right_keys - _FATHER_STOP:
        left_keys, right_keys = left_keys - _FATHER_STOP, right_keys - _FATHER_STOP
    if left_keys & right_keys:
        return "father_match"
    return "father_conflict"


def _age_relation(left: dict, right: dict) -> str | None:
    left_age = _age(left)
    right_age = _age(right)
    if left_age is None or right_age is None:
        return None
    gap = abs(left_age - right_age)
    left_year = _year(left)
    right_year = _year(right)
    years = abs(left_year - right_year) if left_year is not None and right_year is not None else 0
    if gap <= years + 3:
        return "age_compatible"
    if gap > years + 10:
        return "age_conflict"
    return None


def score_pair(left: dict, right: dict, district_tokens: set[str] | None = None) -> Score:
    district_tokens = {token.casefold() for token in (district_tokens or set())}
    score = Score()
    if _phones(left) & _phones(right):
        score.total += PHONE_WEIGHT
        score.reasons.append("same_phone")
        score.strong = True
        score.non_name = True
    if _vehicles(left) & _vehicles(right):
        score.total += VEHICLE_WEIGHT
        score.reasons.append("same_vehicle")
        score.strong = True
        score.non_name = True
    matched, initial, initial_conflict = _name_agreement(
        name_tokens_of(left), name_tokens_of(right)
    )
    name_points = 0
    if matched:
        name_points += NAME_WEIGHT
        score.reasons.append("name_match")
        score.name_support = True
    if initial:
        name_points += INITIAL_WEIGHT
        score.reasons.append("name_initial")
        score.name_support = True
    score.total += min(NAME_CAP, name_points)
    if initial_conflict:
        score.total += INITIAL_CONFLICT
        score.against.append("initial_conflict")
    father = _father_relation(left, right)
    if father == "father_match":
        score.total += FATHER_WEIGHT
        score.reasons.append("father_match")
        score.non_name = True
    elif father == "father_conflict":
        score.total += FATHER_CONFLICT
        score.against.append("father_conflict")
        score.hard_against = True
    age = _age_relation(left, right)
    if age == "age_compatible":
        score.total += AGE_WEIGHT
        score.reasons.append("age_compatible")
        score.non_name = True
    elif age == "age_conflict":
        score.total += AGE_CONFLICT
        score.against.append("age_conflict")
        score.hard_against = True
    # Compare villages by sound, so "Thupakulagudem" and "Tupakulagudem" agree.
    overlap = {phonetic_key(token) for token in _address_tokens(left, district_tokens)} & {
        phonetic_key(token) for token in _address_tokens(right, district_tokens)
    }
    if overlap:
        score.total += ADDRESS_WEIGHT
        score.reasons.append("address_overlap")
        score.non_name = True
    return score


def name_tokens_of(facts: dict) -> list[NameToken]:
    tokens: list[NameToken] = []
    for label in _labels(facts):
        tokens.extend(name_tokens(label))
    return tokens


def classify(score: Score, thresholds: Thresholds) -> str:
    would_auto = (
        score.total >= thresholds.auto_min
        and score.strong
        and score.name_support
        and not score.hard_against
    )
    # A shared phone or vehicle still needs a person when the fathers or ages disagree.
    # Age or address alone does not.
    if score.hard_against and score.strong:
        return "queue"
    if score.hard_against:
        return "none"
    if would_auto and thresholds.autolink:
        return "auto"
    if would_auto:
        return "queue"
    # Father, age and village alone fit too many people. The name has to agree too.
    if score.non_name and score.name_support and score.total >= thresholds.review_min:
        return "queue"
    return "none"


def choose_person(judgements: list[Judgement]) -> tuple[Judgement | None, list[Judgement]]:
    """One clean automatic link is kept. Any other candidate stays in the queue.

    Two automatic candidates are both queued. A contradiction on a different person
    does not cancel the person whose appearances all agree.
    """
    autos = [item for item in judgements if item.kind == "auto"]
    queues = [item for item in judgements if item.kind == "queue"]
    if len(autos) == 1:
        return autos[0], queues
    for item in autos:
        item.kind = "queue"
    return None, autos + queues


def judge_person(
    new_key: str,
    new_facts: dict,
    others: list[tuple[str, dict]],
    thresholds: Thresholds,
    rejected: set[frozenset[str]] | None = None,
    district_tokens: set[str] | None = None,
) -> Judgement:
    """Score a new appearance against every appearance already on one person."""
    rejected = rejected or set()
    if not others:
        return Judgement(kind="none")
    open_rows = []
    for key, facts in others:
        if frozenset((new_key, key)) in rejected:
            continue
        pair_score = score_pair(new_facts, facts, district_tokens)
        open_rows.append((key, pair_score, classify(pair_score, thresholds)))
    if not open_rows:
        return Judgement(kind="none")
    hard = [row for row in open_rows if row[1].hard_against]
    support = [row for row in open_rows if row[2] in {"auto", "queue"} and not row[1].hard_against]
    if hard:
        # A father or age clash blocks an automatic link. It reaches the queue only
        # when a phone or vehicle is shared, or another appearance on that person
        # already looks like a possible match.
        cited = hard[0]
        if not support and not any(row[1].strong for row in hard):
            return Judgement(kind="none")
        best = max(support, key=lambda row: row[1].total) if support else cited
        reasons = list(dict.fromkeys(best[1].reasons))
        if "contradicts" not in reasons:
            reasons.append("contradicts")
        return Judgement(
            kind="queue",
            score=best[1].total,
            reasons=reasons,
            against=list(cited[1].against),
            match_key=cited[0],
            contradicts_key=cited[0],
        )
    if thresholds.autolink and all(row[2] == "auto" for row in open_rows):
        best = max(open_rows, key=lambda row: row[1].total)
        reasons: list[str] = []
        for row in open_rows:
            for code in row[1].reasons:
                if code not in reasons:
                    reasons.append(code)
        return Judgement(kind="auto", score=best[1].total, reasons=reasons, match_key=best[0])
    if support:
        best = max(support, key=lambda row: row[1].total)
        return Judgement(
            kind="queue",
            score=best[1].total,
            reasons=list(best[1].reasons),
            against=list(best[1].against),
            match_key=best[0],
        )
    return Judgement(kind="none")
