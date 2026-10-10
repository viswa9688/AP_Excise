from app.config import Settings
from app.providers.base import ProviderResult


class SarvamOcr:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.sarvam_api_key
        self.base_url = settings.sarvam_base_url
        self.model = settings.sarvam_ocr_model

    def extract_text(self, *, file_path: str, language: str | None) -> ProviderResult:
        raise NotImplementedError(self._message("OCR"))

    def _message(self, kind: str) -> str:
        configured = self.model or "unset"
        return f"Sarvam {kind} is not implemented yet (model configured: {configured})"


class SarvamLlm:
    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.sarvam_api_key
        self.base_url = settings.sarvam_base_url
        self.model = settings.sarvam_llm_model

    def complete(
        self, *, messages: list[dict[str, str]], model: str | None = None
    ) -> ProviderResult:
        configured = model or self.model or "unset"
        raise NotImplementedError(
            f"Sarvam LLM is not implemented yet (model configured: {configured})"
        )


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
