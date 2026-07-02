from pathlib import Path
import sys

from config import GAMES, OUTPUT
from models import Tournament


def _load_openpyxl():
    numpy_was_missing = "numpy" not in sys.modules

    if numpy_was_missing:
        sys.modules["numpy"] = None

    try:
        from openpyxl import Workbook
        from openpyxl.worksheet.datavalidation import DataValidation
    finally:
        if numpy_was_missing:
            sys.modules.pop("numpy", None)

    return Workbook, DataValidation


Workbook, DataValidation = _load_openpyxl()


class ExcelExporter:
    def __init__(self, output_path: Path | None = None):
        self.output_path = output_path or OUTPUT / "tournoi.xlsx"

    def export(self, tournament: Tournament) -> Path:
        workbook = Workbook()
        planning_rows = self._planning_rows(tournament)

        parameters_sheet = workbook.active
        parameters_sheet.title = "Paramètres"
        self._fill_parameters(parameters_sheet, tournament)

        planning_sheet = workbook.create_sheet("Planning")
        self._fill_planning(planning_sheet, planning_rows)

        results_sheet = workbook.create_sheet("Résultats")
        self._fill_results(results_sheet, planning_rows)

        ranking_sheet = workbook.create_sheet("Classement")
        self._fill_ranking(ranking_sheet)

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(self.output_path)

        return self.output_path

    def _fill_parameters(self, sheet, tournament: Tournament) -> None:
        for index, player in enumerate(tournament.players, start=2):
            sheet.cell(row=index, column=1, value=player.name)

        for index, game in enumerate(GAMES, start=2):
            sheet.cell(row=index, column=3, value=game)

    def _fill_planning(self, sheet, rows: list[list[str | int]]) -> None:
        headers = [
            "Manche",
            "Jeu",
            "Equipe A joueur 1",
            "Equipe A joueur 2",
            "Equipe B joueur 1",
            "Equipe B joueur 2",
        ]
        sheet.append(headers)

        for row in rows:
            sheet.append(row)

    def _fill_results(self, sheet, rows: list[list[str | int]]) -> None:
        self._fill_planning(sheet, rows)
        sheet.cell(row=1, column=7, value="Equipe gagnante")

        validation = DataValidation(
            type="list",
            formula1='"Equipe A,Equipe B"',
            allow_blank=True,
        )
        sheet.add_data_validation(validation)

        if rows:
            validation.add(f"G2:G{len(rows) + 1}")

    def _fill_ranking(self, sheet) -> None:
        sheet.append(["Joueur", "Victoires", "Défaites", "Points"])

    def _planning_rows(self, tournament: Tournament) -> list[list[str | int]]:
        rows = []

        for rnd in tournament.rounds:
            for match in rnd.matches:
                rows.append(
                    [
                        rnd.number,
                        match.game,
                        match.team1.player1.name,
                        match.team1.player2.name,
                        match.team2.player1.name,
                        match.team2.player2.name,
                    ]
                )

        return rows
