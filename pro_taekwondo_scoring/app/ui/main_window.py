from __future__ import annotations

import threading
import winsound
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.database.db import Database
from app.models.entities import Player
from app.resources.i18n import TEXT
from app.resources.themes import DARK, LIGHT
from app.services.exporting import ExportService
from app.services.scoring import POINTS, MatchState, ScoringService


RED = "#f21f3a"
BLUE = "#1f78ff"


class AudienceWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Audience Display")
        self.setStyleSheet("background:#05070a;color:white;")
        root = QWidget()
        layout = QGridLayout(root)
        self.red_name = QLabel()
        self.red_score = QLabel()
        self.blue_name = QLabel()
        self.blue_score = QLabel()
        self.clock = QLabel()
        self.round_label = QLabel()
        self.winner = QLabel()
        for label in [self.red_name, self.blue_name]:
            label.setAlignment(Qt.AlignCenter)
            label.setFont(QFont("Segoe UI", 34, QFont.Black))
        for label in [self.red_score, self.blue_score]:
            label.setAlignment(Qt.AlignCenter)
            label.setFont(QFont("Segoe UI", 120, QFont.Black))
        self.clock.setAlignment(Qt.AlignCenter)
        self.clock.setFont(QFont("Segoe UI", 48, QFont.Black))
        self.round_label.setAlignment(Qt.AlignCenter)
        self.round_label.setFont(QFont("Segoe UI", 24, QFont.Bold))
        self.winner.setAlignment(Qt.AlignCenter)
        self.winner.setFont(QFont("Segoe UI", 18, QFont.Bold))
        red_box = self._side_box(RED, self.red_name, self.red_score)
        blue_box = self._side_box(BLUE, self.blue_name, self.blue_score)
        center = QVBoxLayout()
        center.addStretch()
        center.addWidget(self.clock)
        center.addWidget(self.round_label)
        center.addWidget(self.winner)
        center.addStretch()
        layout.addWidget(red_box, 0, 0)
        layout.addLayout(center, 0, 1)
        layout.addWidget(blue_box, 0, 2)
        layout.setColumnStretch(0, 4)
        layout.setColumnStretch(1, 2)
        layout.setColumnStretch(2, 4)
        self.setCentralWidget(root)

    def _side_box(self, color: str, name: QLabel, score: QLabel) -> QWidget:
        box = QWidget()
        box.setStyleSheet(f"background:{color};")
        layout = QVBoxLayout(box)
        layout.addStretch()
        layout.addWidget(name)
        layout.addWidget(score)
        layout.addStretch()
        return box

    def refresh(self, state: MatchState) -> None:
        self.red_name.setText(state.red_player)
        self.blue_name.setText(state.blue_player)
        self.red_score.setText(str(state.red_score))
        self.blue_score.setText(str(state.blue_score))
        self.clock.setText(state.clock)
        self.round_label.setText(f"Round {state.round_number}")
        self.winner.setText(state.status_text)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.db = Database()
        self.scoring = ScoringService()
        self.exporter = ExportService(self.db)
        self.settings = self.db.settings()
        self.round_seconds = int(self.settings.get("round_seconds", "120"))
        self.break_seconds = int(self.settings.get("break_seconds", "60"))
        self.max_rounds = 2
        self.language = self.settings.get("language", "English")
        self.theme = self.settings.get("theme", "Dark")
        self.sound_on = self.settings.get("sound", "On") == "On"
        self.scoring.state.remaining_seconds = self.round_seconds
        self.audience: AudienceWindow | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.ko_count = 0
        self.ko_active = False
        self.ko_timer = QTimer(self)
        self.ko_timer.timeout.connect(self._ko_tick)
        self.autosave = QTimer(self)
        self.autosave.timeout.connect(self._autosave)
        self.autosave.start(4000)
        self.setWindowTitle(TEXT[self.language]["title"])
        self.resize(1320, 820)
        self.tabs = QTabWidget()
        self.current_role = "Administrator"
        self.match_suspended = False
        self._build_match_tab()
        self._build_referee_tab()
        self._build_players_tab()
        self._build_tournament_tab()
        self._build_history_tab()
        self._build_settings_tab()
        self._build_championship_tab()
        self.load_players()
        self.load_tournaments()
        self.load_history()
        self.load_event_log()
        self._setup_keyboard_shortcuts()
        self.apply_theme()
        self._recover()
        self.refresh_all()

    def tr(self, key: str) -> str:
        return TEXT[self.language].get(key, key)

    def card(self, title: str) -> QGroupBox:
        return QGroupBox(title)

    def _build_match_tab(self) -> None:
        tab = QWidget()
        tab.setObjectName("scoreboardRoot")
        tab.setStyleSheet(
            """
            QWidget#scoreboardRoot {
                background: #020408;
            }
            QLabel#clockLabel {
                color: #a6ff28;
                background: transparent;
                border: 0;
                padding: 0;
            }
            QLabel#roundLabel, QLabel#winnerLabel {
                color: #ffffff;
                font-weight: 900;
            }
            QLabel#winnerLabel {
                font-size: 24px;
            }
            QLineEdit#redName, QLineEdit#blueName {
                font-size: 38px;
                font-weight: 900;
                border: 0;
                background: transparent;
                color: white;
            }
            QLabel#redScore, QLabel#blueScore {
                color: white;
                background: transparent;
            }
            QLabel#penaltyLabel {
                color: white;
                font-size: 17px;
                font-weight: 900;
            }
            QLabel#readyLabel {
                color: white;
                font-size: 54px;
                font-weight: 300;
            }
            QLabel#playLabel {
                color: rgba(255,255,255,0.82);
                font-size: 52px;
                font-weight: 900;
            }
            """
        )
        root = QGridLayout(tab)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(0)

        self.red_name = QLineEdit("Red Player")
        self.blue_name = QLineEdit("Blue Player")
        self.red_name.setObjectName("redName")
        self.blue_name.setObjectName("blueName")
        self.red_name.setAlignment(Qt.AlignCenter)
        self.blue_name.setAlignment(Qt.AlignCenter)
        self.red_name.textChanged.connect(self._names_changed)
        self.blue_name.textChanged.connect(self._names_changed)
        self.red_score = QLabel("0")
        self.blue_score = QLabel("0")
        self.red_round_wins_label = QLabel("ROUND WINS 0")
        self.blue_round_wins_label = QLabel("ROUND WINS 0")
        self.clock = QLabel("02:00")
        self.round_label = QLabel("Round 1")
        self.winner_label = QLabel("Winner: Tied")
        self.red_score.setObjectName("redScore")
        self.blue_score.setObjectName("blueScore")
        self.clock.setObjectName("clockLabel")
        self.round_label.setObjectName("roundLabel")
        self.winner_label.setObjectName("winnerLabel")
        for label in [self.red_score, self.blue_score]:
            label.setAlignment(Qt.AlignCenter)
            label.setFont(QFont("Segoe UI", 126, QFont.Black))
            label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        for label in [self.red_round_wins_label, self.blue_round_wins_label]:
            label.setAlignment(Qt.AlignCenter)
            label.setFont(QFont("Segoe UI", 28, QFont.Black))
            label.setStyleSheet("color:white;background:rgba(0,0,0,0.20);border-radius:8px;padding:6px;")
        self.clock.setAlignment(Qt.AlignCenter)
        self.clock.setFont(QFont("Segoe UI", 56, QFont.Black))
        self.round_label.setAlignment(Qt.AlignCenter)
        self.round_label.setFont(QFont("Segoe UI", 30, QFont.Black))
        self.winner_label.setAlignment(Qt.AlignCenter)
        self.winner_label.setFont(QFont("Segoe UI", 24, QFont.Black))

        red_box = QWidget()
        red_box.setStyleSheet(f"background:{RED}; border: 0;")
        red_l = QVBoxLayout(red_box)
        red_l.setContentsMargins(18, 34, 18, 16)
        red_l.addStretch(2)
        red_l.addWidget(self.red_name)
        red_l.addWidget(self.red_score)
        red_l.addWidget(self.red_round_wins_label)
        self.red_gam_label = QLabel("GAM-JEOM  ○ ○ ○ ○ ○")
        self.red_gam_label.setObjectName("penaltyLabel")
        self.red_gam_label.setAlignment(Qt.AlignCenter)
        red_l.addWidget(self.red_gam_label)
        red_l.addStretch(2)
        red_l.addLayout(self._corner_score_pad("Red"))

        blue_box = QWidget()
        blue_box.setStyleSheet(f"background:{BLUE}; border: 0;")
        blue_l = QVBoxLayout(blue_box)
        blue_l.setContentsMargins(18, 34, 18, 16)
        blue_l.addStretch(2)
        blue_l.addWidget(self.blue_name)
        blue_l.addWidget(self.blue_score)
        blue_l.addWidget(self.blue_round_wins_label)
        self.blue_gam_label = QLabel("GAM-JEOM  ○ ○ ○ ○ ○")
        self.blue_gam_label.setObjectName("penaltyLabel")
        self.blue_gam_label.setAlignment(Qt.AlignCenter)
        blue_l.addWidget(self.blue_gam_label)
        blue_l.addStretch(2)
        blue_l.addLayout(self._corner_score_pad("Blue"))

        center = QWidget()
        center.setStyleSheet("background:#020408; border: 0;")
        center_l = QVBoxLayout(center)
        center_l.setContentsMargins(16, 28, 16, 18)
        center_l.addStretch(3)
        center_card = QWidget()
        center_card.setStyleSheet(
            """
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(255, 70, 70, 150),
                    stop:0.5 rgba(28, 38, 58, 220),
                    stop:1 rgba(20, 96, 255, 150));
                border-radius: 18px;
            }
            """
        )
        card_l = QVBoxLayout(center_card)
        card_l.setContentsMargins(26, 14, 26, 14)
        self.ready_label = QLabel("Ready")
        self.ready_label.setObjectName("readyLabel")
        self.ready_label.setAlignment(Qt.AlignCenter)
        self.play_label = QLabel("▶")
        self.play_label.setObjectName("playLabel")
        self.play_label.setAlignment(Qt.AlignCenter)
        card_l.addWidget(self.ready_label)
        card_l.addWidget(self.play_label)
        timer_row = QHBoxLayout()
        timer_row.addWidget(self.round_label)
        timer_row.addStretch()
        timer_row.addWidget(self.clock)
        card_l.addLayout(timer_row)
        center_l.addWidget(center_card)
        center_l.addWidget(self.winner_label)
        center_l.addStretch(4)
        root.addWidget(red_box, 0, 0)
        root.addWidget(center, 0, 1)
        root.addWidget(blue_box, 0, 2)

        center_controls = QHBoxLayout()
        center_controls.setSpacing(7)
        for text, slot in [
            ("Enter Start", self.start_round),
            ("Space Pause", self.pause_resume),
            (self.tr("end"), self.end_round),
            ("Backspace Undo", self.undo),
            (self.tr("save"), self.save_match),
            (self.tr("reset"), self.reset_match),
            ("K.O", self.toggle_ko_count),
            ("C Cancel Count", self.cancel_count),
            (self.tr("audience"), self.show_audience),
        ]:
            btn = QPushButton(text)
            btn.setMinimumHeight(40)
            btn.setStyleSheet("font-size:14px;background:#111722;color:#ffffff;border:1px solid #4a5870;font-weight:900;")
            btn.clicked.connect(slot)
            center_controls.addWidget(btn)
        for text, slot in [
            ("Z Red +1", lambda: self.manual("Red", 1)),
            ("X Red -1", lambda: self.manual("Red", -1)),
            ("N Blue +1", lambda: self.manual("Blue", 1)),
            ("M Blue -1", lambda: self.manual("Blue", -1)),
        ]:
            btn = QPushButton(text)
            btn.setMinimumHeight(34)
            btn.setStyleSheet("font-size:12px;background:#111722;color:#ffffff;border:1px solid #4a5870;font-weight:900;")
            btn.clicked.connect(slot)
            center_controls.addWidget(btn)

        self.action_table = QTableWidget(0, 5)
        self.action_table.setHorizontalHeaderLabels(["Time", "Round", "Actor", "Action", "Clock"])
        self.action_table.setVisible(False)
        root.addLayout(center_controls, 1, 0, 1, 3)
        root.setRowStretch(0, 16)
        root.setRowStretch(1, 1)
        root.setColumnStretch(0, 5)
        root.setColumnStretch(1, 3)
        root.setColumnStretch(2, 5)
        self.tabs.addTab(tab, "Match")
        self.setCentralWidget(self.tabs)

    def _corner_score_pad(self, side: str) -> QGridLayout:
        pad = QGridLayout()
        pad.setSpacing(8)
        actions = [
            ("Body kick", "Body\n+2"),
            ("Head kick", "Head\n+3"),
            ("Spinning body kick", "Spin Body\n+4"),
            ("Spinning head kick", "Spin Head\n+6"),
            ("Punch", "Punch\n+1"),
            ("Gam-jeom", "Gam-jeom\nOpponent +1"),
        ]
        keys = ["Q", "W", "E", "R", "A", "S"] if side == "Red" else ["U", "I", "O", "P", "J", "K"]
        for index, (action, label) in enumerate(actions):
            btn = QPushButton(f"{keys[index]}  {label}")
            btn.setMinimumSize(132, 48)
            btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: rgba(255,255,255,0.22);
                    color: white;
                    font-size: 14px;
                    font-weight: 900;
                    border: 2px solid rgba(255,255,255,0.50);
                    border-radius: 8px;
                }}
                QPushButton:hover {{
                    background: rgba(255,255,255,0.34);
                    border: 2px solid white;
                }}
                """
            )
            btn.clicked.connect(lambda checked=False, s=side, a=action: self.add_score(s, a))
            pad.addWidget(btn, index // 2, index % 2)
        return pad

    def _score_button(self, side: str, action: str) -> QPushButton:
        suffix = "+1 opp." if action == "Gam-jeom" else f"+{POINTS[action]}"
        btn = QPushButton(f"{side} {action} {suffix}")
        btn.setStyleSheet(f"background:{RED if side == 'Red' else BLUE};color:white;")
        btn.clicked.connect(lambda: self.add_score(side, action))
        return btn

    def _setup_keyboard_shortcuts(self) -> None:
        self.shortcuts: list[QShortcut] = []
        bindings = {
            "Q": lambda: self._keyboard_score("Red", "Body kick"),
            "W": lambda: self._keyboard_score("Red", "Head kick"),
            "E": lambda: self._keyboard_score("Red", "Spinning body kick"),
            "R": lambda: self._keyboard_score("Red", "Spinning head kick"),
            "A": lambda: self._keyboard_score("Red", "Punch"),
            "S": lambda: self._keyboard_score("Red", "Gam-jeom"),
            "U": lambda: self._keyboard_score("Blue", "Body kick"),
            "I": lambda: self._keyboard_score("Blue", "Head kick"),
            "O": lambda: self._keyboard_score("Blue", "Spinning body kick"),
            "P": lambda: self._keyboard_score("Blue", "Spinning head kick"),
            "J": lambda: self._keyboard_score("Blue", "Punch"),
            "K": lambda: self._keyboard_score("Blue", "Gam-jeom"),
            "Z": lambda: self._keyboard_manual("Red", 1),
            "X": lambda: self._keyboard_manual("Red", -1),
            "N": lambda: self._keyboard_manual("Blue", 1),
            "M": lambda: self._keyboard_manual("Blue", -1),
            "Space": lambda: self._keyboard_control(self.pause_resume),
            "Return": lambda: self._keyboard_control(self.start_round),
            "Backspace": lambda: self._keyboard_control(self.undo),
            "L": lambda: self._keyboard_control(self.toggle_ko_count),
            "C": lambda: self._keyboard_control(self.cancel_count),
        }
        for key, callback in bindings.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ApplicationShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)

    def _keyboard_is_editing_text(self) -> bool:
        return isinstance(QApplication.focusWidget(), QLineEdit)

    def _keyboard_score(self, side: str, action: str) -> None:
        if not self._keyboard_is_editing_text():
            self.add_score(side, action)

    def _keyboard_manual(self, side: str, delta: int) -> None:
        if not self._keyboard_is_editing_text():
            self.manual(side, delta)

    def _keyboard_control(self, callback) -> None:
        if not self._keyboard_is_editing_text():
            callback()

    def _build_referee_tab(self) -> None:
        tab = QWidget()
        grid = QGridLayout(tab)
        actions = list(POINTS.keys()) + ["Gam-jeom"]
        for row, action in enumerate(actions):
            grid.addWidget(self._score_button("Red", action), row, 0)
            grid.addWidget(self._score_button("Blue", action), row, 1)
        undo = QPushButton("Undo")
        pause = QPushButton("Pause timer")
        undo.clicked.connect(self.undo)
        pause.clicked.connect(self.pause_resume)
        grid.addWidget(undo, len(actions), 0)
        grid.addWidget(pause, len(actions), 1)
        self.tabs.addTab(tab, self.tr("referee"))

    def _build_players_tab(self) -> None:
        tab = QWidget()
        root = QHBoxLayout(tab)
        form_box = self.card("Player Editor")
        form = QFormLayout(form_box)
        self.player_id: int | None = None
        self.p_name, self.p_club, self.p_belt, self.p_gender, self.p_category = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.p_age, self.p_weight = QSpinBox(), QDoubleSpinBox()
        self.p_age.setRange(0, 100)
        self.p_weight.setRange(0, 250)
        for label, widget in [("Name", self.p_name), ("Club", self.p_club), ("Age", self.p_age), ("Weight", self.p_weight), ("Belt", self.p_belt), ("Gender", self.p_gender), ("Category", self.p_category)]:
            form.addRow(label, widget)
        save = QPushButton("Save Player")
        new = QPushButton("New")
        delete = QPushButton("Delete")
        export = QPushButton("Export Players Excel")
        save.clicked.connect(self.save_player)
        new.clicked.connect(self.clear_player_form)
        delete.clicked.connect(self.delete_player)
        export.clicked.connect(lambda: self.info(f"Exported: {self.exporter.export_players_excel()}"))
        form.addRow(save, new)
        form.addRow(delete, export)
        root.addWidget(form_box, 1)
        right = QVBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search player")
        self.search.textChanged.connect(self.load_players)
        self.players_table = QTableWidget(0, 7)
        self.players_table.setHorizontalHeaderLabels(["Name", "Club", "Age", "Weight", "Belt", "Gender", "Category"])
        self.players_table.cellClicked.connect(self.select_player)
        right.addWidget(self.search)
        right.addWidget(self.players_table)
        root.addLayout(right, 3)
        self.tabs.addTab(tab, self.tr("players"))

    def _build_tournament_tab(self) -> None:
        tab = QWidget()
        root = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.tournament_combo = QComboBox()
        self.tournament_combo.currentIndexChanged.connect(self.load_tournament_matches)
        create = QPushButton("Create Tournament")
        add_player = QPushButton("Add Selected Player")
        bracket = QPushButton("Generate Bracket")
        save_result = QPushButton("Save Current Match As Selected Result")
        report = QPushButton("Tournament PDF")
        create.clicked.connect(self.create_tournament)
        add_player.clicked.connect(self.add_selected_player_to_tournament)
        bracket.clicked.connect(self.generate_bracket)
        save_result.clicked.connect(self.save_tournament_result)
        report.clicked.connect(self.tournament_report)
        for w in [self.tournament_combo, create, add_player, bracket, save_result, report]:
            left.addWidget(w)
        left.addStretch()
        root.addLayout(left, 1)
        self.bracket_table = QTableWidget(0, 5)
        self.bracket_table.setHorizontalHeaderLabels(["Stage", "Red", "Blue", "Score", "Winner"])
        root.addWidget(self.bracket_table, 3)
        self.tabs.addTab(tab, self.tr("tournament"))

    def _build_history_tab(self) -> None:
        tab = QWidget()
        root = QVBoxLayout(tab)
        controls = QHBoxLayout()
        pdf = QPushButton("Match PDF")
        excel = QPushButton("Export History Excel")
        pdf.clicked.connect(lambda: self.info(f"Created: {self.exporter.match_pdf()}"))
        excel.clicked.connect(lambda: self.info(f"Exported: {self.exporter.export_history_excel()}"))
        controls.addWidget(pdf)
        controls.addWidget(excel)
        controls.addStretch()
        self.history_table = QTableWidget(0, 7)
        self.history_table.setHorizontalHeaderLabels(["Date", "Red", "Blue", "Red", "Blue", "Winner", "Penalties"])
        root.addLayout(controls)
        root.addWidget(self.history_table)
        self.tabs.addTab(tab, self.tr("history"))

    def _build_settings_tab(self) -> None:
        tab = QWidget()
        form = QFormLayout(tab)
        self.round_spin, self.break_spin, self.rounds_spin = QSpinBox(), QSpinBox(), QSpinBox()
        self.round_spin.setRange(10, 600)
        self.break_spin.setRange(5, 300)
        self.rounds_spin.setRange(1, 5)
        self.round_spin.setValue(self.round_seconds)
        self.break_spin.setValue(self.break_seconds)
        self.rounds_spin.setValue(2)
        self.rounds_spin.setEnabled(False)
        self.language_combo = QComboBox()
        self.language_combo.addItems(["English", "Arabic"])
        self.language_combo.setCurrentText(self.language)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Dark", "Light"])
        self.theme_combo.setCurrentText(self.theme)
        self.sound_check = QCheckBox("Sound on")
        self.sound_check.setChecked(self.sound_on)
        save = QPushButton("Save Settings")
        save.clicked.connect(self.save_settings)
        form.addRow("Round duration seconds", self.round_spin)
        form.addRow("Break duration seconds", self.break_spin)
        form.addRow("Number of rounds", self.rounds_spin)
        form.addRow("Language", self.language_combo)
        form.addRow("Theme", self.theme_combo)
        form.addRow("", self.sound_check)
        form.addRow(save)
        self.tabs.addTab(tab, self.tr("settings"))

    def _build_championship_tab(self) -> None:
        tab = QWidget()
        root = QGridLayout(tab)

        control_box = self.card("Championship Control Center")
        controls = QGridLayout(control_box)
        self.role_combo = QComboBox()
        self.role_combo.addItems(["Administrator", "Technical Supervisor", "Center Referee", "Corner Judge"])
        self.role_combo.currentTextChanged.connect(self._role_changed)
        controls.addWidget(QLabel("Role"), 0, 0)
        controls.addWidget(self.role_combo, 0, 1)

        buttons = [
            ("Detect Screens", self.detect_screens),
            ("Audience To 2nd Monitor", self.show_audience),
            ("Golden Round", self.start_golden_round),
            ("Referee Timeout", lambda: self.start_timeout("Referee timeout")),
            ("Medical Timeout", lambda: self.start_timeout("Medical timeout")),
            ("Injury Timeout", lambda: self.start_timeout("Injury timeout")),
            ("Suspend Match", self.suspend_match),
            ("Resume Match", self.resume_match),
            ("Replay Timeline", self.replay_timeline),
            ("Backup Database", self.backup_database),
        ]
        for index, (text, slot) in enumerate(buttons):
            btn = QPushButton(text)
            btn.setMinimumHeight(34)
            btn.clicked.connect(slot)
            controls.addWidget(btn, 1 + index // 2, index % 2)

        vote_box = self.card("Judge Voting")
        vote_layout = QGridLayout(vote_box)
        self.vote_action = QComboBox()
        self.vote_action.addItems(["Head kick", "Spinning head kick", "Body kick", "Punch"])
        self.judge1 = QComboBox()
        self.judge2 = QComboBox()
        self.judge3 = QComboBox()
        for combo in [self.judge1, self.judge2, self.judge3]:
            combo.addItems(["Confirm", "Reject"])
        vote_btn = QPushButton("Submit Majority Vote")
        vote_btn.clicked.connect(self.submit_judge_vote)
        for col, widget in enumerate([self.vote_action, self.judge1, self.judge2, self.judge3, vote_btn]):
            vote_layout.addWidget(widget, 0, col)

        coach_box = self.card("Coach Challenge Cards")
        coach_layout = QGridLayout(coach_box)
        self.challenge_side = QComboBox()
        self.challenge_side.addItems(["Red", "Blue"])
        self.challenge_reason = QLineEdit()
        self.challenge_reason.setPlaceholderText("Challenge reason")
        success = QPushButton("Challenge Success")
        fail = QPushButton("Challenge Failed")
        success.clicked.connect(lambda: self.submit_challenge("Success"))
        fail.clicked.connect(lambda: self.submit_challenge("Failed"))
        for col, widget in enumerate([self.challenge_side, self.challenge_reason, success, fail]):
            coach_layout.addWidget(widget, 0, col)

        self.timeline_table = QTableWidget(0, 6)
        self.timeline_table.setHorizontalHeaderLabels(["Index", "Time", "Round", "Actor", "Action", "Clock"])
        undo_specific = QPushButton("Undo Selected Timeline Action")
        undo_specific.clicked.connect(self.undo_selected_action)

        log_box = self.card("Real-Time Event Log / Audit Trail")
        log_layout = QVBoxLayout(log_box)
        self.log_search = QLineEdit()
        self.log_search.setPlaceholderText("Search logs")
        self.log_search.textChanged.connect(self.load_event_log)
        self.log_table = QTableWidget(0, 4)
        self.log_table.setHorizontalHeaderLabels(["Time", "Role", "Type", "Message"])
        log_layout.addWidget(self.log_search)
        log_layout.addWidget(self.log_table)

        status_box = self.card("Hardware / Cloud Ready Architecture")
        status_layout = QVBoxLayout(status_box)
        for text in [
            "Offline-safe local SQLite scoring station",
            "Modular future layer for body protectors, headgear, and judge tablets",
            "Local backup and restore-ready database files",
            "No official WT/PSS hardware connection is active",
        ]:
            status_layout.addWidget(QLabel(text))

        root.addWidget(control_box, 0, 0)
        root.addWidget(vote_box, 1, 0)
        root.addWidget(coach_box, 2, 0)
        root.addWidget(self.timeline_table, 0, 1, 2, 1)
        root.addWidget(undo_specific, 2, 1)
        root.addWidget(log_box, 3, 0, 1, 2)
        root.addWidget(status_box, 4, 0, 1, 2)
        root.setColumnStretch(0, 1)
        root.setColumnStretch(1, 1)
        self.tabs.addTab(tab, "Championship")

    def _names_changed(self) -> None:
        self.scoring.state.red_player = self.red_name.text().strip() or "Red Player"
        self.scoring.state.blue_player = self.blue_name.text().strip() or "Blue Player"
        self.refresh_all()

    def _role_changed(self, role: str) -> None:
        self.current_role = role
        self.db.log_event(role, "ROLE", f"Active role changed to {role}")
        self.load_event_log()

    def _require_role(self, allowed: set[str]) -> bool:
        if self.current_role in allowed:
            return True
        self.error(f"{self.current_role} does not have permission for this action.")
        self.db.log_event(self.current_role, "SECURITY", "Blocked by role-based access control")
        self.load_event_log()
        return False

    def add_score(self, side: str, action: str) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor", "Center Referee"}):
            return
        if self.ko_active:
            self.error("K.O count is active. Press K.O or L to stop it before scoring.")
            return
        try:
            scored_action = self.scoring.score(side, action)
            self.db.log_event(self.current_role, "SCORE", f"{side} {action} at {scored_action.clock}")
            if self.scoring.state.match_over:
                self.timer.stop()
            self.play_sound("penalty" if action == "Gam-jeom" else "score")
            if self.scoring.state.gam_break_pending:
                self._start_gam_break()
            elif self.scoring.state.point_gap_break_pending:
                self._start_point_gap_break()
            self.refresh_all()
            if self.scoring.state.match_over:
                self.play_sound("match_over")
                self.info(self.scoring.state.status_text)
        except Exception as exc:
            self.error(str(exc))

    def manual(self, side: str, delta: int) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor"}):
            return
        if self.ko_active:
            self.error("K.O count is active. Press K.O or L to stop it before scoring.")
            return
        try:
            self.scoring.adjust(side, delta)
            self.db.log_event(self.current_role, "MANUAL", f"{side} manual adjustment {delta:+d}")
            if self.scoring.state.gam_break_pending:
                self._start_gam_break()
            elif self.scoring.state.point_gap_break_pending:
                self._start_point_gap_break()
            self.refresh_all()
        except Exception as exc:
            self.error(str(exc))

    def undo(self) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor", "Center Referee"}):
            return
        self.scoring.undo()
        self.db.log_event(self.current_role, "UNDO", "Last scoring action undone")
        self.refresh_all()

    def start_round(self) -> None:
        st = self.scoring.state
        if self.ko_active:
            self.error("K.O count is active. Press K.O or L to stop it first.")
            return
        if st.match_over:
            self.error("Match is already finished. Reset to start a new match.")
            return
        if st.in_break:
            st.red_score = 0
            st.blue_score = 0
            st.red_gam = 0
            st.blue_gam = 0
            st.point_gap_break_pending = False
            st.gam_break_pending = False
            st.round_awarded = False
            st.win_reason = ""
        st.in_break = False
        st.running = True
        if st.remaining_seconds <= 0:
            st.remaining_seconds = self.round_seconds
        self.timer.start(1000)
        self.refresh_all()

    def pause_resume(self) -> None:
        st = self.scoring.state
        if self.ko_active:
            self.toggle_ko_count()
            return
        if st.match_over:
            return
        st.running = not st.running
        self.timer.start(1000) if st.running else self.timer.stop()
        self.refresh_all()

    def toggle_ko_count(self) -> None:
        st = self.scoring.state
        if st.match_over:
            return
        if self.ko_active:
            self.ko_timer.stop()
            self.ko_active = False
            self.ko_count = 0
            self.refresh_all()
            return
        self.timer.stop()
        st.running = False
        self.ko_active = True
        self.ko_count = 1
        self.play_sound("ko_count")
        self.ko_timer.start(1000)
        self.refresh_all()

    def cancel_count(self) -> None:
        st = self.scoring.state
        if self.ko_active:
            self.ko_timer.stop()
            self.ko_active = False
            self.ko_count = 0
            self.db.log_event(self.current_role, "COUNT", "K.O count cancelled")
            self.refresh_all()
            return
        if st.in_break:
            self.timer.stop()
            st.in_break = False
            st.running = False
            st.point_gap_break_pending = False
            st.gam_break_pending = False
            st.win_reason = ""
            st.red_gam = 0
            st.blue_gam = 0
            st.remaining_seconds = self.round_seconds
            self.db.log_event(self.current_role, "COUNT", "Break countdown cancelled")
            self.refresh_all()

    def start_timeout(self, timeout_type: str) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor", "Center Referee"}):
            return
        st = self.scoring.state
        self.timer.stop()
        st.running = False
        st.in_break = True
        st.remaining_seconds = 60
        st.win_reason = timeout_type
        self.db.log_event(self.current_role, "TIMEOUT", f"{timeout_type} started for 60 seconds")
        self.play_sound("warning")
        self.timer.start(1000)
        self.refresh_all()

    def suspend_match(self) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor"}):
            return
        self.timer.stop()
        self.scoring.state.running = False
        self.match_suspended = True
        self.db.log_event(self.current_role, "SUSPEND", "Match suspended")
        self.refresh_all()

    def resume_match(self) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor", "Center Referee"}):
            return
        if not self.match_suspended:
            self.info("Match is not suspended.")
            return
        self.match_suspended = False
        self.scoring.state.running = True
        self.timer.start(1000)
        self.db.log_event(self.current_role, "RESUME", "Match resumed after suspension")
        self.refresh_all()

    def start_golden_round(self) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor"}):
            return
        st = self.scoring.state
        st.round_number = self.max_rounds + 1
        st.red_score = 0
        st.blue_score = 0
        st.red_gam = 0
        st.blue_gam = 0
        st.in_break = False
        st.match_over = False
        st.running = True
        st.remaining_seconds = 60
        st.win_reason = "Golden Round"
        self.db.log_event(self.current_role, "GOLDEN_ROUND", "Golden Round started")
        self.timer.start(1000)
        self.refresh_all()

    def submit_judge_vote(self) -> None:
        votes = [self.judge1.currentText(), self.judge2.currentText(), self.judge3.currentText()]
        confirms = votes.count("Confirm")
        result = "Confirmed by majority" if confirms >= 2 else "Rejected by majority"
        if confirms not in (0, 3):
            result += " with judge disagreement"
        action = self.vote_action.currentText()
        self.db.save_judge_vote(self.scoring.state.round_number, action, votes, result)
        self.db.log_event(self.current_role, "JUDGE_VOTE", f"{action}: {result} ({', '.join(votes)})")
        self.info(result)
        self.load_event_log()

    def submit_challenge(self, result: str) -> None:
        side = self.challenge_side.currentText()
        reason = self.challenge_reason.text().strip() or "Coach challenge"
        self.db.save_coach_challenge(side, reason, result)
        self.db.log_event(self.current_role, "COACH_CARD", f"{side} challenge {result}: {reason}")
        self.challenge_reason.clear()
        self.load_event_log()

    def replay_timeline(self) -> None:
        actions = "\n".join(
            f"{i + 1}. R{a.round_number} {a.clock} {a.actor} {a.action_type} ({a.red_delta:+d}/{a.blue_delta:+d})"
            for i, a in enumerate(self.scoring.state.actions)
        )
        self.info(actions or "No scoring actions to replay.")

    def undo_selected_action(self) -> None:
        if not self._require_role({"Administrator", "Technical Supervisor"}):
            return
        row = self.timeline_table.currentRow()
        if row < 0:
            self.error("Select an action from the timeline first.")
            return
        index_item = self.timeline_table.item(row, 0)
        if not index_item:
            return
        index = int(index_item.text()) - 1
        if index < 0 or index >= len(self.scoring.state.actions):
            return
        action = self.scoring.state.actions.pop(index)
        st = self.scoring.state
        st.red_score = max(0, st.red_score - action.red_delta)
        st.blue_score = max(0, st.blue_score - action.blue_delta)
        st.red_gam = max(0, st.red_gam - action.red_gam_delta)
        st.blue_gam = max(0, st.blue_gam - action.blue_gam_delta)
        st.match_over = False
        st.win_reason = ""
        self.db.log_event(self.current_role, "UNDO_SPECIFIC", f"Removed action #{index + 1}: {action.actor} {action.action_type}")
        self.refresh_all()

    def detect_screens(self) -> None:
        screens = QApplication.screens()
        message = f"Detected {len(screens)} screen(s)."
        self.db.log_event(self.current_role, "SCREENS", message)
        self.info(message)

    def backup_database(self) -> None:
        if not self._require_role({"Administrator"}):
            return
        path = self.db.backup_database()
        self.db.log_event(self.current_role, "BACKUP", f"Encrypted-ready local backup created: {path}")
        self.info(f"Backup created: {path}")

    def _ko_tick(self) -> None:
        if not self.ko_active:
            return
        self.ko_count += 1
        self.play_sound("ko_count")
        if self.ko_count >= 10:
            self.ko_timer.stop()
            self.ko_active = False
            st = self.scoring.state
            st.match_over = True
            st.running = False
            st.win_reason = "K.O count reached 10"
            self.play_sound("match_over")
        self.refresh_all()

    def end_round(self) -> None:
        st = self.scoring.state
        if self.ko_active:
            self.toggle_ko_count()
            return
        if st.match_over:
            self.save_match()
            return
        self.timer.stop()
        st.running = False
        self._award_current_round()
        if st.match_over:
            self.save_match()
            self.refresh_all()
            return
        if st.round_number < self.max_rounds:
            st.round_number += 1
            st.in_break = True
            st.remaining_seconds = self.break_seconds
            st.running = True
            self.timer.start(1000)
        else:
            self.save_match()
        self.refresh_all()

    def _tick(self) -> None:
        # The match clock controls both round time and automatic break time.
        st = self.scoring.state
        if st.remaining_seconds > 0:
            st.remaining_seconds -= 1
            if st.remaining_seconds == 10 and not st.in_break and self.sound_on:
                self.play_sound("warning")
        if st.remaining_seconds <= 0:
            self.play_sound("round_end")
            if st.in_break:
                reason = st.win_reason
                st.in_break = False
                st.point_gap_break_pending = False
                st.gam_break_pending = False
                if reason in ("12 point gap", "Red reached 5 Gam-jeom", "Blue reached 5 Gam-jeom"):
                    st.win_reason = ""
                    st.red_gam = 0
                    st.blue_gam = 0
                    st.red_score = 0
                    st.blue_score = 0
                    st.round_awarded = False
                elif reason in ("Referee timeout", "Medical timeout", "Injury timeout"):
                    st.win_reason = ""
                st.remaining_seconds = self.round_seconds
            else:
                self.end_round()
        self.refresh_all()

    def _award_current_round(self) -> None:
        st = self.scoring.state
        if st.round_awarded:
            return
        if st.red_score > st.blue_score:
            st.red_round_wins += 1
            st.win_reason = f"{st.red_player} won round {st.round_number}"
        elif st.blue_score > st.red_score:
            st.blue_round_wins += 1
            st.win_reason = f"{st.blue_player} won round {st.round_number}"
        else:
            st.win_reason = f"Round {st.round_number} tied"
        st.round_awarded = True
        if st.red_round_wins >= 2 or st.blue_round_wins >= 2:
            st.match_over = True
            st.running = False

    def _start_gam_break(self) -> None:
        st = self.scoring.state
        self.timer.stop()
        st.running = False
        self._award_current_round()
        if st.match_over:
            self.play_sound("match_over")
            return
        if st.round_number >= self.max_rounds:
            st.match_over = True
            st.gam_break_pending = False
            self.play_sound("match_over")
            return
        st.round_number += 1
        st.in_break = True
        st.running = True
        st.remaining_seconds = 60
        self.play_sound("round_end")
        self.timer.start(1000)

    def _start_point_gap_break(self) -> None:
        st = self.scoring.state
        self.timer.stop()
        st.running = False
        self._award_current_round()
        if st.match_over:
            self.play_sound("match_over")
            return
        if st.round_number >= self.max_rounds:
            st.match_over = True
            st.point_gap_break_pending = False
            self.play_sound("match_over")
            return
        st.round_number += 1
        st.in_break = True
        st.running = True
        st.remaining_seconds = 60
        self.play_sound("round_end")
        self.timer.start(1000)

    def reset_match(self) -> None:
        if QMessageBox.question(self, "Confirm reset", "Reset current match?") != QMessageBox.Yes:
            return
        self.timer.stop()
        self.ko_timer.stop()
        self.ko_active = False
        self.ko_count = 0
        self.scoring.reset(self.round_seconds)
        self.db.save_recovery({}, active=False)
        self.refresh_all()

    def save_match(self) -> None:
        st = self.scoring.state
        data = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "red_player": st.red_player,
            "blue_player": st.blue_player,
            "red_score": st.red_score,
            "blue_score": st.blue_score,
            "winner": st.winner,
            "rounds": st.round_number,
            "red_gam": st.red_gam,
            "blue_gam": st.blue_gam,
            "details": f"Round {st.round_number}; clock {st.clock}; actions {len(st.actions)}; {st.win_reason or 'Normal scoring'}",
        }
        match_id = self.db.save_match(data, st.actions)
        self.db.save_recovery({}, active=False)
        self.info(f"Match saved #{match_id}")
        if hasattr(self, "history_table"):
            self.load_history()

    def show_audience(self) -> None:
        if self.audience is None:
            self.audience = AudienceWindow()
        self.audience.refresh(self.scoring.state)
        screens = QApplication.screens()
        if len(screens) > 1:
            geometry = screens[1].geometry()
            self.audience.setGeometry(geometry)
            self.db.log_event(self.current_role, "SCREENS", "Audience display moved to second monitor")
        else:
            self.db.log_event(self.current_role, "SCREENS", "Audience display opened on primary monitor")
        self.audience.showFullScreen()

    def load_players(self) -> None:
        players = self.db.get_players(self.search.text() if hasattr(self, "search") else "")
        self.players_table.setRowCount(len(players))
        for r, p in enumerate(players):
            self.players_table.setVerticalHeaderItem(r, QTableWidgetItem(str(p.id)))
            for c, value in enumerate([p.name, p.club, p.age, p.weight, p.belt, p.gender, p.category]):
                self.players_table.setItem(r, c, QTableWidgetItem(str(value)))

    def select_player(self, row: int) -> None:
        self.player_id = int(self.players_table.verticalHeaderItem(row).text())
        self.p_name.setText(self.players_table.item(row, 0).text())
        self.p_club.setText(self.players_table.item(row, 1).text())
        self.p_age.setValue(int(float(self.players_table.item(row, 2).text())))
        self.p_weight.setValue(float(self.players_table.item(row, 3).text()))
        self.p_belt.setText(self.players_table.item(row, 4).text())
        self.p_gender.setText(self.players_table.item(row, 5).text())
        self.p_category.setText(self.players_table.item(row, 6).text())

    def save_player(self) -> None:
        try:
            self.db.save_player(Player(self.player_id, self.p_name.text(), self.p_club.text(), self.p_age.value(), self.p_weight.value(), self.p_belt.text(), self.p_gender.text(), self.p_category.text()))
            self.clear_player_form()
            self.load_players()
            self.info("Player saved.")
        except Exception as exc:
            self.error(str(exc))

    def clear_player_form(self) -> None:
        self.player_id = None
        for w in [self.p_name, self.p_club, self.p_belt, self.p_gender, self.p_category]:
            w.clear()
        self.p_age.setValue(0)
        self.p_weight.setValue(0)

    def delete_player(self) -> None:
        if not self.player_id:
            return
        if QMessageBox.question(self, "Confirm delete", "Delete selected player?") == QMessageBox.Yes:
            self.db.delete_player(self.player_id)
            self.clear_player_form()
            self.load_players()

    def load_tournaments(self) -> None:
        self.tournament_combo.clear()
        for row in self.db.tournaments():
            self.tournament_combo.addItem(row["name"], row["id"])

    def create_tournament(self) -> None:
        name, ok = QInputDialog.getText(self, "Create tournament", "Tournament name:")
        if ok and name.strip():
            tid = self.db.create_tournament(name.strip())
            self.load_tournaments()
            self.tournament_combo.setCurrentIndex(self.tournament_combo.findData(tid))

    def add_selected_player_to_tournament(self) -> None:
        if not self.player_id or self.tournament_combo.currentData() is None:
            self.error("Select a player in Players tab and a tournament first.")
            return
        self.db.add_tournament_player(int(self.tournament_combo.currentData()), self.player_id)
        self.info("Player added to tournament.")

    def generate_bracket(self) -> None:
        tid = self.tournament_combo.currentData()
        if tid is None:
            return
        players = self.db.tournament_players(int(tid))
        if len(players) < 2:
            self.error("Add at least two players to the tournament.")
            return
        stage = "Semi-final" if len(players) <= 4 else "Knockout"
        matches = []
        for i in range(0, len(players), 2):
            matches.append({"stage": stage, "red_player": players[i].name, "blue_player": players[i + 1].name if i + 1 < len(players) else "BYE", "winner": players[i].name if i + 1 >= len(players) else ""})
        if len(matches) <= 2:
            matches.append({"stage": "Final", "red_player": "Semi-final winner 1", "blue_player": "Semi-final winner 2", "winner": ""})
        self.db.replace_tournament_matches(int(tid), matches)
        self.load_tournament_matches()

    def load_tournament_matches(self) -> None:
        tid = self.tournament_combo.currentData() if hasattr(self, "tournament_combo") else None
        rows = self.db.tournament_matches(int(tid)) if tid is not None else []
        self.bracket_table.setRowCount(len(rows))
        for r, m in enumerate(rows):
            self.bracket_table.setVerticalHeaderItem(r, QTableWidgetItem(str(m["id"])))
            for c, value in enumerate([m["stage"], m["red_player"], m["blue_player"], f"{m['red_score']}-{m['blue_score']}", m["winner"]]):
                self.bracket_table.setItem(r, c, QTableWidgetItem(str(value)))

    def save_tournament_result(self) -> None:
        tid = self.tournament_combo.currentData()
        row = self.bracket_table.currentRow()
        if tid is None or row < 0:
            self.error("Select a bracket row.")
            return
        matches = [dict(m) for m in self.db.tournament_matches(int(tid))]
        matches[row]["red_score"] = self.scoring.state.red_score
        matches[row]["blue_score"] = self.scoring.state.blue_score
        matches[row]["winner"] = self.scoring.state.winner
        self.db.replace_tournament_matches(int(tid), matches)
        self.load_tournament_matches()

    def tournament_report(self) -> None:
        tid = self.tournament_combo.currentData()
        if tid is None:
            return
        matches = [dict(m) for m in self.db.tournament_matches(int(tid))]
        self.info(f"Created: {self.exporter.tournament_pdf(self.tournament_combo.currentText(), matches)}")

    def load_history(self) -> None:
        rows = self.db.get_matches()
        self.history_table.setRowCount(len(rows))
        for r, m in enumerate(rows):
            vals = [m["created_at"], m["red_player"], m["blue_player"], m["red_score"], m["blue_score"], m["winner"], f"R:{m['red_gam']} B:{m['blue_gam']}"]
            for c, value in enumerate(vals):
                self.history_table.setItem(r, c, QTableWidgetItem(str(value)))

    def load_event_log(self) -> None:
        if not hasattr(self, "log_table"):
            return
        search = self.log_search.text() if hasattr(self, "log_search") else ""
        rows = self.db.event_logs(search)
        self.log_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate([row["created_at"], row["role"], row["event_type"], row["message"]]):
                self.log_table.setItem(r, c, QTableWidgetItem(str(value)))

    def save_settings(self) -> None:
        self.round_seconds = self.round_spin.value()
        self.break_seconds = self.break_spin.value()
        self.max_rounds = 2
        self.language = self.language_combo.currentText()
        self.theme = self.theme_combo.currentText()
        self.sound_on = self.sound_check.isChecked()
        for k, v in [("round_seconds", self.round_seconds), ("break_seconds", self.break_seconds), ("rounds", self.max_rounds), ("language", self.language), ("theme", self.theme), ("sound", "On" if self.sound_on else "Off")]:
            self.db.set_setting(k, str(v))
        self.setLayoutDirection(Qt.RightToLeft if self.language == "Arabic" else Qt.LeftToRight)
        self.apply_theme()
        self.info("Settings saved. Restart to refresh all tab captions.")

    def apply_theme(self) -> None:
        self.setStyleSheet(DARK if self.theme == "Dark" else LIGHT)
        self.setLayoutDirection(Qt.RightToLeft if self.language == "Arabic" else Qt.LeftToRight)

    def refresh_all(self) -> None:
        st = self.scoring.state
        self.red_name.blockSignals(True)
        self.blue_name.blockSignals(True)
        self.red_name.setText(st.red_player)
        self.blue_name.setText(st.blue_player)
        self.red_name.blockSignals(False)
        self.blue_name.blockSignals(False)
        self.red_score.setText(str(st.red_score))
        self.blue_score.setText(str(st.blue_score))
        self.red_round_wins_label.setText(f"ROUND WINS {st.red_round_wins}")
        self.blue_round_wins_label.setText(f"ROUND WINS {st.blue_round_wins}")
        self.red_gam_label.setText(f"GAM-JEOM  {self._penalty_dots(st.red_gam)}")
        self.blue_gam_label.setText(f"GAM-JEOM  {self._penalty_dots(st.blue_gam)}")
        self.clock.setText(st.clock)
        self.round_label.setText(("Break before " if st.in_break else "Round ") + str(st.round_number))
        self.winner_label.setText(f"Winner: {st.winner}")
        self.winner_label.setText(st.status_text)
        if hasattr(self, "ready_label"):
            if self.ko_active:
                self.ready_label.setText("K.O")
                self.play_label.setText(str(self.ko_count))
                self.winner_label.setText("K.O count active - press K.O or L to stop")
            elif st.match_over:
                self.ready_label.setText("Finished")
                self.play_label.setText("■")
            elif st.in_break:
                self.ready_label.setText("Break")
                self.play_label.setText("Ⅱ")
            elif st.running:
                self.ready_label.setText("Fight")
                self.play_label.setText("▶")
            else:
                self.ready_label.setText("Ready")
                self.play_label.setText("▶")
        if hasattr(self, "play_label") and st.in_break and not self.ko_active and not st.match_over:
            self.play_label.setText(st.clock)
        self.action_table.setRowCount(len(st.actions))
        for r, a in enumerate(reversed(st.actions)):
            for c, value in enumerate([a.created_at, a.round_number, a.actor, a.action_type, a.clock]):
                self.action_table.setItem(r, c, QTableWidgetItem(str(value)))
        if hasattr(self, "timeline_table"):
            self.timeline_table.setRowCount(len(st.actions))
            for r, a in enumerate(st.actions):
                for c, value in enumerate([r + 1, a.created_at, a.round_number, a.actor, a.action_type, a.clock]):
                    self.timeline_table.setItem(r, c, QTableWidgetItem(str(value)))
        if hasattr(self, "log_table"):
            self.load_event_log()
        if self.audience:
            self.audience.refresh(st)

    @staticmethod
    def _penalty_dots(count: int) -> str:
        count = max(0, min(5, count))
        return " ".join(["●"] * count + ["○"] * (5 - count))

    @staticmethod
    def _penalty_dots(count: int) -> str:
        count = max(0, min(5, count))
        return " ".join(["[X]"] * count + ["[ ]"] * (5 - count))

    def _autosave(self) -> None:
        # Store enough state to recover a match if Windows or the app closes mid-round.
        st = self.scoring.state
        active = bool(st.actions or st.running or st.red_score or st.blue_score)
        self.db.save_recovery(st.to_recovery(), active=active)

    def _recover(self) -> None:
        data = self.db.load_recovery()
        if not data:
            return
        if QMessageBox.question(self, "Recovery", f"Recover match from {data.get('saved_at', 'previous session')}?") == QMessageBox.Yes:
            self.scoring.state = MatchState.from_recovery(data)

    def info(self, text: str) -> None:
        QMessageBox.information(self, "Pro Taekwondo", text)

    def error(self, text: str) -> None:
        QMessageBox.warning(self, "Pro Taekwondo", text)

    def play_sound(self, sound_type: str) -> None:
        """Play short electronic scoring tones without blocking the match UI."""
        if not self.sound_on:
            return

        patterns = {
            "score": [(1850, 45), (2350, 70), (2050, 55)],
            "penalty": [(760, 95), (520, 145)],
            "warning": [(1180, 70), (1180, 70)],
            "ko_count": [(980, 75)],
            "round_end": [(960, 130), (760, 130), (960, 240)],
            "match_over": [(1400, 120), (1850, 150), (2300, 260), (1850, 180)],
        }
        pattern = patterns.get(sound_type, patterns["score"])

        def worker() -> None:
            for frequency, duration in pattern:
                winsound.Beep(frequency, duration)

        threading.Thread(target=worker, daemon=True).start()

    def closeEvent(self, event) -> None:
        self._autosave()
        super().closeEvent(event)
