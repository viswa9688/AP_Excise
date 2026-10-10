import json
import urllib.error
import urllib.request

from app.config import Settings
from app.officer_messages import EXTRACT_FAILED, KEY_REJECTED, NOT_CONFIGURED, SERVICE_BUSY
from app.providers.base import ProviderResult
from app.redact import redact

# These ids select the chat endpoint documented by Sarvam. They are not a default model.
_V2_MODELS = {"glm5.3", "gemma4", "deepseekv4.1-flash"}


class SarvamCallError(Exception):
    def __init__(
        self,
        officer_message: str,
        technical: str,
        status: int | None = None,
        audit_extra: dict | None = None,
    ) -> None:
        self.officer_message = officer_message
        self.technical = technical
        self.status = status
        self.audit_extra = audit_extra or {}
        super().__init__(officer_message)


class SarvamRateLimit(SarvamCallError):
    pass


class SarvamOcr:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.sarvam_api_key
        self.base_url = settings.sarvam_base_url.rstrip("/")
        self.model = settings.sarvam_ocr_model
        self.language = settings.sarvam_ocr_language
        self.poll_seconds = settings.sarvam_ocr_poll_seconds
        self.timeout_seconds = settings.sarvam_ocr_timeout_seconds
        self.min_interval = 0.0

    def extract_text(self, *, file_path: str, language: str | None) -> ProviderResult:
        from app.providers.docai import digitise_file

        return digitise_file(self, file_path, language)


class SarvamLlm:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.sarvam_api_key
        self.base_url = settings.sarvam_base_url.rstrip("/")
        self.model = settings.sarvam_llm_model
        self.max_tokens = settings.sarvam_llm_max_tokens

    def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        response_format: dict | None = None,
    ) -> ProviderResult:
        chosen = (model or self.model).strip()
        if not self.api_key.strip() or not chosen:
            raise SarvamCallError(NOT_CONFIGURED, "key or model is not configured")
        payload: dict = {
            "model": chosen,
            "messages": messages,
            "temperature": 0,
            "n": 1,
            "stream": False,
            "max_tokens": self.max_tokens,
            # Medium reasoning spends the whole token budget and returns no JSON.
            "reasoning_effort": None,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        url = chat_url(self.base_url, chosen)
        status, body = _post(url, payload, _headers(self.api_key, "api-subscription-key"))
        header_name = "api-subscription-key"
        if status in {401, 403}:
            status, body = _post(url, payload, _headers(self.api_key, "bearer"))
            header_name = "bearer"
        return _interpret(status, body, header_name, chosen, self.api_key)


class SarvamEmbeddings:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.sarvam_api_key
        self.base_url = settings.sarvam_base_url
        self.model = settings.sarvam_embedding_model

    def embed(self, *, texts: list[str]) -> list[list[float]]:
        configured = self.model or "unset"
        raise NotImplementedError(
            f"Sarvam embeddings are not implemented yet (model configured: {configured})"
        )


class SarvamSpeech:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.sarvam_api_key
        self.base_url = settings.sarvam_base_url
        self.model = settings.sarvam_speech_model

    def transcribe(self, *, file_path: str, language: str | None) -> str:
        configured = self.model or "unset"
        raise NotImplementedError(
            f"Sarvam speech is not implemented yet (model configured: {configured})"
        )


def chat_url(base_url: str, model: str) -> str:
    path = "/v2/chat/completions" if model in _V2_MODELS else "/v1/chat/completions"
    return f"{base_url.rstrip('/')}{path}"


def _headers(api_key: str, kind: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if kind == "bearer":
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        headers["api-subscription-key"] = api_key
    return headers


def _post(url: str, payload: dict, headers: dict[str, str]) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, body
    except urllib.error.URLError as exc:
        reason = redact(str(exc.reason), headers.get("api-subscription-key", ""))
        bearer = headers.get("Authorization", "")
        if bearer.startswith("Bearer "):
            reason = redact(reason, bearer.removeprefix("Bearer "))
        raise SarvamCallError(SERVICE_BUSY, f"network: {reason}") from exc


def _interpret(
    status: int, body: str, header_name: str, model: str, api_key: str
) -> ProviderResult:
    technical = f"HTTP {status}: {redact(body, api_key)[:1500]}"
    if status == 429:
        raise SarvamRateLimit(SERVICE_BUSY, technical, status)
    if status == 503:
        raise SarvamCallError(SERVICE_BUSY, technical, status)
    if status in {401, 403}:
        raise SarvamCallError(KEY_REJECTED, technical, status)
    if status != 200:
        raise SarvamCallError(EXTRACT_FAILED, technical, status)
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError as exc:
        detail = f"HTTP 200: response was not JSON ({exc.msg})"
        raise SarvamCallError(EXTRACT_FAILED, detail) from exc
    choices = parsed.get("choices") if isinstance(parsed, dict) else None
    if not isinstance(choices, list) or not choices:
        raise SarvamCallError(EXTRACT_FAILED, "HTTP 200: response had no choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        reason = choices[0].get("finish_reason") if isinstance(choices[0], dict) else None
        detail = "HTTP 200: response had no message content"
        if reason:
            detail = f"{detail} (finish_reason {reason})"
        raise SarvamCallError(EXTRACT_FAILED, detail)
    usage = parsed.get("usage") if isinstance(parsed.get("usage"), dict) else {}
    details = usage.get("prompt_tokens_details")
    if isinstance(details, dict) and "cached_tokens" in details:
        usage = {**usage, "cached_tokens": details.get("cached_tokens")}
    completion = usage.get("completion_tokens_details")
    if isinstance(completion, dict) and "reasoning_tokens" in completion:
        usage = {**usage, "reasoning_tokens": completion.get("reasoning_tokens")}
    return ProviderResult(
        text=content,
        raw={
            "usage": usage,
            "model": parsed.get("model") or model,
            "auth_header": header_name,
            "content": content,
        },
        spans=[],
    )
