from dataclasses import dataclass

from app.config import Settings
from app.providers.base import EmbeddingProvider, LlmProvider, OcrProvider, SpeechProvider
from app.providers.mock import MockLlm, MockOcr
from app.providers.sarvam import SarvamEmbeddings, SarvamLlm, SarvamOcr, SarvamSpeech


@dataclass
class Providers:
    ocr: OcrProvider
    llm: LlmProvider
    embeddings: EmbeddingProvider
    speech: SpeechProvider


def build_providers(settings: Settings) -> Providers:
    return Providers(
        ocr=_build(settings.ocr_provider, "ocr", settings),
        llm=_build(settings.llm_provider, "llm", settings),
        embeddings=_build(settings.embedding_provider, "embeddings", settings),
        speech=_build(settings.speech_provider, "speech", settings),
    )


def _build(name: str, kind: str, settings: Settings):
    if name == "mock":
        if kind == "ocr":
            return MockOcr(settings)
        if kind == "llm":
            return MockLlm(settings)
        raise ValueError(f"Mock {kind} is not implemented. Use 'sarvam'.")
    if name != "sarvam":
        supported = "sarvam, mock" if kind in {"ocr", "llm"} else "sarvam"
        raise ValueError(f"Unknown {kind} provider '{name}'. Supported providers: {supported}.")
    if kind == "ocr":
        return SarvamOcr(settings)
    if kind == "llm":
        return SarvamLlm(settings)
    if kind == "embeddings":
        return SarvamEmbeddings(settings)
    if kind == "speech":
        return SarvamSpeech(settings)
    raise ValueError(f"Unknown provider kind '{kind}'.")
