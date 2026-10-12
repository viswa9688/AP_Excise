"""Turn reviewed appearances into a focus neighbourhood.

The picture and the text view both use this result. Hidden districts contribute
a count and district names only.
"""

from collections import defaultdict

KIND_RANK = {"person": 0, "phone": 1, "vehicle": 2, "case": 3}


def phone_key(value: str) -> str | None:
    digits = "".join(char for char in value if char.isdigit()).lstrip("0")
    if digits.startswith("91") and len(digits) > 10:
        digits = digits[2:]
    if len(digits) > 10:
        digits = digits[-10:]
    return digits or None


def vehicle_key(value: str) -> str | None:
    compact = "".join(str(value).split()).casefold()
    return compact or None


def build_history(cases: list[dict], allowed: set[str] | None) -> dict:
    visible = []
    hidden_cases: list[dict] = []
    for case in cases:
        if _allowed(allowed, case["district_id"]):
            visible.append(case)
        else:
            hidden_cases.append(case)
    visible.sort(key=lambda case: (case.get("offence_on") is None, case.get("offence_on") or "", case["fir_number"]))
    districts: dict[str, dict] = {}
    for case in hidden_cases:
        districts[case["district_id"]] = {
            "name_en": case["district_name_en"],
            "name_te": case["district_name_te"],
        }
    return {
        "cases": [
            {
                "id": case["id"],
                "fir_number": case["fir_number"],
                "status": case["status"],
                "offence_on": case.get("offence_on"),
                "district_name_en": case["district_name_en"],
                "district_name_te": case["district_name_te"],
            }
            for case in visible
        ],
        "hidden": {
            "count": len(hidden_cases),
            "districts": list(districts.values()),
        },
    }


def build_network(
    focus: str,
    appearances: list[dict],
    cases: list[dict],
    possible: list[dict],
    allowed: set[str] | None,
    *,
    depth: int,
    node_cap: int,
    widely_shared: int,
    expand: set[str],
) -> dict | None:
    by_person: dict[str, list[dict]] = defaultdict(list)
    for row in appearances:
        by_person[row["person_id"]].append(row)
    if focus not in by_person or not any(_allowed(allowed, row["district_id"]) for row in by_person[focus]):
        return None
    case_by_id = {case["id"]: case for case in cases}
    pairs = {
        frozenset((item["left"], item["right"]))
        for item in possible
        if item["left"] != item["right"]
    }
    phones, vehicles = _indexes(by_person)
    wide = _wide(phones, vehicles, by_person, allowed, widely_shared)

    nodes: dict[str, dict] = {}
    _add(nodes, _person_node(focus, 0, by_person, allowed))
    for case in _visible_cases(by_person[focus], case_by_id, allowed):
        _add(nodes, _case_node(case, 1))
    for partner in _partners(focus, pairs):
        if _visible_person(partner, by_person, allowed):
            _add(nodes, _person_node(partner, 1, by_person, allowed))
            for case in _visible_cases(by_person[partner], case_by_id, allowed):
                _add(nodes, _case_node(case, 1))
    _walk_identifiers(
        focus,
        by_person,
        case_by_id,
        pairs,
        phones,
        vehicles,
        wide,
        allowed,
        expand,
        nodes,
        include_others=depth >= 2,
    )
    _mark_connections(nodes, by_person, phones, vehicles, pairs, wide, allowed)
    _mark_hidden(nodes, by_person, case_by_id, phones, vehicles, allowed)
    kept, omitted = _cap(nodes, node_cap)
    edges = _edges(focus, kept, by_person, phones, vehicles, pairs, possible, allowed)
    return {"nodes": list(kept.values()), "edges": edges, "omitted": omitted}


