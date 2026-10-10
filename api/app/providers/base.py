from typing import Protocol


class OcrProvider(Protocol):
    def extract_text(self, *, file_path: str, language: str | None) -> str: ...


class LlmProvider(Protocol):
    def complete(self, *, messages: list[dict[str, str]], model: str | None = None) -> str: ...


class EmbeddingProvider(Protocol):
    def embed(self, *, texts: list[str]) -> list[list[float]]: ...


class SpeechProvider(Protocol):
    def transcribe(self, *, file_path: str, language: str | None) -> str: ...
