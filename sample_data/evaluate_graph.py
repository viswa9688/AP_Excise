"""Check the person-network builder against a fictional neighbourhood. Opt-in.

    python sample_data/evaluate_graph.py

This script is not imported by the test suite. It does not read the database.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.graph.build import build_network  # noqa: E402

VSP = "vsp"
GNT = "gnt"


def main() -> None:
    checks = [
        _shared_phone_and_vehicle(),
        _no_extra_edges(),
        _hidden_district(),
        _hidden_people_do_not_widen(),
        _possible_pair_is_one_link(),
        _cap_keeps_the_direct_link(),
    ]
    destination = ROOT / "sample_data" / "reports" / "graph.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(_report(checks), encoding="utf-8")
    print(f"Wrote {destination}")
    if any(not item["ok"] for item in checks):
        raise SystemExit(1)


def _shared_phone_and_vehicle() -> dict:
    graph = _graph("a", _pair(), _pair_cases())
    ids = {node["id"] for node in graph["nodes"]}
    kinds = {edge["kind"] for edge in graph["edges"]}
    ok = {"person:b", "phone:9876543210", "vehicle:ap31cd4401"} <= ids and {
        "uses_phone",
        "uses_vehicle",
        "appears_in",
    } <= kinds
    return {"name": "shared phone and vehicle", "ok": ok, "detail": sorted(ids)}


def _no_extra_edges() -> dict:
    graph = _graph("a", _pair(), _pair_cases())
    allowed = {"uses_phone", "uses_vehicle", "appears_in"}
    extra = sorted({edge["kind"] for edge in graph["edges"]} - allowed)
    return {"name": "no extra edge kinds", "ok": extra == [], "detail": extra or ["none"]}


def _hidden_district() -> dict:
    rows = [
        _row("a", VSP, phones=["7012345678"], names=["K. Naidu"], case_id="home"),
        _row("secret", GNT, phones=["07012345678"], names=["S. Babu"], case_id="away"),
    ]
    cases = [_case("home", VSP, "NET-01"), _case("away", GNT, "NET-31")]
    graph = _graph("a", rows, cases)
    dumped = str(graph)
    focus = next(node for node in graph["nodes"] if node["id"] == "person:a")
    phone = next(node for node in graph["nodes"] if node["kind"] == "phone")
    ok = (
        "S. Babu" not in dumped
        and "NET-31" not in dumped
        and phone["id"] == "phone:7012345678"
        and phone["reason"] == "uses_phone"
        and focus["hidden"]["count"] == 1
        and focus["hidden"]["districts"][0]["name_en"] == "Guntur"
        and _graph("secret", rows, cases) is None
    )
    return {
        "name": "hidden district is a count and a district name",
        "ok": ok,
        "detail": [str(focus["hidden"])],
    }


def _hidden_people_do_not_widen() -> dict:
    rows = [_row("a", VSP, phones=["8123400001"], names=["K. Naidu"])]
    rows += [
        _row(f"w{index}", VSP, phones=["8123400001"], names=[f"Wide {index}"]) for index in range(3)
    ]
    rows.append(_row("secret", GNT, phones=["8123400001"], names=["S. Babu"], case_id="away"))
    below = _graph("a", rows, [_case("away", GNT, "NET-31")])
    phone = next(node for node in below["nodes"] if node["kind"] == "phone")
    rows.append(_row("w4", VSP, phones=["8123400001"], names=["Wide 4"]))
    wide = _graph("a", rows, [_case("away", GNT, "NET-31")])
    collapsed = next(node for node in wide["nodes"] if node["kind"] == "phone")
    ok = phone["widely_shared"] is False and collapsed["widely_shared"] is True and collapsed["collapsed"] is True
    return {
        "name": "hidden people do not flip the widely-shared label",
        "ok": ok,
        "detail": [f"four visible plus hidden: {phone['widely_shared']}", f"five visible: {collapsed['widely_shared']}"],
    }


def _possible_pair_is_one_link() -> dict:
    rows = [
        _row("a", VSP, phones=["9988776655"], names=["B. Prasad"]),
        _row("b", VSP, phones=["9988776655"], names=["Bhaskar Prasad"]),
    ]
    graph = _graph("a", rows, [], possible=[{"left": "a", "right": "b", "sources": []}])
    kinds = {edge["kind"] for edge in graph["edges"]}
    focus = next(node for node in graph["nodes"] if node["id"] == "person:a")
    ok = kinds == {"possible_same_person"} and focus["connections"] == 0 and "phone:9988776655" not in {
        node["id"] for node in graph["nodes"]
    }
    return {"name": "possible pair is not two connected people", "ok": ok, "detail": sorted(kinds)}


def _cap_keeps_the_direct_link() -> dict:
    rows = [
        _row("a", VSP, phones=["9876543210"], names=["K. Naidu"]),
        _row("b", VSP, phones=["9876543210"], names=["M. Rao"]),
    ]
    graph = _graph("a", rows, [], node_cap=2)
    ids = [node["id"] for node in graph["nodes"]]
    ok = ids[0] == "person:a" and "phone:9876543210" in ids and "person:b" not in ids and graph["omitted"] >= 1
    return {
        "name": "a tight cap keeps the direct link",
        "ok": ok,
        "detail": [f"kept {ids}", f"omitted {graph['omitted']}"],
    }


def _pair() -> list[dict]:
    return [
        _row("a", VSP, phones=["+91 98765 43210"], vehicles=["AP 31 CD 4401"], names=["K. Naidu"], case_id="c1"),
        _row("b", VSP, phones=["9876543210"], vehicles=["ap31cd4401"], names=["M. Rao"], case_id="c2"),
    ]


def _pair_cases() -> list[dict]:
    return [_case("c1", VSP, "NET-01"), _case("c2", VSP, "NET-02")]


def _row(person, district, phones=None, vehicles=None, names=None, case_id=None):
    return {
        "id": f"doc-{person}",
        "person_id": person,
        "document_id": f"doc-{person}",
        "district_id": district,
        "phones": phones or [],
        "vehicles": vehicles or [],
        "names": names or [person],
        "case_id": case_id,
        "filename": f"network-{person}.pdf",
        "accused_path": "accused.0",
    }


def _case(case_id, district, fir):
    return {
        "id": case_id,
        "district_id": district,
        "fir_number": fir,
        "status": "open",
        "district_name_en": "Visakhapatnam" if district == VSP else "Guntur",
        "district_name_te": "విశాఖపట్నం" if district == VSP else "గుంటూరు",
        "offence_on": "2019-03-12",
    }


def _graph(focus, rows, cases, possible=None, **kwargs):
    return build_network(
        focus,
        rows,
        cases,
        possible or [],
        {VSP},
        depth=kwargs.get("depth", 2),
        node_cap=kwargs.get("node_cap", 40),
        widely_shared=kwargs.get("widely_shared", 5),
        expand=set(),
    )


def _report(checks: list[dict]) -> str:
    lines = [
        "# Person network report",
        "",
        "Built in memory from fictional appearances. No database and no language service.",
        "A connection is a reviewed phone, vehicle, or case. It is not a finding about a person.",
        "",
    ]
    for item in checks:
        mark = "pass" if item["ok"] else "fail"
        lines.append(f"- {mark}: {item['name']}. {'; '.join(item['detail'])}.")
    lines.append("")
    lines.append(f"Passed {sum(1 for item in checks if item['ok'])} of {len(checks)}.")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
