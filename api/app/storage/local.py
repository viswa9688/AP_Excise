from pathlib import Path
from typing import BinaryIO

from app.config import Settings


class LocalStorage:
    def __init__(self, settings: Settings) -> None:
        self.root = settings.resolved_storage_path
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, key: str, data: bytes, content_type: str) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def open(self, key: str) -> BinaryIO:
        return self._path(key).open("rb")

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def path(self, key: str) -> Path:
        return self._path(key)

    def _path(self, key: str) -> Path:
        if not key or ".." in Path(key).parts:
            raise ValueError("Storage key is not allowed.")
        return self.root / key


def build_storage(settings: Settings) -> LocalStorage:
    if settings.storage_backend != "local":
        raise ValueError(
            f"Storage backend '{settings.storage_backend}' is not implemented. Use 'local'."
        )
    return LocalStorage(settings)
