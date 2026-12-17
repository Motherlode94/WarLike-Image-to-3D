"""Candidate catalog. No model is enabled before integration and validation."""
from dataclasses import dataclass, asdict

@dataclass(frozen=True)
class Model:
    id: str
    upstream: str
    license_review: str
    target: str
    enabled: bool = False

MODELS = (
    Model("triposr", "https://github.com/VAST-AI-Research/TripoSR", "MIT; verify pinned code and weights", "local"),
    Model("stable-fast-3d", "https://github.com/Stability-AI/stable-fast-3d", "Commercial terms require review", "local-or-remote"),
    Model("trellis2", "https://github.com/microsoft/TRELLIS.2", "Verify pinned code, weights and dependencies", "remote-gpu"),
)

def model_catalog():
    return [asdict(model) for model in MODELS]
