"""Match many appearances at once, for an import.

Comparing every accused with every other one is too slow for a register of
thousands. Appearances are grouped into blocks first: the same phone, the same
vehicle, or a name that sounds the same in the same village. Only appearances
that share a block are scored, with the same rules as a single upload.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models import Appearance, User
from app.providers.transliterate import phonetic_key
from app.resolve.names import name_tokens
from app.resolve.score import (
    Thresholds,
    _address_tokens,
    _phones,
    _vehicles,
    choose_person,
    judge_person,
)
from app.resolve.service import (
    _appearance_key,
    _districts,
    _link_persons,
    _new_decision,
    _pair_item,
    _record_link,
    _rejected_keys,
    thresholds_from_settings,
)


def block_keys(facts: dict) -> set[tuple[str, ...]]:
    """Ways two appearances can be candidates. Each one is only a reason to compare."""
    keys: set[tuple[str, ...]] = {("phone", phone) for phone in _phones(facts)}
    keys |= {("vehicle", vehicle) for vehicle in _vehicles(facts)}
    # Villages are spelled differently too: "Thupakulagudem" and "Tupakulagudem".
    places = {phonetic_key(place) for place in _address_tokens(facts, set())}
    names = {
        token.phonetic
        for label in (facts.get("names") or []) + (facts.get("aliases") or [])
        for token in name_tokens(label)
        if not token.initial and len(token.phonetic) >= 2
    }
    fathers = {
        token.phonetic
        for token in name_tokens(facts.get("father"))
        if not token.initial and len(token.phonetic) >= 2
    } - names
    for name in names:
        for place in places:
            keys.add(("name", place, name))
        # The same name and father's name, whatever village was written down.
        for father in fathers:
            keys.add(("father", name, father))
    return keys


def match_appearances(
    db: Session,
    targets: Iterable[Appearance],
    *,
    actor_id: uuid.UUID | None,
    thresholds: Thresholds | None = None,
    max_block: int = 60,
) -> dict:
    """Queue (or, with automatic linking on, link) likely matches for the targets."""
    chosen = thresholds or thresholds_from_settings()
    rows = db.query(Appearance).filter(Appearance.status == "active").all()
    by_person: dict[uuid.UUID, list[Appearance]] = defaultdict(list)
    blocks: dict[tuple[str, ...], list[Appearance]] = defaultdict(list)
    for row in rows:
        by_person[row.person_id].append(row)
        for key in block_keys(row.facts):
            blocks[key].append(row)
    districts = _districts(db)
    district_tokens: dict[uuid.UUID, set[str]] = {}
    for district in districts.values():
        tokens = set()
        for name in (district.name_en, district.name_te):
            for part in name.replace(",", " ").split():
                token = "".join(char for char in part.casefold() if char.isalnum())
                if token:
                    tokens.add(token)
        district_tokens[district.id] = tokens
    rejected = _rejected_keys(db)
    judged: set[frozenset[uuid.UUID]] = set()
    counts = {"compared": 0, "queued": 0, "linked": 0}
    for target in targets:
        candidates: set[uuid.UUID] = set()
        for key in block_keys(target.facts):
            members = blocks.get(key, [])
            # A very common name in a big village says little; phones and vehicles always count.
            if key[0] in {"name", "father"} and len(members) > max_block:
                continue
            for other in members:
                if other.person_id != target.person_id and other.document_id != target.document_id:
                    candidates.add(other.person_id)
        judgements = []
        for person_id in candidates:
            pair = frozenset((target.person_id, person_id))
            if pair in judged:
                continue
            judged.add(pair)
            others = [row for row in by_person[person_id] if row.document_id != target.document_id]
            if not others:
                continue
            counts["compared"] += 1
            judgement = judge_person(
                _appearance_key(target),
                target.facts,
                [(_appearance_key(row), row.facts) for row in others],
                chosen,
                rejected,
                district_tokens.get(target.district_id, set()),
            )
            judgements.append((person_id, judgement, others))
        link, waiting = choose_person([item[1] for item in judgements])
        by_judgement = {id(item[1]): item for item in judgements}
        if link is not None:
            item = by_judgement[id(link)]
            before = target.person_id
            _record_link(db, target, item, "auto_link", actor_id)
            if target.person_id != before:
                by_person[before] = [row for row in by_person[before] if row is not target]
                by_person[target.person_id].append(target)
                counts["linked"] += 1
        for judgement in waiting:
            _person_id, judgement, others = by_judgement[id(judgement)]
            match = next(
                (row for row in others if _appearance_key(row) == judgement.match_key), None
            )
            if match is None:
                continue
            db.add(
                _new_decision(
                    kind="queue",
                    score=judgement.score,
                    reasons=judgement.reasons,
                    against=judgement.against,
                    pair=[_pair_item(target), _pair_item(match)],
                    moved=[],
                    left=target,
                    right=match,
                    actor_id=actor_id,
                )
            )
            counts["queued"] += 1
    db.flush()
    return counts


def reject_queued(db: Session, user: User, decisions) -> int:
    """Record queued pairs as reviewed and kept apart, as an officer would."""
    for decision in decisions:
        left = db.get(Appearance, decision.left_appearance_id)
        right = db.get(Appearance, decision.right_appearance_id)
        db.add(
            _new_decision(
                kind="reject",
                score=decision.score,
                reasons=list(decision.reason_codes or []),
                against=list(decision.against_codes or []),
                pair=list(decision.pair or []),
                moved=[],
                left=left,
                right=right,
                actor_id=user.id,
            )
        )
    db.flush()
    return len(decisions)


def confirm_queued(db: Session, user: User, decisions) -> int:
    """Confirm queued pairs as an officer would. Used to give the demo a decision history."""
    confirmed = 0
    for decision in decisions:
        left = db.get(Appearance, decision.left_appearance_id)
        right = db.get(Appearance, decision.right_appearance_id)
        if left is None or right is None or left.person_id == right.person_id:
            continue
        _link_persons(db, user, left.person_id, right.person_id, kind="confirm", source=decision)
        confirmed += 1
    db.flush()
    return confirmed
