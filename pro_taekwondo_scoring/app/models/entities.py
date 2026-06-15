from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Player:
    id: int | None = None
    name: str = ""
    club: str = ""
    age: int = 0
    weight: float = 0.0
    belt: str = ""
    gender: str = ""
    category: str = ""


@dataclass
class MatchAction:
    round_number: int
    actor: str
    action_type: str
    red_delta: int
    blue_delta: int
    red_gam_delta: int
    blue_gam_delta: int
    clock: str
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.created_at:
            self.created_at = datetime.now().isoformat(timespec="seconds")
