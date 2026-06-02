from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

Vec3 = Tuple[float, float, float]
Pose = Tuple[Vec3, Vec3]
BoltInstance = Tuple[str, Pose]


@dataclass
class GenerationResult:
    web_path: Optional[Path] = None
    pdf_path: Optional[Path] = None

