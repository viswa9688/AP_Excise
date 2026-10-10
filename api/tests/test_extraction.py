import json
from io import BytesIO
from urllib.error import HTTPError

import pytest
from app.config import Settings
from app.extract.errors import EXTRACT_FAILED, ExtractError
from app.extract.normalise import check_value
from app.extract.service import extract_fields
from app.extract.sources import locate
from app.officer_messages import KEY_REJECTED, NOT_CONFIGURED, OCR_KEY_MISSING, SERVICE_BUSY
from app.providers.base import ProviderResult
from app.providers.mock import GENERIC_EXTRACTION, GENERIC_OCR, MockLlm, MockOcr
from app.providers.registry import resolve_providers
from app.providers.sarvam import SarvamCallError, SarvamLlm, SarvamOcr, SarvamRateLimit, chat_url

DATABASE = "postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test"


def _settings(**overrides) -> Settings:
    values = {
        "app_env": "dev",
        "database_url": DATABASE,
        "jwt_secret": "test-secret-not-the-dev-default-32b",
        "ocr_provider": "mock",
        "llm_provider": "mock",
        "embedding_provider": "sarvam",
        "speech_provider": "sarvam",
    }
    values.update(overrides)
    return Settings(**values)


def _field(value: str, source: str | None = None, confidence: float = 0.9) -> dict:
    return {
        "value": value,
        "confidence": confidence,
        "source": value if source is None else source,
        "transliteration": None,
    }


def _empty() -> dict:
    return {
        "fir_number": None,
        "offence_at": None,
        "registered_at": None,
        "station": None,
        "district": None,
        "place_of_offence": None,
        "accused": [],
        "vehicles": [],
        "seizures": [],
        "sections": [],
        "complainant": None,
    }


def _chat(payload: dict, usage: dict | None = None):
    def chat(messages, response_format=None):
        return ProviderResult(
            text=json.dumps(payload),
            raw={"usage": usage or {"prompt_tokens": 2, "completion_tokens": 1}, "content": "x"},
            spans=[],
        )

    return chat


def test_provider_defaults_are_empty():
    assert Settings.model_fields["ocr_provider"].default == ""
    assert Settings.model_fields["llm_provider"].default == ""


def test_missing_ocr_provider_uses_mock():
    resolved = resolve_providers(_settings(ocr_provider=""))
    assert resolved.ocr == "mock"
    assert resolved.ocr_notice == "missing"
    assert isinstance(resolved.providers.ocr, MockOcr)
    assert not isinstance(resolved.providers.ocr, SarvamOcr)


def test_unrecognised_ocr_provider_uses_mock():
    resolved = resolve_providers(_settings(ocr_provider="not-a-provider"))
    assert resolved.ocr == "mock"
    assert resolved.ocr_notice == "unrecognised"
    assert isinstance(resolved.providers.ocr, MockOcr)


def test_missing_llm_provider_uses_mock():
    resolved = resolve_providers(_settings(llm_provider=""))
    assert resolved.llm == "mock"
    assert resolved.llm_notice == "missing"
    assert isinstance(resolved.providers.llm, MockLlm)


def test_unrecognised_llm_provider_uses_mock():
    resolved = resolve_providers(_settings(llm_provider="not-a-provider"))
    assert resolved.llm == "mock"
    assert resolved.llm_notice == "unrecognised"
    assert isinstance(resolved.providers.llm, MockLlm)


def test_explicit_sarvam_ocr_is_selected():
    resolved = resolve_providers(_settings(ocr_provider="sarvam", sarvam_api_key=""))
    assert resolved.ocr == "sarvam"
    assert resolved.ocr_notice is None
    assert isinstance(resolved.providers.ocr, SarvamOcr)
    with pytest.raises(SarvamCallError) as caught:
        resolved.providers.ocr.extract_text(file_path="page.pdf", language=None)
    assert caught.value.officer_message == OCR_KEY_MISSING


def test_source_offsets_are_local():
    text = "FIR number VSP/EX/2099/0001. Accused: K.  Demo Rao."
    assert locate(text, "VSP/EX/2099/0001") == (11, 27)
    start, end = locate(text, "k. demo rao")
    assert text[start:end].replace("  ", " ") == "K. Demo Rao"


def test_small_spelling_difference_still_matches():
    text = "The accused is Ramessh Babu of the village."
    found = locate(text, "Ramesh Babu")
    assert found is not None
    assert "Ramessh" in text[found[0] : found[1]] or "Ramesh" in text[found[0] : found[1]]


