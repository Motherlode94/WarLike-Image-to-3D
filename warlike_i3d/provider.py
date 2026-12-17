"""Provider boundary; actual inference is supplied by later adapters."""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

@dataclass(frozen=True)
class GenerationRequest:
    image: Path
    workspace: Path
    seed: int = 0

@dataclass(frozen=True)
class GenerationResult:
    glb: Path
    provider: str
    revision: str

class Provider(Protocol):
    def generate(self, request: GenerationRequest) -> GenerationResult: ...