def _walk_identifiers(
    focus,
    by_person,
    case_by_id,
    pairs,
    phones,
    vehicles,
    wide,
    allowed,
    expand,
    nodes,
    *,
    include_others: bool,
) -> None:
    for kind, index in (("phone", phones), ("vehicle", vehicles)):
        for key in _visible_keys_for(focus, by_person, kind, allowed):
            users = index[key]
            visible = _visible_users(users, by_person, allowed)
            others = [
                person
                for person in visible
                if person != focus and frozenset((focus, person)) not in pairs
            ]
            partners_here = [
                person
                for person in visible
                if person != focus and frozenset((focus, person)) in pairs
            ]
            # A number recorded on the focus person's own visible case stays on the
            # picture. A hidden-district co-user is not drawn. An open possible
            # match still suppresses the shared number.
            if not others and partners_here:
                continue
            node_id = f"{kind}:{key}"
            collapsed = (kind, key) in wide and node_id not in expand
            _add(
                nodes,
                _identifier_node(kind, key, 1, by_person, allowed, wide=(kind, key) in wide, collapsed=collapsed),
            )
            if collapsed or not include_others:
                continue
            for person in others:
                _add(nodes, _person_node(person, 2, by_person, allowed))
                for case in _visible_cases(by_person[person], case_by_id, allowed):
                    _add(nodes, _case_node(case, 2))


def _mark_connections(nodes, by_person, phones, vehicles, pairs, wide, allowed) -> None:
    counts = {}
    for person in list(nodes):
        if not person.startswith("person:"):
            continue
        person_id = person.split(":", 1)[1]
        reached = set()
        for kind, index, flag in (
            ("phone", phones, "phone"),
            ("vehicle", vehicles, "vehicle"),
        ):
            for key in _keys_for(person_id, by_person, kind):
                if (flag, key) in wide:
                    continue
                for other in _visible_users(index[key], by_person, allowed):
                    if other == person_id or frozenset((person_id, other)) in pairs:
                        continue
                    reached.add(other)
        counts[person] = len(reached)
    best = max(counts.values(), default=0)
    for person, count in counts.items():
        nodes[person]["connections"] = count
        nodes[person]["most_connected"] = best > 0 and count == best


def _mark_hidden(nodes, by_person, case_by_id, phones, vehicles, allowed) -> None:
    for node_id, node in nodes.items():
        if node["kind"] != "person":
            node["hidden"] = {"count": 0, "districts": []}
            continue
        person_id = node_id.split(":", 1)[1]
        found: dict[str, dict] = {}
        seen: set[str] = set()
        for kind, index in (("phone", phones), ("vehicle", vehicles)):
            for key in _keys_for(person_id, by_person, kind):
                for other in index[key]:
                    if other == person_id or _visible_person(other, by_person, allowed):
                        continue
                    for case in _cases_of(by_person[other], case_by_id):
                        if case["id"] in seen or _allowed(allowed, case["district_id"]):
                            continue
                        seen.add(case["id"])
                        found[case["district_id"]] = {
                            "name_en": case["district_name_en"],
                            "name_te": case["district_name_te"],
                        }
        node["hidden"] = {"count": len(seen), "districts": list(found.values())}


def _edges(focus, kept, by_person, phones, vehicles, pairs, possible, allowed) -> list[dict]:
    edges = []
    seen = set()

    def add(source, target, kind, possible_link, sources):
        key = (kind, source, target)
        if key in seen or source not in kept or target not in kept:
            return
        seen.add(key)
        edges.append(
            {
                "id": f"{kind}:{source}:{target}",
                "source": source,
                "target": target,
                "kind": kind,
                "possible": possible_link,
                "reason": kind,
                "sources": sources,
            }
        )

    for node_id, node in kept.items():
        if node["kind"] != "person":
            continue
        person_id = node_id.split(":", 1)[1]
        for kind, index in (("phone", phones), ("vehicle", vehicles)):
            for key in _keys_for(person_id, by_person, kind):
                if _skip_identifier(person_id, focus, index[key], pairs):
                    continue
                add(
                    node_id,
                    f"{kind}:{key}",
                    f"uses_{kind}",
                    False,
                    _sources(by_person[person_id], allowed, kind, key),
                )
        for row in by_person[person_id]:
            if not row.get("case_id") or not _allowed(allowed, row["district_id"]):
                continue
            add(
                node_id,
                f"case:{row['case_id']}",
                "appears_in",
                False,
                _sources(by_person[person_id], allowed, "case", row["case_id"]),
            )
    for item in possible:
        left = f"person:{item['left']}"
        right = f"person:{item['right']}"
        if left in kept and right in kept:
            visible_sources = [
                {"document_id": source["document_id"], "filename": source.get("filename") or ""}
                for source in item.get("sources") or []
                if _allowed(allowed, source.get("district_id", ""))
            ]
            add(left, right, "possible_same_person", True, visible_sources)
    for node in kept.values():
        if node["kind"] == "phone" and _co_users(node["id"], phones, by_person, pairs, allowed) >= 2:
            node["reason"] = "same_phone"
        if node["kind"] == "vehicle" and _co_users(node["id"], vehicles, by_person, pairs, allowed) >= 2:
            node["reason"] = "same_vehicle"
    return edges


