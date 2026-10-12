"""Facts-of-the-case narrative. Verification is the existing summary checker."""

import json
from pathlib import Path

from app.errors import APIError
from app.summaries.verify import mock_claim_dicts, settle

PROMPT_VERSION = "facts-v1"
_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "drafts" / "facts-v1.txt"
_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "facts_of_the_case",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["claims"],
            "properties": {
                "claims": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["text", "fact_ids"],
                        "properties": {
                            "text": {"type": "string"},
                            "fact_ids": {
                                "type": "array",
                                "minItems": 1,
                                "items": {"type": "string"},
                            },
                        },
                    },
                }
            },
        },
    },
}


_FAIL = "The narrative could not be written. No draft was stored."
_SKIP = {"particular", "document", "timeline"}


def narrative_claims(facts: list[dict], *, provider: str, chat=None):
    pack = [fact for fact in facts if fact.get("kind") not in _SKIP]
    if provider == "mock" and chat is None:
        kept, dropped = settle(mock_claim_dicts(pack), pack)
        return kept, dropped, "", ""
    if chat is None:
        raise APIError(502, "draft_failed", _FAIL)
    raw_prompt = _PROMPT.read_text(encoding="utf-8")
    prompt = raw_prompt.replace("{{facts}}", json.dumps(pack, ensure_ascii=False))
    try:
        result = chat([{"role": "user", "content": prompt}], response_format=_SCHEMA)
    except Exception as exc:
        raise APIError(502, "draft_failed", _FAIL) from exc
    output = result.text or ""
    if not output.strip():
        raise APIError(502, "draft_failed", _FAIL)
    try:
        payload = json.loads(output)
        raw = payload["claims"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise APIError(502, "draft_failed", _FAIL) from exc
    kept, dropped = settle(raw, pack)
    return kept, dropped, prompt, output
