"""
Export PDF du bilan d'un tournoi : podium, classement complet, critères de
départage, statistiques (records, équilibre des matchs, scores) et historique
des matchs.

Le PDF est fabriqué avec fpdf2, sans connexion ni logiciel externe. La police
DejaVu Sans (assets/fonts) est embarquée pour les accents et les caractères
spéciaux ; les émojis, absents de la police, sont retirés.
"""

from __future__ import annotations

from datetime import datetime
import unicodedata

from app_paths import resource_root
from tournament_report import ESTIMATED_LEVELS_TEXT, TournamentReport

FONT_DIR = resource_root() / "assets" / "fonts"
_FONT = "DejaVu"
_ACCENT = (68, 114, 196)  # même bleu que les exports Excel et HTML
_PODIUM_COLORS = [(255, 217, 102), (218, 225, 242), (244, 176, 132)]  # or, argent, bronze
_MEDALS = ["1er", "2e", "3e"]


def _text(value) -> str:
    """Texte affichable par la police : sans émojis ni symboles hors police."""
    text = "" if value is None else str(value)
    return "".join(char for char in text if unicodedata.category(char) != "So").strip()


def _french_date(date: str | None) -> str:
    if not date:
        return ""
    parts = date.split("-")
    return "/".join(reversed(parts)) if len(parts) == 3 else date


def _name_key(row: dict) -> str | None:
    return next((key for key in ("Joueur", "Équipe", "Nom") if key in row), None)


