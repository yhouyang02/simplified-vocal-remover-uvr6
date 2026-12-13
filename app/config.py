from dataclasses import dataclass
import os
from pathlib import Path

MAX_BYTES = 100_000_000
MAX_SECONDS = 480
SAMPLE_RATE = 44_100
STEMS = ("vocals", "instrumental")
SUFFIXES = {".mp3", ".wav", ".flac", ".m4a"}


@dataclass(frozen=True)
class Config:
    data: Path
    models: Path
    model: str
    storage: str
    secure_cookie: bool

    @classmethod
    def load(cls):
        return cls(
            Path(os.getenv("SVR_DATA", "data")).resolve(),
            Path(os.getenv("SVR_MODELS", "models")).resolve(),
            os.getenv("SVR_MODEL", "vr-baseline"),
            os.getenv("SVR_STORAGE", "local"),
            os.getenv("SVR_SECURE_COOKIE", "0") == "1",
        )


class JobError(Exception):
    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status