def test_unsourced_field_is_dropped():
    body = _empty()
    body["fir_number"] = _field("VSP/EX/2099/0001")
    body["place_of_offence"] = _field("Invented Lane That Is Nowhere")
    seen = {}

    def chat(messages, response_format=None):
        seen["format"] = response_format
        seen["prompt"] = messages[0]["content"]
        return ProviderResult(
            text=json.dumps(body),
            raw={"usage": {"prompt_tokens": 5, "completion_tokens": 4}, "content": "x"},
            spans=[],
        )

    result = extract_fields(
        ocr_text=GENERIC_OCR,
        filename="note.pdf",
        chat=chat,
        model_name="test-model",
        ocr_spans=[{"page": 2, "start_offset": 0, "end_offset": 80, "box": [1, 2, 3, 4]}],
    )
    fields = {item["path"]: item for item in result.raw["fields"]}
    assert "place_of_offence" not in fields
    assert result.raw["dropped"][0]["path"] == "place_of_offence"
    assert result.raw["dropped"][0]["reason"] == "source_not_found"
    assert fields["fir_number"]["start_offset"] == GENERIC_OCR.find("VSP/EX/2099/0001")
    assert fields["fir_number"]["page"] == 2
    assert fields["fir_number"]["box"] == [1, 2, 3, 4]
    assert seen["format"]["json_schema"]["strict"] is True
    assert "untrusted" in seen["prompt"].lower()
    assert "filename: note.pdf" in result.raw["prompt"]


