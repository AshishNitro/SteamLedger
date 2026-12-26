"""Original plant files. To use Azure Blob Storage, change this module and keep the three methods."""

import hashlib
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from app.config import get_settings


class FolderStorage:
    def __init__(self, folder: Path):
        self._folder = folder

    def save(self, key: str, content: BinaryIO) -> tuple[int, str]:
        """Store the content and return its size and SHA-256."""
        self._folder.mkdir(parents=True, exist_ok=True)
        with (self._folder / key).open("xb") as target:
            shutil.copyfileobj(content, target)
        with (self._folder / key).open("rb") as saved:
            sha256 = hashlib.file_digest(saved, "sha256").hexdigest()
        return (self._folder / key).stat().st_size, sha256

    @contextmanager
    def local_copy(self, key: str) -> Iterator[Path]:
        """Give a readable local path while the context is open."""
        yield self._folder / key

    def delete(self, key: str) -> None:
        """Remove the file. A repeat is not an error, because a deletion can start again after a crash."""
        (self._folder / key).unlink(missing_ok=True)


def get_storage() -> FolderStorage:
    return FolderStorage(get_settings().data_dir / "originals")
