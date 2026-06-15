from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

from app.models.entities import MatchAction


POINTS = {
    "Body kick": 2,
    "Head kick": 3,
    "Spinning body kick": 4,
    "Spinning head kick": 6,
    "Punch": 1,
}

POINT_GAP_LIMIT = 12


@dataclass
class MatchState:
    red_player: str = "Red Player"
    blue_player: str = "Blue Player"
    red_score: int = 0
    blue_score: int = 0
    red_gam: int = 0
    blue_gam: int = 0
    red_round_wins: int = 0
    blue_round_wins: int = 0
    round_number: int = 1
    remaining_seconds: int = 120
    in_break: bool = False
    running: bool = False
    match_over: bool = False
    point_gap_break_pending: bool = False
    gam_break_pending: bool = False
    round_awarded: bool = False
    win_reason: str = ""
    actions: list[MatchAction] = field(default_factory=list)

    @property
    def winner(self) -> str:
        if self.red_round_wins > self.blue_round_wins:
            return self.red_player
        if self.blue_round_wins > self.red_round_wins:
            return self.blue_player
        if self.red_score == self.blue_score:
            return "Tied"
        return self.red_player if self.red_score > self.blue_score else self.blue_player

    @property
    def status_text(self) -> str:
        if self.win_reason == "K.O count reached 10":
            if self.winner == "Tied":
                return "Match finished - K.O count reached 10"
            return f"{self.winner} wins - K.O"
        if self.gam_break_pending:
            return f"Break - {self.win_reason}"
        if self.point_gap_break_pending:
            return f"{self.winner} leads - {POINT_GAP_LIMIT} point gap break"
        if self.win_reason.startswith(self.red_player) or self.win_reason.startswith(self.blue_player) or "tied" in self.win_reason:
            return self.win_reason
        if self.red_round_wins or self.blue_round_wins:
            return f"Rounds: {self.red_player} {self.red_round_wins} - {self.blue_round_wins} {self.blue_player}"
        return f"Winner: {self.winner}"

    @property
    def clock(self) -> str:
        minutes, seconds = divmod(max(0, self.remaining_seconds), 60)
        return f"{minutes:02d}:{seconds:02d}"

    def to_recovery(self) -> dict:
        data = asdict(self)
        data["saved_at"] = datetime.now().isoformat(timespec="seconds")
        data["actions"] = [asdict(a) for a in self.actions]
        return data

    @classmethod
    def from_recovery(cls, data: dict) -> "MatchState":
        actions = [MatchAction(**a) for a in data.get("actions", [])]
        data = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        data["actions"] = actions
        return cls(**data)


class ScoringService:
    def __init__(self) -> None:
        self.state = MatchState()

    def score(self, side: str, action_type: str) -> MatchAction:
        if self.state.match_over:
            raise ValueError("Match is already finished. Reset to start a new match.")
        if self.state.in_break:
            raise ValueError("Break time is active. Wait for the next round.")
        if action_type == "Gam-jeom":
            if side == "Red":
                self.state.red_gam += 1
                self.state.blue_score += 1
                action = MatchAction(self.state.round_number, side, action_type, 0, 1, 1, 0, self.state.clock)
            else:
                self.state.blue_gam += 1
                self.state.red_score += 1
                action = MatchAction(self.state.round_number, side, action_type, 1, 0, 0, 1, self.state.clock)
        else:
            points = POINTS[action_type]
            if side == "Red":
                self.state.red_score += points
                action = MatchAction(self.state.round_number, side, action_type, points, 0, 0, 0, self.state.clock)
            else:
                self.state.blue_score += points
                action = MatchAction(self.state.round_number, side, action_type, 0, points, 0, 0, self.state.clock)
        self.state.actions.append(action)
        self._check_match_end()
        return action

    def adjust(self, side: str, delta: int) -> None:
        if self.state.match_over:
            raise ValueError("Match is already finished. Reset to start a new match.")
        if self.state.in_break:
            raise ValueError("Break time is active. Wait for the next round.")
        if side == "Red":
            self.state.red_score = max(0, self.state.red_score + delta)
            action = MatchAction(self.state.round_number, side, "Manual adjust", delta, 0, 0, 0, self.state.clock)
        else:
            self.state.blue_score = max(0, self.state.blue_score + delta)
            action = MatchAction(self.state.round_number, side, "Manual adjust", 0, delta, 0, 0, self.state.clock)
        self.state.actions.append(action)
        self._check_match_end()

    def undo(self) -> None:
        if not self.state.actions:
            return
        action = self.state.actions.pop()
        self.state.red_score = max(0, self.state.red_score - action.red_delta)
        self.state.blue_score = max(0, self.state.blue_score - action.blue_delta)
        self.state.red_gam = max(0, self.state.red_gam - action.red_gam_delta)
        self.state.blue_gam = max(0, self.state.blue_gam - action.blue_gam_delta)
        self.state.match_over = False
        self.state.point_gap_break_pending = False
        self.state.gam_break_pending = False
        self.state.round_awarded = False
        self.state.win_reason = ""
        self._check_match_end()

    def reset(self, round_seconds: int) -> None:
        self.state = MatchState(remaining_seconds=round_seconds)

    def _check_match_end(self) -> None:
        if self.state.red_gam >= 5:
            self.state.running = False
            self.state.gam_break_pending = True
            self.state.win_reason = "Red reached 5 Gam-jeom"
        elif self.state.blue_gam >= 5:
            self.state.running = False
            self.state.gam_break_pending = True
            self.state.win_reason = "Blue reached 5 Gam-jeom"
        elif abs(self.state.red_score - self.state.blue_score) >= POINT_GAP_LIMIT:
            self.state.point_gap_break_pending = True
            self.state.running = False
            self.state.win_reason = f"{POINT_GAP_LIMIT} point gap"
