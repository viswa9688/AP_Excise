from pathlib import Path

from app.errors import APIError

ALLOWED = {
    "pdf": "application/pdf",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}
EXTENSIONS = {
    ".pdf": "pdf",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".png": "png",
    ".webp": "webp",
}


def safe_filename(name: str) -> str:
    base = Path(name or "upload").name
    cleaned = "".join(ch if ch.isalnum() or ch in ".-_" else "_" for ch in base)
    cleaned = cleaned.strip("._") or "upload"
    return cleaned[:180]


def validate_upload(filename: str, data: bytes, max_bytes: int) -> tuple[str, str]:
    if not data:
        raise APIError(400, "empty_file", "Choose a file that is not empty.")
    if len(data) > max_bytes:
        raise APIError(413, "file_too_large", "The file is larger than 15 MB.")
    safe = safe_filename(filename)
    kind = EXTENSIONS.get(Path(safe).suffix.lower())
    sniffed = _sniff(data)
    if kind is None or sniffed is None or kind != sniffed:
        raise APIError(
            400,
            "unsupported_file_type",
            "Upload a PDF, JPEG, PNG, or WebP file.",
        )
    return safe, ALLOWED[kind]


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None