def _co_users(node_id, index, by_person, pairs, allowed) -> int:
    kind, key = node_id.split(":", 1)
    users = [
        person
        for person in _visible_users(index[key], by_person, allowed)
    ]
    counted = []
    for person in users:
        if any(frozenset((person, other)) in pairs for other in users if other != person):
            continue
        counted.append(person)
    return len(counted) if kind else 0


def _skip_identifier(person_id, focus, users, pairs) -> bool:
    if person_id == focus:
        return False
    return any(
        other != person_id and frozenset((person_id, other)) in pairs
        for other in users
    )


def _cap(nodes: dict[str, dict], node_cap: int) -> tuple[dict[str, dict], int]:
    ordered = sorted(nodes.values(), key=lambda node: (node["distance"], KIND_RANK[node["kind"]], node["id"]))
    kept = {node["id"]: node for node in ordered[: max(node_cap, 1)]}
    return kept, len(ordered) - len(kept)


def _add(nodes: dict[str, dict], node: dict) -> None:
    current = nodes.get(node["id"])
    if current is None or node["distance"] < current["distance"]:
        nodes[node["id"]] = node


def _indexes(by_person):
    phones: dict[str, set[str]] = defaultdict(set)
    vehicles: dict[str, set[str]] = defaultdict(set)
    for person_id, rows in by_person.items():
        for row in rows:
            for value in row.get("phones") or []:
                key = phone_key(str(value))
                if key:
                    phones[key].add(person_id)
            for value in row.get("vehicles") or []:
                key = vehicle_key(str(value))
                if key:
                    vehicles[key].add(person_id)
    return phones, vehicles


def _wide(phones, vehicles, by_person, allowed, threshold: int) -> set[tuple[str, str]]:
    found = set()
    for key, people in phones.items():
        if len(_visible_users(people, by_person, allowed)) >= threshold:
            found.add(("phone", key))
    for key, people in vehicles.items():
        if len(_visible_users(people, by_person, allowed)) >= threshold:
            found.add(("vehicle", key))
    return found


def _person_node(person_id, distance, by_person, allowed) -> dict:
    names: list[str] = []
    for row in by_person[person_id]:
        if not _allowed(allowed, row["district_id"]):
            continue
        for name in row.get("names") or []:
            if name not in names:
                names.append(str(name))
    return {
        "id": f"person:{person_id}",
        "kind": "person",
        "label": ", ".join(names),
        "distance": distance,
        "connections": 0,
        "most_connected": False,
        "widely_shared": False,
        "collapsed": False,
        "reason": "person",
        "hidden": {"count": 0, "districts": []},
    }


