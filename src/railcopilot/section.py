"""The railway itself: stations, and the single-line blocks between them.

Think of it as a chain:  ORAI --block-- BHUA --block-- AIT --block-- ...
Trains can only pass each other at stations, because stations have loop lines.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Station:
    code: str
    name: str
    lat: float
    lon: float
    km: float    # distance from the first station (straight line, approximate)
    lines: int   # how many trains fit here at once. ASSUMED, see docs/ASSUMPTIONS.md


@dataclass(frozen=True)
class Block:
    """The single track between two neighbouring stations."""
    a: str
    b: str
    km: float
    min_run_min: int   # shortest allowed running time in clear weather, minutes


@dataclass(frozen=True)
class Section:
    name: str
    stations: tuple[Station, ...]
    blocks: tuple[Block, ...]

    def __post_init__(self) -> None:
        # Fail early if the chain is broken: block i must join station i and i+1.
        if len(self.blocks) != len(self.stations) - 1:
            raise ValueError("a line with N stations needs exactly N-1 blocks")
        for i, block in enumerate(self.blocks):
            if (block.a, block.b) != (self.stations[i].code, self.stations[i + 1].code):
                raise ValueError(f"block {i} does not join neighbouring stations")

    @property
    def codes(self) -> list[str]:
        return [s.code for s in self.stations]

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Section":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            name=raw["name"],
            stations=tuple(Station(**s) for s in raw["stations"]),
            blocks=tuple(Block(**b) for b in raw["blocks"]),
        )
