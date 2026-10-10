from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ProviderResult:
    text: str
    raw: dict
    spans: list[dict] = field(default_factory=list)


class OcrProvider(Protocol):
    def extract_text(self, *, file_path: str, language: str | None) -> ProviderResult: ...


class LlmProvider(Protocol):
    def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        response_format: dict | None = None,
    ) -> ProviderResult: ...


class EmbeddingProvider(Protocol):
    def embed(self, *, texts: list[str]) -> list[list[float]]: ...


class SpeechProvider(Protocol):
    def transcribe(self, *, file_path: str, language: str | None) -> str: ...