def _identifier_node(kind, key, distance, by_person, allowed, *, wide, collapsed) -> dict:
    label = key
    for row in _rows_with(by_person, kind, key):
        if not _allowed(allowed, row["district_id"]):
            continue
        values = row.get("phones") if kind == "phone" else row.get("vehicles")
        for value in values or []:
            current = phone_key(str(value)) if kind == "phone" else vehicle_key(str(value))
            if current == key:
                label = str(value)
                break
    return {
        "id": f"{kind}:{key}",
        "kind": kind,
        "label": label,
        "distance": distance,
        "connections": 0,
        "most_connected": False,
        "widely_shared": wide,
        "collapsed": collapsed,
        "reason": f"uses_{kind}",
        "hidden": {"count": 0, "districts": []},
    }


def _case_node(case, distance) -> dict:
    return {
        "id": f"case:{case['id']}",
        "kind": "case",
        "label": case["fir_number"],
        "distance": distance,
        "connections": 0,
        "most_connected": False,
        "widely_shared": False,
        "collapsed": False,
        "reason": "appears_in",
        "status": case["status"],
        "district_name_en": case["district_name_en"],
        "district_name_te": case["district_name_te"],
        "hidden": {"count": 0, "districts": []},
    }


def _visible_keys_for(person_id, by_person, kind, allowed) -> set[str]:
    found = set()
    field = "phones" if kind == "phone" else "vehicles"
    normalise = phone_key if kind == "phone" else vehicle_key
    for row in by_person[person_id]:
        if not _allowed(allowed, row["district_id"]):
            continue
        for value in row.get(field) or []:
            key = normalise(str(value))
            if key:
                found.add(key)
    return found


def _keys_for(person_id, by_person, kind) -> set[str]:
    found = set()
    field = "phones" if kind == "phone" else "vehicles"
    normalise = phone_key if kind == "phone" else vehicle_key
    for row in by_person[person_id]:
        for value in row.get(field) or []:
            key = normalise(str(value))
            if key:
                found.add(key)
    return found


def _visible_users(people: set[str], by_person, allowed) -> set[str]:
    return {person for person in people if _visible_person(person, by_person, allowed)}


def _visible_person(person_id, by_person, allowed) -> bool:
    return any(_allowed(allowed, row["district_id"]) for row in by_person.get(person_id, []))


def _visible_cases(rows, case_by_id, allowed) -> list[dict]:
    found = []
    seen = set()
    for row in rows:
        case_id = row.get("case_id")
        if not case_id or case_id in seen or not _allowed(allowed, row["district_id"]):
            continue
        case = case_by_id.get(case_id)
        if case is None or not _allowed(allowed, case["district_id"]):
            continue
        seen.add(case_id)
        found.append(case)
    return found


def _cases_of(rows, case_by_id) -> list[dict]:
    found = []
    seen = set()
    for row in rows:
        case_id = row.get("case_id")
        if not case_id or case_id in seen:
            continue
        case = case_by_id.get(case_id)
        if case is None:
            continue
        seen.add(case_id)
        found.append(case)
    return found


def _partners(person_id, pairs) -> set[str]:
    found = set()
    for pair in pairs:
        if person_id in pair:
            found.update(pair - {person_id})
    return found


def _rows_with(by_person, kind, key):
    field = "phones" if kind == "phone" else "vehicles"
    normalise = phone_key if kind == "phone" else vehicle_key
    for rows in by_person.values():
        for row in rows:
            for value in row.get(field) or []:
                if normalise(str(value)) == key:
                    yield row
                    break


def _sources(rows, allowed, kind, key) -> list[dict]:
    found = []
    seen = set()
    for row in rows:
        if not _allowed(allowed, row["district_id"]) or row["document_id"] in seen:
            continue
        if kind == "case" and row.get("case_id") != key:
            continue
        if kind in {"phone", "vehicle"}:
            values = row.get("phones") if kind == "phone" else row.get("vehicles")
            normalise = phone_key if kind == "phone" else vehicle_key
            if key not in {normalise(str(value)) for value in values or []}:
                continue
        seen.add(row["document_id"])
        found.append({"document_id": row["document_id"], "filename": row.get("filename") or ""})
    return found


def _allowed(allowed: set[str] | None, district_id: str) -> bool:
    return allowed is None or district_id in allowed
