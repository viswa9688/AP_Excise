"""Score the synthetic resolution set. No network and no database.

The holdout cases were marked in ground_truth.json before this script was run.
Do not move cases into the holdout after seeing the numbers, and do not change
weights to improve the holdout block.
"""

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.resolve.score import Thresholds, choose_person, judge_person  # noqa: E402

DATA = Path(__file__).resolve().parent / "resolution" / "ground_truth.json"
REPORT = Path(__file__).resolve().parent / "reports" / "resolution.md"
AUTO = Thresholds(autolink=True)


def facts(case: dict) -> dict:
    return {
        "names": [case["name"]],
        "aliases": [case["alias"]] if case.get("alias") else [],
        "father": case.get("father"),
        "age": case.get("age"),
        "address": case.get("address"),
        "phones": [case["phone"]] if case.get("phone") else [],
        "vehicles": [case["vehicle"]] if case.get("vehicle") else [],
        "offence_year": case.get("year"),
    }


def district_tokens(case: dict) -> set[str]:
    tokens = set()
    for name in (case.get("district_en"), case.get("district_te")):
        if not name:
            continue
        for part in str(name).replace(",", " ").split():
            token = "".join(char for char in part.casefold() if char.isalnum())
            if token:
                tokens.add(token)
    return tokens


def resolve(cases: list[dict]) -> tuple[dict[str, str], list[dict]]:
    buckets: dict[str, list[dict]] = {}
    owner: dict[str, str] = {}
    queues: list[dict] = []
    for case in sorted(cases, key=lambda item: (item["year"], item["id"])):
        found = []
        for bucket_id, members in buckets.items():
            tokens: set[str] = set()
            for member in members:
                tokens |= district_tokens(member)
            tokens |= district_tokens(case)
            judgement = judge_person(
                case["id"],
                facts(case),
                [(member["id"], facts(member)) for member in members],
                AUTO,
                set(),
                tokens,
            )
            found.append((bucket_id, judgement))
        chosen, waiting = choose_person([item[1] for item in found])
        by_id = {id(item[1]): item[0] for item in found}
        bucket_id = by_id[id(chosen)] if chosen is not None else case["id"]
        if chosen is None:
            buckets[bucket_id] = []
        for judgement in waiting:
            queues.append(
                {
                    "case": case["id"],
                    "score": judgement.score,
                    "reasons": judgement.reasons,
                    "against": judgement.against,
                }
            )
        buckets[bucket_id].append(case)
        owner[case["id"]] = bucket_id
    return owner, queues


def pairs(cases: list[dict], same) -> set[tuple[str, str]]:
    found = set()
    for left, right in itertools.combinations(cases, 2):
        if same(left, right):
            found.add(tuple(sorted((left["id"], right["id"]))))
    return found


def block(cases: list[dict], true_pairs, predicted, queues, holdout: bool) -> list[str]:
    def in_block(pair: tuple[str, str]) -> bool:
        flags = {case["id"]: case["holdout"] for case in cases}
        marked = flags[pair[0]] or flags[pair[1]]
        return marked if holdout else not marked

    true = {pair for pair in true_pairs if in_block(pair)}
    guessed = {pair for pair in predicted if in_block(pair)}
    false_merges = sorted(guessed - true)
    hits = guessed & true
    precision = len(hits) / len(guessed) if guessed else 1.0
    recall = len(hits) / len(true) if true else 1.0
    lines = [
        f"False merges: {len(false_merges)}",
    ]
    for pair in false_merges:
        lines.append(f"- False merge {pair[0]} with {pair[1]}")
    lines.append(f"Pairwise precision: {precision:.2f} ({len(hits)} / {len(guessed) or 0})")
    lines.append(f"Pairwise recall: {recall:.2f} ({len(hits)} / {len(true) or 0})")
    lines.append(f"Correct links: {len(hits)}")
    missed = sorted(true - guessed)
    lines.append(f"Queue is not counted as a merge. Missed true pairs: {len(missed)}")
    by_case = {}
    for item in queues:
        by_case.setdefault(item["case"], item)
    for pair in missed:
        reason = []
        for case_id in pair:
            item = by_case.get(case_id)
            if item:
                reason.append(
                    f"{case_id} queued score {item['score']} "
                    f"for {', '.join(item['reasons'] or ['none'])} "
                    f"against {', '.join(item['against'] or ['none'])}"
                )
        if not reason:
            reason.append("no queue item; the score stayed below a possible match")
        lines.append(f"- Missed {' + '.join(pair)}: {'; '.join(reason)}")
    return lines


def main() -> None:
    payload = json.loads(DATA.read_text())
    cases = payload["cases"]
    owner, queues = resolve(cases)
    true_pairs = pairs(cases, lambda left, right: left["person_id"] == right["person_id"])
    predicted = pairs(cases, lambda left, right: owner[left["id"]] == owner[right["id"]])
    # A person created alone is not a predicted link. pairs() only emits combinations,
    # so a singleton bucket adds nothing.
    lines = [
        "# Resolution evaluation",
        "",
        "Automatic linking is scored here with the switch on, so precision and recall",
        "describe the scorer. The application default keeps that switch off and sends",
        "those same pairs to the human queue. A queue item is not a merge.",
        "",
        f"Cases: {len(cases)}. Holdout cases: {sum(1 for case in cases if case['holdout'])}.",
        f"Queue items while automatic linking is on: {len(queues)}.",
        "",
        "## Seen cases",
        "",
        *block(cases, true_pairs, predicted, queues, holdout=False),
        "",
        "## Holdout cases",
        "",
        "This block was not used to choose weights. Use it to judge whether the scorer generalised.",
        "",
        *block(cases, true_pairs, predicted, queues, holdout=True),
        "",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines))
    print(REPORT)


if __name__ == "__main__":
    main()