class _ReportPDF:
    def __init__(self, report: TournamentReport):
        from fpdf import FPDF

        self.report = report
        self.pdf = FPDF(orientation="landscape", format="A4")
        self.pdf.set_auto_page_break(auto=True, margin=14)
        self.pdf.add_font(_FONT, "", str(FONT_DIR / "DejaVuSans.ttf"))
        self.pdf.add_font(_FONT, "B", str(FONT_DIR / "DejaVuSans-Bold.ttf"))
        title = _text(report.title)
        self.pdf.set_title(title)
        self.pdf.set_creator("Gestion de tournoi")
        footer_date = datetime.now().strftime("%d/%m/%Y %H:%M")
        pdf = self.pdf

        def footer() -> None:
            pdf.set_y(-10)
            pdf.set_font(_FONT, "", 7)
            pdf.set_text_color(130)
            pdf.cell(0, 5, f"{title} · édité le {footer_date} · page {pdf.page_no()}", align="C")
            pdf.set_text_color(0)

        pdf.footer = footer

    # --- Briques de mise en page --------------------------------------------

    def heading(self, text: str, size: int = 14) -> None:
        pdf = self.pdf
        if pdf.get_y() > pdf.h - 40:
            pdf.add_page()
        pdf.ln(3)
        pdf.set_font(_FONT, "B", size)
        pdf.set_text_color(*_ACCENT)
        pdf.cell(0, 8, _text(text), new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*_ACCENT)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.set_text_color(0)
        pdf.ln(2)

    def paragraph(self, text: str, size: int = 9, color: int = 80) -> None:
        self.pdf.set_font(_FONT, "", size)
        self.pdf.set_text_color(color)
        self.pdf.multi_cell(0, 5, _text(text), new_x="LMARGIN", new_y="NEXT")
        self.pdf.set_text_color(0)

    def table(self, rows: list[dict], *, highlight_podium: bool = False, size: int = 8) -> None:
        from fpdf.fonts import FontFace

        if not rows:
            return
        pdf = self.pdf
        headers = list(rows[0])
        pdf.set_font(_FONT, "", size)
        # Largeur de chaque colonne proportionnelle à son contenu le plus long.
        widths = [
            max(len(_text(header)), *(len(_text(row.get(header))) for row in rows), 3) for header in headers
        ]
        widths = [min(width, 40) for width in widths]
        headings = FontFace(emphasis="BOLD", color=255, fill_color=_ACCENT)
        with pdf.table(col_widths=widths, headings_style=headings, line_height=4.6,
                       text_align="LEFT", padding=0.9) as table:
            header_row = table.row()
            for header in headers:
                header_row.cell(_text(header))
            for index, row in enumerate(rows):
                # Couleur explicite sur chaque ligne : fpdf2 garderait sinon la dernière utilisée.
                fill = (255, 255, 255) if index % 2 == 0 else (242, 242, 242)
                if highlight_podium and index < len(_PODIUM_COLORS):
                    fill = _PODIUM_COLORS[index]
                cells = table.row(style=FontFace(fill_color=fill))
                for header in headers:
                    value = row.get(header)
                    cells.cell(_text(value), align="RIGHT" if isinstance(value, (int, float)) else "LEFT")
        pdf.ln(2)

    # --- Sections ------------------------------------------------------------

    def cover(self) -> None:
        pdf, report = self.pdf, self.report
        pdf.add_page()
        pdf.set_font(_FONT, "B", 22)
        pdf.cell(0, 12, _text(report.title), new_x="LMARGIN", new_y="NEXT")
        details = [_french_date(report.date)]
        if report.matches:
            details.append(f"{len(report.matches)} matchs joués")
        pdf.set_font(_FONT, "", 11)
        pdf.set_text_color(100)
        pdf.cell(0, 6, " · ".join(d for d in details if d), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0)
        self.podium()

    def podium(self) -> None:
        pdf, ranking = self.pdf, self.report.ranking
        name_key = _name_key(ranking[0]) if ranking else None
        if not name_key:
            return
        self.heading("Podium")
        for index, row in enumerate(ranking[:3]):
            pdf.set_fill_color(*_PODIUM_COLORS[index])
            pdf.set_font(_FONT, "B", 13)
            pdf.cell(18, 9, _MEDALS[index], fill=True, align="C")
            pdf.set_font(_FONT, "", 13)
            pdf.cell(0, 9, "  " + _text(row[name_key]), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)

    def ranking(self) -> None:
        if not self.report.ranking:
            return
        self.heading("Classement final")
        self.table(self.report.ranking, highlight_podium=True)
        if self.report.tiebreak:
            self.paragraph(self.report.tiebreak, size=8)

    def statistics(self) -> None:
        report = self.report
        records = report.records()
        if records:
            self.heading("Records et anecdotes")
            pdf = self.pdf
            for title, text in records:
                pdf.set_font(_FONT, "B", 10)
                pdf.cell(70, 6, _text(title))
                pdf.set_font(_FONT, "", 10)
                pdf.multi_cell(0, 6, _text(text), new_x="LMARGIN", new_y="NEXT")
        balance = report.balance_rows()
        if balance:
            self.heading("Équilibre des matchs")
            self.paragraph("Nombre de matchs de chacun, et avec combien de partenaires et d'adversaires différents. "
                           "« Même partenaire (max) » : nombre de fois où l'on a joué le plus souvent avec la même personne.")
            self.table(balance)
        scores = report.score_rows()
        if scores:
            self.heading("Scores")
            self.table(scores)
        if report.estimated_levels:
            self.heading("Niveaux estimés")
            self.paragraph(ESTIMATED_LEVELS_TEXT)
            self.table([{"Joueur": name, "Niveau estimé": level} for name, level in report.estimated_levels])

    def history(self) -> None:
        rows = self.report.match_rows()
        if rows:
            self.pdf.add_page()
            self.heading("Historique des matchs")
            self.table(rows, size=7)

    def build(self) -> bytes:
        self.cover()
        self.ranking()
        self.statistics()
        self.history()
        return bytes(self.pdf.output())


def report_to_pdf(report: TournamentReport) -> bytes:
    """PDF complet du tournoi, prêt à être téléchargé."""
    return _ReportPDF(report).build()


def pdf_filename(report: TournamentReport) -> str:
    """« Tournoi_interne_2026-12-13_bilan.pdf »."""
    base = "".join(char if char.isalnum() or char in "-_" else "_" for char in _text(report.title)).strip("_")
    parts = [base or "Tournoi"]
    if report.date:
        parts.append(report.date)
    return "_".join(parts) + "_bilan.pdf"
