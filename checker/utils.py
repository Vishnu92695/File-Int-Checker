import hashlib
import os
from dataclasses import dataclass
from typing import BinaryIO, Optional

SUPPORTED_ALGORITHMS = {
    "sha256": "SHA-256",
    "sha512": "SHA-512",
    "sha1": "SHA-1",
    "md5": "MD5",
    "blake2b": "BLAKE2b",
}

CHUNK_SIZE = 1024 * 1024  # 1 MiB


@dataclass
class HashResult:
    algorithm: str
    hexdigest: str
    size_bytes: int

    @property
    def algorithm_label(self) -> str:
        return SUPPORTED_ALGORITHMS.get(self.algorithm, self.algorithm)


def normalize_algorithm(name: str) -> str:
    name = (name or "").strip().lower()
    if name not in SUPPORTED_ALGORITHMS:
        raise ValueError(
            f"Unsupported algorithm '{name}'. Supported: {', '.join(SUPPORTED_ALGORITHMS)}"
        )
    return name


def hash_fileobj(fileobj: BinaryIO, algorithm: str = "sha256") -> HashResult:
    """Compute a hash from a file-like object. The stream is read from its current position."""
    algorithm = normalize_algorithm(algorithm)
    hasher = hashlib.new(algorithm)
    size = 0
    while True:
        chunk = fileobj.read(CHUNK_SIZE)
        if not chunk:
            break
        if isinstance(chunk, str):
            chunk = chunk.encode("utf-8")
        hasher.update(chunk)
        size += len(chunk)
    return HashResult(algorithm=algorithm, hexdigest=hasher.hexdigest(), size_bytes=size)


def hash_path(path: str, algorithm: str = "sha256") -> HashResult:
    """Compute a hash for a file on disk."""
    with open(path, "rb") as f:
        return hash_fileobj(f, algorithm)


def hash_django_filefield(file_field, algorithm: str = "sha256") -> HashResult:
    """Compute a hash for a Django FileField/ImageField, preserving the current position."""
    file_field.open("rb")
    try:
        try:
            pos = file_field.tell()
        except Exception:
            pos = None
        try:
            file_field.seek(0)
        except Exception:
            pass
        result = hash_fileobj(file_field, algorithm)
        # restore position for any further consumers
        if pos is not None:
            try:
                file_field.seek(pos)
            except Exception:
                pass
        return result
    finally:
        file_field.close()


def safe_stat_size(path: str) -> Optional[int]:
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def format_size(size_bytes: Optional[int]) -> str:
    if size_bytes is None:
        return "-"
    size = float(size_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.2f} {unit}"
        size = size / 1024
    return f"{size:.2f} TB"
