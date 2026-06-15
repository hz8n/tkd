from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable

from app.models.entities import MatchAction, Player


APP_DIR = Path.home() / "AppData" / "Local" / "ProTaekwondoScoringPython"
DB_PATH = APP_DIR / "pro_taekwondo_scoring.sqlite3"


class Database:
    """Small SQLite data layer. The app stays fully offline and local."""

    def __init__(self, path: Path = DB_PATH) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def initialize(self) -> None:
        with self.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS players (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    club TEXT,
                    age INTEGER,
                    weight REAL,
                    belt TEXT,
                    gender TEXT,
                    category TEXT
                );
                CREATE TABLE IF NOT EXISTS matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    red_player TEXT,
                    blue_player TEXT,
                    red_score INTEGER,
                    blue_score INTEGER,
                    winner TEXT,
                    rounds INTEGER,
                    red_gam INTEGER,
                    blue_gam INTEGER,
                    details TEXT
                );
                CREATE TABLE IF NOT EXISTS match_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER,
                    round_number INTEGER,
                    actor TEXT,
                    action_type TEXT,
                    red_delta INTEGER,
                    blue_delta INTEGER,
                    red_gam_delta INTEGER,
                    blue_gam_delta INTEGER,
                    clock TEXT,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS tournaments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    champion TEXT,
                    second_place TEXT,
                    third_place TEXT
                );
                CREATE TABLE IF NOT EXISTS tournament_players (
                    tournament_id INTEGER,
                    player_id INTEGER,
                    PRIMARY KEY (tournament_id, player_id)
                );
                CREATE TABLE IF NOT EXISTS tournament_matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tournament_id INTEGER,
                    stage TEXT,
                    red_player TEXT,
                    blue_player TEXT,
                    red_score INTEGER DEFAULT 0,
                    blue_score INTEGER DEFAULT 0,
                    winner TEXT DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recovery (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    data TEXT NOT NULL,
                    active INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS event_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    role TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS judge_votes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    round_number INTEGER,
                    action_type TEXT,
                    judge_1 TEXT,
                    judge_2 TEXT,
                    judge_3 TEXT,
                    result TEXT
                );
                CREATE TABLE IF NOT EXISTS coach_challenges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    side TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    result TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_players_name ON players(name);
                CREATE INDEX IF NOT EXISTS idx_matches_created ON matches(created_at);
                CREATE INDEX IF NOT EXISTS idx_actions_match ON match_actions(match_id);
                CREATE INDEX IF NOT EXISTS idx_logs_created ON event_logs(created_at);
                """
            )
            count = con.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            if count == 0:
                con.executemany(
                    """
                    INSERT INTO players (name, club, age, weight, belt, gender, category)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        ("Omar Haddad", "Amman Tigers", 17, 63, "Black", "Male", "Junior -63kg"),
                        ("Leen Nasser", "Desert Falcons", 16, 49, "Red", "Female", "Junior -49kg"),
                        ("Yousef Karim", "Blue Kicks Academy", 19, 68, "Black", "Male", "Senior -68kg"),
                        ("Sara Mansour", "Amman Tigers", 18, 57, "Black", "Female", "Senior -57kg"),
                    ],
                )
                con.executemany(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    [
                        ("round_seconds", "120"),
                        ("break_seconds", "60"),
                        ("rounds", "3"),
                        ("language", "English"),
                        ("theme", "Dark"),
                        ("sound", "On"),
                    ],
                )
            con.execute(
                "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES ('admin', 'admin-change-me', 'Administrator')"
            )

    def get_players(self, search: str = "") -> list[Player]:
        q = f"%{search.strip()}%"
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM players
                WHERE name LIKE ? OR club LIKE ? OR category LIKE ?
                ORDER BY name
                """,
                (q, q, q),
            ).fetchall()
        return [Player(**dict(row)) for row in rows]

    def save_player(self, player: Player) -> None:
        if not player.name.strip():
            raise ValueError("Player name is required.")
        if player.age < 0 or player.weight < 0:
            raise ValueError("Age and weight must be positive.")
        with self.connect() as con:
            if player.id:
                con.execute(
                    """
                    UPDATE players SET name=?, club=?, age=?, weight=?, belt=?, gender=?, category=?
                    WHERE id=?
                    """,
                    (player.name, player.club, player.age, player.weight, player.belt, player.gender, player.category, player.id),
                )
            else:
                con.execute(
                    """
                    INSERT INTO players (name, club, age, weight, belt, gender, category)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (player.name, player.club, player.age, player.weight, player.belt, player.gender, player.category),
                )

    def delete_player(self, player_id: int) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM players WHERE id=?", (player_id,))

    def save_match(self, data: dict, actions: Iterable[MatchAction]) -> int:
        with self.connect() as con:
            cur = con.execute(
                """
                INSERT INTO matches
                (created_at, red_player, blue_player, red_score, blue_score, winner, rounds, red_gam, blue_gam, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["created_at"],
                    data["red_player"],
                    data["blue_player"],
                    data["red_score"],
                    data["blue_score"],
                    data["winner"],
                    data["rounds"],
                    data["red_gam"],
                    data["blue_gam"],
                    data["details"],
                ),
            )
            match_id = cur.lastrowid
            con.executemany(
                """
                INSERT INTO match_actions
                (match_id, round_number, actor, action_type, red_delta, blue_delta, red_gam_delta, blue_gam_delta, clock, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        match_id,
                        a.round_number,
                        a.actor,
                        a.action_type,
                        a.red_delta,
                        a.blue_delta,
                        a.red_gam_delta,
                        a.blue_gam_delta,
                        a.clock,
                        a.created_at,
                    )
                    for a in actions
                ],
            )
            return int(match_id)

    def get_matches(self) -> list[sqlite3.Row]:
        with self.connect() as con:
            return con.execute("SELECT * FROM matches ORDER BY created_at DESC").fetchall()

    def settings(self) -> dict[str, str]:
        with self.connect() as con:
            return {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}

    def set_setting(self, key: str, value: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def save_recovery(self, data: dict, active: bool = True) -> None:
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO recovery (id, data, active) VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET data=excluded.data, active=excluded.active
                """,
                (json.dumps(data), 1 if active else 0),
            )

    def load_recovery(self) -> dict | None:
        with self.connect() as con:
            row = con.execute("SELECT data, active FROM recovery WHERE id=1").fetchone()
        if not row or not row["active"]:
            return None
        return json.loads(row["data"])

    def log_event(self, role: str, event_type: str, message: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO event_logs (created_at, role, event_type, message) VALUES (datetime('now'), ?, ?, ?)",
                (role, event_type, message),
            )

    def event_logs(self, search: str = "") -> list[sqlite3.Row]:
        q = f"%{search.strip()}%"
        with self.connect() as con:
            return con.execute(
                """
                SELECT * FROM event_logs
                WHERE event_type LIKE ? OR message LIKE ? OR role LIKE ?
                ORDER BY id DESC LIMIT 500
                """,
                (q, q, q),
            ).fetchall()

    def save_judge_vote(self, round_number: int, action_type: str, votes: list[str], result: str) -> None:
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO judge_votes (created_at, round_number, action_type, judge_1, judge_2, judge_3, result)
                VALUES (datetime('now'), ?, ?, ?, ?, ?, ?)
                """,
                (round_number, action_type, votes[0], votes[1], votes[2], result),
            )

    def save_coach_challenge(self, side: str, reason: str, result: str) -> None:
        with self.connect() as con:
            con.execute(
                "INSERT INTO coach_challenges (created_at, side, reason, result) VALUES (datetime('now'), ?, ?, ?)",
                (side, reason, result),
            )

    def backup_database(self) -> Path:
        backup_dir = APP_DIR / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        target = backup_dir / f"backup-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
        shutil.copy2(self.path, target)
        return target

    def create_tournament(self, name: str) -> int:
        with self.connect() as con:
            cur = con.execute(
                "INSERT INTO tournaments (name, created_at, champion, second_place, third_place) VALUES (?, datetime('now'), '', '', '')",
                (name,),
            )
            return int(cur.lastrowid)

    def tournaments(self) -> list[sqlite3.Row]:
        with self.connect() as con:
            return con.execute("SELECT * FROM tournaments ORDER BY created_at DESC").fetchall()

    def add_tournament_player(self, tournament_id: int, player_id: int) -> None:
        with self.connect() as con:
            con.execute("INSERT OR IGNORE INTO tournament_players VALUES (?, ?)", (tournament_id, player_id))

    def tournament_players(self, tournament_id: int) -> list[Player]:
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT p.* FROM players p
                JOIN tournament_players tp ON tp.player_id = p.id
                WHERE tp.tournament_id=?
                ORDER BY p.name
                """,
                (tournament_id,),
            ).fetchall()
        return [Player(**dict(row)) for row in rows]

    def replace_tournament_matches(self, tournament_id: int, matches: list[dict]) -> None:
        with self.connect() as con:
            con.execute("DELETE FROM tournament_matches WHERE tournament_id=?", (tournament_id,))
            con.executemany(
                """
                INSERT INTO tournament_matches
                (tournament_id, stage, red_player, blue_player, red_score, blue_score, winner)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        tournament_id,
                        m["stage"],
                        m["red_player"],
                        m["blue_player"],
                        m.get("red_score", 0),
                        m.get("blue_score", 0),
                        m.get("winner", ""),
                    )
                    for m in matches
                ],
            )

    def tournament_matches(self, tournament_id: int) -> list[sqlite3.Row]:
        with self.connect() as con:
            return con.execute("SELECT * FROM tournament_matches WHERE tournament_id=? ORDER BY id", (tournament_id,)).fetchall()