def test_repair_then_success_sums_tokens():
    calls = {"n": 0}

    def chat(messages, response_format=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return ProviderResult(
                text="not json",
                raw={"usage": {"prompt_tokens": 3, "completion_tokens": 1}},
                spans=[],
            )
        body = _empty()
        body["fir_number"] = _field("VSP/EX/2099/0001")
        return ProviderResult(
            text=json.dumps(body),
            raw={"usage": {"prompt_tokens": 4, "completion_tokens": 2}, "auth_header": "bearer"},
            spans=[],
        )

    result = extract_fields(ocr_text=GENERIC_OCR, filename="note.pdf", chat=chat, model_name="m")
    assert calls["n"] == 2
    assert result.raw["usage"]["prompt_tokens"] == 7
    assert result.raw["usage"]["completion_tokens"] == 3
    assert result.raw["fields"][0]["path"] == "fir_number"


def test_repair_then_failure_is_readable():
    def chat(messages, response_format=None):
        return ProviderResult(
            text="still not json",
            raw={"usage": {"prompt_tokens": 1, "completion_tokens": 1}},
            spans=[],
        )

    with pytest.raises(ExtractError) as caught:
        extract_fields(ocr_text=GENERIC_OCR, filename="note.pdf", chat=chat, model_name="m")
    assert caught.value.message == EXTRACT_FAILED
    assert caught.value.audit_extra["prompt_version"] == "extract-v1"
    assert "still not json" in caught.value.stored["model_output"]


def test_legacy_catalog_keeps_only_sourced_values():
    def chat(messages, response_format=None):
        return ProviderResult(text="ignored", raw=GENERIC_EXTRACTION, spans=[])

    result = extract_fields(
        ocr_text=GENERIC_OCR, filename="note.pdf", chat=chat, model_name="mock-extract"
    )
    fields = {item["path"]: item for item in result.raw["fields"]}
    assert fields["fir_number"]["value"] == "VSP/EX/2099/0001"
    assert fields["accused.0.name"]["value"] == "K. Demo Rao"
    assert "accused.0.phone" not in fields
    assert any(item["path"] == "accused.0.address" for item in result.raw["dropped"])
    assert result.raw["usage"]["prompt_tokens"] == 0


def test_normalisers_flag_bad_values_and_keep_them():
    assert check_value("vehicles.0.registration_number", "ap 31 ab 1234") == ("AP31AB1234", None)
    flagged = check_value("vehicles.0.registration_number", "AP07BX909O")
    assert flagged[0] == "AP07BX909O"
    assert flagged[1]
    assert check_value("accused.0.phone", "+91 98480 12345") == ("9848012345", None)
    assert check_value("offence_at", "12/03/2024")[0] == "2024-03-12T00:00"
    assert check_value("seizures.0.unit", "సీసాలు") == ("bottle", None)
    assert check_value("seizures.0.quantity", "1.5") == ("1.5", None)
    section = check_value("sections.0.section", "Excise")
    assert section[0] == "Excise"
    assert section[1]


def test_flagged_vehicle_is_kept():
    body = _empty()
    body["vehicles"] = [
        {"registration_number": _field("AP07BX909O"), "type": None},
    ]
    text = "Vehicle AP07BX909O was seized."
    result = extract_fields(ocr_text=text, filename="note.pdf", chat=_chat(body), model_name="m")
    field = result.raw["fields"][0]
    assert field["value"] == "AP07BX909O"
    assert field["validation"] == "flagged"


def test_chat_url_follows_the_model_id():
    assert chat_url("https://api.sarvam.ai", "sarvam-105b").endswith("/v1/chat/completions")
    assert chat_url("https://api.sarvam.ai", "glm5.3").endswith("/v2/chat/completions")


def test_empty_key_does_not_call_the_network(monkeypatch):
    def forbid(request, timeout=60):
        raise AssertionError("network")

    monkeypatch.setattr("urllib.request.urlopen", forbid)
    llm = SarvamLlm(
        _settings(llm_provider="sarvam", sarvam_api_key="", sarvam_llm_model="sarvam-105b")
    )
    with pytest.raises(SarvamCallError) as caught:
        llm.complete(messages=[{"role": "user", "content": "hello"}])
    assert caught.value.officer_message == NOT_CONFIGURED


def test_subscription_key_then_bearer(monkeypatch):
    secret = "test-key-value"
    calls = []

    def fake(request, timeout=60):
        calls.append(request)
        if len(calls) == 1:
            body = json.dumps({"error": secret}).encode()
            raise HTTPError(
                "https://api.sarvam.ai/v1/chat/completions", 403, "no", None, BytesIO(body)
            )
        payload = {
            "model": "sarvam-105b",
            "choices": [{"message": {"content": "{}"}}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10},
        }
        return _Response(json.dumps(payload).encode())

    monkeypatch.setattr("urllib.request.urlopen", fake)
    llm = SarvamLlm(
        _settings(llm_provider="sarvam", sarvam_api_key=secret, sarvam_llm_model="sarvam-105b")
    )
    result = llm.complete(
        messages=[{"role": "user", "content": "hello"}],
        response_format={"type": "json_schema", "json_schema": {"name": "fir_extraction"}},
    )
    assert result.raw["auth_header"] == "bearer"
    first = {key.lower(): value for key, value in calls[0].header_items()}
    second = {key.lower(): value for key, value in calls[1].header_items()}
    assert first["api-subscription-key"] == secret
    assert "authorization" not in first
    assert second["authorization"] == f"Bearer {secret}"
    assert "api-subscription-key" not in second
    sent = json.loads(calls[0].data.decode())
    assert sent["temperature"] == 0
    assert sent["stream"] is False
    assert sent["reasoning_effort"] is None
    assert "top_p" not in sent
    assert sent["model"] == "sarvam-105b"
    assert secret not in result.text


def test_rate_limit_is_not_retried_for_upload(monkeypatch):
    calls = {"n": 0}

    def fake(request, timeout=60):
        calls["n"] += 1
        body = b'{"error":"rate"}'
        raise HTTPError(
            "https://api.sarvam.ai/v1/chat/completions", 429, "busy", None, BytesIO(body)
        )

    monkeypatch.setattr("urllib.request.urlopen", fake)
    llm = SarvamLlm(
        _settings(
            llm_provider="sarvam",
            sarvam_api_key="test-key-value",
            sarvam_llm_model="sarvam-105b",
        )
    )
    with pytest.raises(SarvamRateLimit) as caught:
        llm.complete(messages=[{"role": "user", "content": "hello"}])
    assert calls["n"] == 1
    assert caught.value.officer_message == SERVICE_BUSY


def test_rejected_key_is_redacted(monkeypatch):
    secret = "test-key-value"

    def fake(request, timeout=60):
        body = f"invalid {secret}".encode()
        raise HTTPError(
            "https://api.sarvam.ai/v1/chat/completions", 403, "no", None, BytesIO(body)
        )

    monkeypatch.setattr("urllib.request.urlopen", fake)
    llm = SarvamLlm(
        _settings(llm_provider="sarvam", sarvam_api_key=secret, sarvam_llm_model="sarvam-105b")
    )
    with pytest.raises(SarvamCallError) as caught:
        llm.complete(messages=[{"role": "user", "content": "hello"}])
    assert caught.value.officer_message == KEY_REJECTED
    assert secret not in caught.value.technical
    assert secret not in str(caught.value)


class _Response:
    def __init__(self, body: bytes) -> None:
        self.status = 200
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False
