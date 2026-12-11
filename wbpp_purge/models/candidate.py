from dataclasses import dataclass
from pathlib import Path
@dataclass
class Candidate:
    path: Path
    size_bytes: int
    category: str
    files_to_purge: tuple[Path, ...] | None = None
