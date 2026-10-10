import json
from functools import lru_cache
from pathlib import Path

from app.config import REPO_ROOT, Settings
from app.providers.base import ProviderResult

GENERIC_OCR = (
    "FIR number VSP/EX/2099/0001. Station: Visakhapatnam Excise Station. "
    "Accused: K. Demo Rao, age 40. Seizure: 12 bottles of illicit liquor. "
    "This is fictional practice text."
)

GENERIC_EXTRACTION = {
    "fir_number": "VSP/EX/2099/0001",
    "occurred_at": "2099-01-01T10:00:00",
    "station": "Visakhapatnam Excise Station",
    "district": "Visakhapatnam",
    "accused": [
        {
            "name": "K. Demo Rao",
            "aliases": [],
            "father_name": None,
            "age": 40,
            "address": "Practice Nagar",
            "phone": None,
        }
    ],
    "vehicles": [],
    "seizures": [{"item": "illicit liquor", "quantity": 12, "unit": "bottles"}],
    "place_of_offence": "Practice Nagar",
    "sections": [],
    "complainant_or_officer": "Practice officer",
}


class MockOcr:
    def __init__(self, settings: Settings) -> None:
        self.model = settings.mock_ocr_model

    def extract_text(self, *, file_path: str, language: str | None) -> ProviderResult:
        story = _story(Path(file_path).name)
        text = story["ocr_text"] if story else GENERIC_OCR
        return ProviderResult(text=text, raw={"model": self.model, "text": text}, spans=[])


class MockLlm:
    def __init__(self, settings: Settings) -> None:
        self.model = settings.mock_llm_model

    def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        response_format: dict | None = None,
    ) -> ProviderResult:
        filename = _filename_from_messages(messages)
        story = _story(filename) if filename else None
        raw = story["extraction"] if story else GENERIC_EXTRACTION
        return ProviderResult(text=_readable(raw), raw=raw, spans=[])


def _filename_from_messages(messages: list[dict[str, str]]) -> str | None:
    for message in messages:
        content = message.get("content") or ""
        marker = "filename:"
        if marker in content:
            return content.split(marker, 1)[1].split("\n", 1)[0].strip()
    return None


def _readable(raw: dict) -> str:
    fir = raw.get("fir_number") or "unknown"
    accused = raw.get("accused") or []
    names = []
    for person in accused:
        if isinstance(person, dict) and person.get("name"):
            names.append(str(person["name"]))
    joined = ", ".join(names) if names else "not found"
    return f"FIR {fir}. Accused: {joined}."


@lru_cache
def _catalog() -> dict[str, dict]:
    path = REPO_ROOT / "sample_data" / "catalog.json"
    if not path.exists():
        return {}
    items = json.loads(path.read_text(encoding="utf-8"))
    return {item["filename"]: item for item in items}


def _story(filename: str) -> dict | None:
    return _catalog().get(filename)
