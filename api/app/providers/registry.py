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


@dataclass
class ResolvedProviders:
    providers: Providers
    ocr: str
    llm: str
    ocr_notice: str | None
    llm_notice: str | None


def resolve_providers(settings: Settings) -> ResolvedProviders:
    ocr_name, ocr_notice = choose_provider(settings.ocr_provider)
    llm_name, llm_notice = choose_provider(settings.llm_provider)
    return ResolvedProviders(
        providers=Providers(
            ocr=_build(ocr_name, "ocr", settings),
            llm=_build(llm_name, "llm", settings),
            embeddings=_build(settings.embedding_provider, "embeddings", settings),
            speech=_build(settings.speech_provider, "speech", settings),
        ),
        ocr=ocr_name,
        llm=llm_name,
        ocr_notice=ocr_notice,
        llm_notice=llm_notice,
    )


def build_providers(settings: Settings) -> Providers:
    return resolve_providers(settings).providers


def choose_provider(raw: str | None) -> tuple[str, str | None]:
    cleaned = (raw or "").strip().lower()
    if cleaned == "sarvam":
        return "sarvam", None
    if cleaned == "mock":
        return "mock", None
    if cleaned == "":
        return "mock", "missing"
    return "mock", "unrecognised"


def _build(name: str, kind: str, settings: Settings):
    if name == "mock":
        if kind == "ocr":
            return MockOcr(settings)
        if kind == "llm":
            return MockLlm(settings)
        raise ValueError(f"Mock {kind} is not implemented. Use 'sarvam'.")
    if name != "sarvam":
        supported = "sarvam" if kind in {"embeddings", "speech"} else "sarvam, mock"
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
