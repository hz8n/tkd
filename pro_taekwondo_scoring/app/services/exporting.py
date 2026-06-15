from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

from app.database.db import Database


class ExportService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def _desktop(self, filename: str) -> Path:
        return Path.home() / "Desktop" / filename

    def export_players_excel(self) -> Path:
        path = self._desktop(f"players-{datetime.now():%Y%m%d-%H%M}.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.title = "Players"
        ws.append(["Name", "Club", "Age", "Weight", "Belt", "Gender", "Category"])
        for p in self.db.get_players():
            ws.append([p.name, p.club, p.age, p.weight, p.belt, p.gender, p.category])
        wb.save(path)
        return path

    def export_history_excel(self) -> Path:
        path = self._desktop(f"match-history-{datetime.now():%Y%m%d-%H%M}.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.title = "Match History"
        ws.append(["Date", "Red", "Blue", "Red Score", "Blue Score", "Winner", "Penalties"])
        for m in self.db.get_matches():
            ws.append([m["created_at"], m["red_player"], m["blue_player"], m["red_score"], m["blue_score"], m["winner"], f"R:{m['red_gam']} B:{m['blue_gam']}"])
        wb.save(path)
        return path

    def match_pdf(self) -> Path:
        path = self._desktop(f"match-report-{datetime.now():%Y%m%d-%H%M}.pdf")
        doc = SimpleDocTemplate(str(path), pagesize=A4)
        styles = getSampleStyleSheet()
        story = [Paragraph("Pro Taekwondo Match Report", styles["Title"]), Spacer(1, 14)]
        data = [["Date", "Red", "Blue", "Score", "Winner"]]
        for m in self.db.get_matches():
            data.append([m["created_at"], m["red_player"], m["blue_player"], f"{m['red_score']}-{m['blue_score']}", m["winner"]])
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222831")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
        story.append(table)
        doc.build(story)
        return path

    def tournament_pdf(self, tournament_name: str, matches: list[dict]) -> Path:
        path = self._desktop(f"tournament-report-{datetime.now():%Y%m%d-%H%M}.pdf")
        doc = SimpleDocTemplate(str(path), pagesize=A4)
        styles = getSampleStyleSheet()
        story = [Paragraph(f"Tournament Report: {tournament_name}", styles["Title"]), Spacer(1, 14)]
        data = [["Stage", "Red", "Blue", "Score", "Winner"]]
        for m in matches:
            data.append([m["stage"], m["red_player"], m["blue_player"], f"{m['red_score']}-{m['blue_score']}", m["winner"]])
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222831")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
        story.append(table)
        doc.build(story)
        return path
