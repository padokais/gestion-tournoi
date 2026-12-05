"""Export Excel simple pour le mode tournoi par poules."""
from __future__ import annotations

import sys
from io import BytesIO


def _load_openpyxl():
    numpy_was_missing = "numpy" not in sys.modules
    if numpy_was_missing:
        sys.modules["numpy"] = None
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    finally:
        if numpy_was_missing:
            sys.modules.pop("numpy", None)
    return Alignment, Border, Font, PatternFill, Side, Workbook, get_column_letter


def export_pool_tournament_to_bytes(tournament) -> bytes:
    """
    Exporte un PoolTournament en fichier Excel (en mémoire).
    Retourne les bytes du fichier .xlsx.
    """
    Alignment, Border, Font, PatternFill, Side, Workbook, get_column_letter = _load_openpyxl()
    wb = Workbook()
    wb.remove(wb.active)

    _write_planning_sheet(wb, tournament, Font, PatternFill, Alignment, Border, Side)
    _write_standings_sheet(wb, tournament, Font, PatternFill, Alignment, Border, Side)

    from pool_ranking import final_rankings
    if tournament.is_complete or any(len(tournament.phases) > 1 and p.is_complete for p in tournament.phases):
        _write_final_sheet(wb, tournament, Font, PatternFill, Alignment, Border, Side)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Feuille Planning
# ---------------------------------------------------------------------------

_HEADER_FILL = "4472C4"
_ALT_FILL = "DCE6F1"
_PLAYED_FILL = "E2EFDA"
_BORDER_COLOR = "BFBFBF"


def _thin_border(Side, Border):
    side = Side(style="thin", color=_BORDER_COLOR)
    return Border(left=side, right=side, top=side, bottom=side)


def _header_font(Font):
    return Font(bold=True, color="FFFFFF")


def _apply_header(ws, row: int, headers: list[str], Font, PatternFill, Alignment, Border, Side):
    fill = PatternFill("solid", fgColor=_HEADER_FILL)
    font = _header_font(Font)
    border = _thin_border(Side, Border)
    for col, text in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=text)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border


def _apply_row(ws, row: int, values: list, alt: bool, played: bool, Font, PatternFill, Alignment, Border, Side):
    if played:
        fill = PatternFill("solid", fgColor=_PLAYED_FILL)
    elif alt:
        fill = PatternFill("solid", fgColor=_ALT_FILL)
    else:
        fill = PatternFill(fill_type=None)
    border = _thin_border(Side, Border)
    for col, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.fill = fill
        cell.border = border
        cell.alignment = Alignment(vertical="center")


def _write_planning_sheet(wb, tournament, Font, PatternFill, Alignment, Border, Side):
    ws = wb.create_sheet("Planning")
    ws.freeze_panes = "A2"

    for phase in tournament.phases:
        # Titre de phase
        ws.append([f"=== Phase {phase.number} ==="])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=12)

        for pool in phase.pools:
            ws.append([f"--- {pool.name} ---"])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True, italic=True)

            _apply_header(
                ws, ws.max_row + 1,
                ["Terrain", "Équipe 1", "Score 1", "Score 2", "Équipe 2", "Statut"],
                Font, PatternFill, Alignment, Border, Side,
            )

            for i, match in enumerate(pool.matches):
                status = "✅ Joué" if match.is_played else "⏳ À jouer"
                _apply_row(
                    ws, ws.max_row + 1,
                    [
                        match.court,
                        match.team1.label(),
                        match.score1 if match.is_played else "",
                        match.score2 if match.is_played else "",
                        match.team2.label(),
                        status,
                    ],
                    alt=i % 2 == 1,
                    played=match.is_played,
                    Font=Font, PatternFill=PatternFill,
                    Alignment=Alignment, Border=Border, Side=Side,
                )

            ws.append([])  # ligne vide entre poules

    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 30
    ws.column_dimensions["F"].width = 12


# ---------------------------------------------------------------------------
# Feuille Classements par poule
# ---------------------------------------------------------------------------

def _write_standings_sheet(wb, tournament, Font, PatternFill, Alignment, Border, Side):
    from pool_ranking import rank_pool

    ws = wb.create_sheet("Classements")
    ws.freeze_panes = "A2"

    for phase in tournament.phases:
        ws.append([f"=== Phase {phase.number} ==="])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True, size=12)

        for pool in phase.pools:
            ws.append([pool.name])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True, italic=True)

            _apply_header(
                ws, ws.max_row + 1,
                ["Rang", "Équipe", "V", "D", "+/-", "Pts +", "Pts -"],
                Font, PatternFill, Alignment, Border, Side,
            )

            standings = rank_pool(pool)
            for i, s in enumerate(standings):
                _apply_row(
                    ws, ws.max_row + 1,
                    [i + 1, s.team.label(), s.wins, s.losses, s.point_diff, s.points_for, s.points_against],
                    alt=i % 2 == 1,
                    played=False,
                    Font=Font, PatternFill=PatternFill,
                    Alignment=Alignment, Border=Border, Side=Side,
                )

            ws.append([])

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 6
    ws.column_dimensions["D"].width = 6
    ws.column_dimensions["E"].width = 8
    ws.column_dimensions["F"].width = 8
    ws.column_dimensions["G"].width = 8


# ---------------------------------------------------------------------------
# Feuille Classement final
# ---------------------------------------------------------------------------

def _write_final_sheet(wb, tournament, Font, PatternFill, Alignment, Border, Side):
    from pool_ranking import final_rankings

    ws = wb.create_sheet("Classement final")

    _apply_header(
        ws, 1,
        ["Rang", "Équipe", "Poule finale", "V", "D", "+/-"],
        Font, PatternFill, Alignment, Border, Side,
    )

    standings = final_rankings(tournament)
    for i, s in enumerate(standings):
        _apply_row(
            ws, i + 2,
            [s.rank, s.team.label(), s.pool_name, s.wins, s.losses, s.point_diff],
            alt=i % 2 == 1,
            played=False,
            Font=Font, PatternFill=PatternFill,
            Alignment=Alignment, Border=Border, Side=Side,
        )

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 15
    ws.column_dimensions["D"].width = 6
    ws.column_dimensions["E"].width = 6
    ws.column_dimensions["F"].width = 8
