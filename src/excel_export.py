from pathlib import Path
import sys
from collections import Counter

from badminton_ranking import BADMINTON_RANKING_HEADERS, badminton_ranking_rows
from config import (
    GAMES,
    GAME_MATCH_COUNTS,
    TOURNAMENT_DATE,
    TOURNAMENT_NAME,
    TOURNAMENT_OUTPUT,
)
from game_catalog import formatted_game_rule, game_metadata_for
from models import Tournament
from unusual_games_ranking import UNUSUAL_GAMES_RANKING_HEADERS, unusual_games_ranking_rows


def _load_openpyxl():
    numpy_was_missing = "numpy" not in sys.modules

    if numpy_was_missing:
        sys.modules["numpy"] = None

    try:
        from openpyxl import Workbook
        from openpyxl.formatting.rule import CellIsRule
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.utils import get_column_letter
    finally:
        if numpy_was_missing:
            sys.modules.pop("numpy", None)

    return (
        Alignment,
        Border,
        CellIsRule,
        DataValidation,
        Font,
        PatternFill,
        Side,
        Workbook,
        get_column_letter,
    )


(
    Alignment,
    Border,
    CellIsRule,
    DataValidation,
    Font,
    PatternFill,
    Side,
    Workbook,
    get_column_letter,
) = _load_openpyxl()


class ExcelExporter:
    TITLE_FILL = PatternFill("solid", fgColor="1F4E78")
    TITLE_FONT = Font(color="FFFFFF", bold=True)
    HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
    ROUND_FILLS = (
        PatternFill("solid", fgColor="FFFFFF"),
        PatternFill("solid", fgColor="F2F2F2"),
    )
    WINNER_FILL = PatternFill("solid", fgColor="FFF2CC")
    GOLD_FILL = PatternFill("solid", fgColor="FFD966")
    SILVER_FILL = PatternFill("solid", fgColor="D9E1F2")
    BRONZE_FILL = PatternFill("solid", fgColor="F4B183")
    LAST_PLACE_FILL = PatternFill("solid", fgColor="F4CCCC")
    CONTROL_OK_FILL = PatternFill("solid", fgColor="C6EFCE")
    CONTROL_ERROR_FILL = PatternFill("solid", fgColor="F4CCCC")
    THIN_BORDER = Border(
        left=Side(style="thin", color="BFBFBF"),
        right=Side(style="thin", color="BFBFBF"),
        top=Side(style="thin", color="BFBFBF"),
        bottom=Side(style="thin", color="BFBFBF"),
    )

    def __init__(self, output_path: Path | None = None, static_rankings: bool = False):
        self.output_path = output_path or TOURNAMENT_OUTPUT
        self.static_rankings = static_rankings

    def export(self, tournament: Tournament) -> Path:
        workbook = Workbook()
        planning_rows = self._planning_rows(tournament)
        games = self._games(tournament)
        game_match_counts = self._game_match_counts(tournament, games)

        parameters_sheet = workbook.active
        parameters_sheet.title = "Paramètres"
        self._fill_parameters(parameters_sheet, tournament, games, game_match_counts)

        tournament_sheet = workbook.create_sheet("Tournoi")
        self._fill_tournament(
            tournament_sheet,
            planning_rows,
            tournament.mode,
            continuous=tournament.rotation == "continue",
        )

        calculations_sheet = workbook.create_sheet("Calculs")
        self._fill_calculations(calculations_sheet, tournament, len(planning_rows))
        calculations_sheet.sheet_state = "hidden"

        ranking_sheet = workbook.create_sheet("Classement")
        self._fill_ranking(ranking_sheet, tournament)

        statistics_sheet = workbook.create_sheet("Statistiques")
        self._fill_statistics(statistics_sheet, tournament, len(planning_rows), games)
        statistics_sheet.sheet_state = "hidden"

        rules_sheet = workbook.create_sheet("Règles")
        self._fill_rules(rules_sheet, tournament, games)

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            workbook.save(self.output_path)
        except PermissionError as error:
            raise RuntimeError(
                "Impossible d'écrire le fichier Excel. "
                "Fermez le fichier s'il est ouvert, puis réessayez : "
                f"{self.output_path}"
            ) from error
        except OSError as error:
            raise RuntimeError(
                "Impossible d'écrire le fichier Excel. "
                "Vérifiez le dossier de sortie et les permissions : "
                f"{self.output_path}"
            ) from error

        return self.output_path

    def _fill_parameters(
        self,
        sheet,
        tournament: Tournament,
        games: list[str],
        game_match_counts: dict[str, int],
    ) -> None:
        sheet["A1"] = "Joueurs"
        sheet["C1"] = "Jeux"
        sheet["D1"] = "Matchs souhaités"
        sheet["E1"] = "Paramètres"
        sheet["E2"] = "Points victoire"
        sheet["F2"] = 1
        sheet["E3"] = "Points défaite"
        sheet["F3"] = 0
        self._apply_title_style(sheet[1])

        for index, player in enumerate(tournament.players, start=2):
            sheet.cell(row=index, column=1, value=player.name)

        for index, game in enumerate(games, start=2):
            sheet.cell(row=index, column=3, value=game)
            sheet.cell(row=index, column=4, value=game_match_counts[game])

        self._fill_match_quota_control(sheet, games)
        self._fill_tournament_metadata(sheet, tournament)

        self._apply_body_border(sheet)
        self._auto_adjust_columns(sheet)

    def _fill_match_quota_control(self, sheet, games: list[str]) -> None:
        last_game_row = len(games) + 1

        sheet["E5"] = "Contrôle des matchs"
        sheet["E6"] = "Matchs totaux du tournoi"
        sheet["F6"] = "=COUNTA(Tournoi!$B:$B)-1"
        sheet["E7"] = "Matchs souhaités renseignés"
        sheet["F7"] = f"=SUM($D$2:$D${last_game_row})"
        sheet["E8"] = "Écart"
        sheet["F8"] = "=F7-F6"

        self._apply_title_style(sheet[5][4:6])

        for row in sheet.iter_rows(min_row=6, max_row=8, min_col=5, max_col=6):
            for cell in row:
                cell.fill = self.HEADER_FILL

        sheet.conditional_formatting.add(
            "F8",
            CellIsRule(operator="equal", formula=["0"], fill=self.CONTROL_OK_FILL),
        )
        sheet.conditional_formatting.add(
            "F8",
            CellIsRule(operator="notEqual", formula=["0"], fill=self.CONTROL_ERROR_FILL),
        )

    def _fill_tournament_metadata(self, sheet, tournament: Tournament) -> None:
        metadata = [
            ("Tournoi", tournament.name or TOURNAMENT_NAME),
            ("Date", tournament.date or TOURNAMENT_DATE),
            ("Nombre de joueurs", len(tournament.players)),
            ("Nombre de manches", len(tournament.rounds)),
            (
                "Matchs par manche",
                len(tournament.rounds[0].matches) if tournament.rounds else 0,
            ),
            (
                "Joueurs actifs par manche",
                len(tournament.rounds[0].teams) * 2 if tournament.rounds else 0,
            ),
            (
                "Joueurs au repos par manche",
                len(tournament.rounds[0].resting_players) if tournament.rounds else 0,
            ),
        ]
        if tournament.rotation == "continue":
            metadata = [
                ("Tournoi", tournament.name or TOURNAMENT_NAME),
                ("Date", tournament.date or TOURNAMENT_DATE),
                ("Nombre de joueurs", len(tournament.players)),
                ("Nombre de matchs", len(tournament.rounds)),
                ("Organisation", "Rotation continue"),
            ]
        if tournament.mode == "badminton":
            metadata.extend([
                ("Mode", tournament.mode),
                ("Terrains", tournament.courts),
            ])
        start_row = max(len(tournament.players), len(self._games(tournament))) + 4

        for row_offset, (label, value) in enumerate(metadata):
            row_index = start_row + row_offset
            sheet.cell(row=row_index, column=5, value=label)
            sheet.cell(row=row_index, column=6, value=value)

        self._apply_title_style(sheet[start_row][4:6])

    def _fill_tournament(
        self,
        sheet,
        rows: list[list[str | int]],
        tournament_mode: str,
        continuous: bool = False,
    ) -> None:
        headers = [
            "Match" if continuous else "Manche",
            "Terrain" if tournament_mode == "badminton" else "Jeu",
            "Equipe A - Joueur 1",
            "Equipe A - Joueur 2",
            "Equipe B - Joueur 1",
            "Equipe B - Joueur 2",
            "Équipe gagnante",
            "Repos",
            "Absents",
        ]

        sheet.append(headers)
        self._apply_planning_header_style(sheet[1])
        sheet.freeze_panes = "A2"

        content_column = 1 if tournament_mode == "badminton" else 2
        for row in rows:
            sheet.append([
                row[0],
                row[content_column],
                row[3],
                row[4],
                row[5],
                row[6],
                row[8],
                row[7],
                row[9],
            ])

        self._apply_round_fill(sheet, winner_column=7)
        self._merge_tournament_round_cells(sheet, len(rows))

        validation = DataValidation(
            type="list",
            formula1='"Equipe A,Equipe B"',
            allow_blank=True,
        )
        sheet.add_data_validation(validation)

        if rows:
            validation.add(f"G2:G{len(rows) + 1}")

            for row_index in range(2, len(rows) + 2):
                sheet.cell(row=row_index, column=7).fill = self.WINNER_FILL

        self._apply_body_border(sheet)
        self._auto_adjust_columns(sheet)

    def _merge_tournament_round_cells(self, sheet, row_count: int) -> None:
        start_row = 2
        while start_row <= row_count + 1:
            round_number = sheet.cell(row=start_row, column=1).value
            end_row = start_row
            while (
                end_row + 1 <= row_count + 1
                and sheet.cell(row=end_row + 1, column=1).value == round_number
            ):
                end_row += 1

            sheet.merge_cells(start_row=start_row, start_column=1, end_row=end_row, end_column=1)
            cell = sheet.cell(row=start_row, column=1)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            start_row = end_row + 1

    def _fill_ranking(self, sheet, tournament: Tournament) -> None:
        if tournament.mode == "badminton":
            self._fill_badminton_ranking(sheet, tournament)
            return
        if self.static_rankings:
            self._fill_static_unusual_games_ranking(sheet, tournament)
            return

        sheet.append([
            "Rang",
            "Joueur",
            "Victoires",
            "Défaites",
            "Points",
            "Difficulté du parcours",
            "Force des partenaires",
        ])

        first_calculation_row = 2
        last_calculation_row = len(tournament.players) + 1

        for rank, _player in enumerate(tournament.players, start=1):
            sheet.append([
                rank,
                self._ranking_formula(first_calculation_row, last_calculation_row, rank, 1),
                self._ranking_formula(first_calculation_row, last_calculation_row, rank, 2),
                self._ranking_formula(first_calculation_row, last_calculation_row, rank, 3),
                self._ranking_formula(first_calculation_row, last_calculation_row, rank, 4),
                self._ranking_formula(first_calculation_row, last_calculation_row, rank, 5),
                self._ranking_formula(first_calculation_row, last_calculation_row, rank, 6),
            ])

        self._apply_title_style(sheet[1])
        self._format_ranking_header(sheet)
        self._apply_ranking_highlights(sheet)
        sheet.freeze_panes = "A2"
        self._apply_body_border(sheet)
        self._set_ranking_column_widths(sheet)

    def _fill_static_unusual_games_ranking(self, sheet, tournament: Tournament) -> None:
        sheet.append(UNUSUAL_GAMES_RANKING_HEADERS)

        for row in unusual_games_ranking_rows(
            tournament,
            self._completed_round_count(tournament),
        ):
            sheet.append([
                row["Rang"],
                row["Joueur"],
                row["Matchs joués"],
                row["Victoires"],
                row["Défaites"],
                row["Points"],
                row["Difficulté du parcours"],
                row["Force des partenaires"],
                row["Repos"],
            ])

        self._apply_title_style(sheet[1])
        self._format_ranking_header(sheet)
        self._apply_ranking_highlights(sheet)
        sheet.freeze_panes = "A2"
        self._apply_body_border(sheet)
        self._set_static_unusual_games_ranking_column_widths(sheet)

    def _completed_round_count(self, tournament: Tournament) -> int:
        completed_round_count = 0
        for rnd in tournament.rounds:
            if all(match.winner in (1, 2) for match in rnd.matches):
                completed_round_count += 1
            else:
                break
        return completed_round_count

    def _fill_badminton_ranking(self, sheet, tournament: Tournament) -> None:
        sheet.append(BADMINTON_RANKING_HEADERS)

        for row in badminton_ranking_rows(tournament):
            sheet.append([
                row["Rang"],
                row["Joueur"],
                row["Matchs joués"],
                row["Victoires"],
                row["Défaites"],
                row["Difficulté du parcours"],
                row["Force des partenaires"],
                row["Repos"],
            ])

        self._apply_title_style(sheet[1])
        self._format_ranking_header(sheet)
        self._apply_ranking_highlights(sheet)
        sheet.freeze_panes = "A2"
        self._apply_body_border(sheet)
        self._set_badminton_ranking_column_widths(sheet)

    def _apply_ranking_highlights(self, sheet) -> None:
        row_fills = {
            2: self.GOLD_FILL,
            3: self.SILVER_FILL,
            4: self.BRONZE_FILL,
            sheet.max_row: self.LAST_PLACE_FILL,
        }

        for row_index, fill in row_fills.items():
            for cell in sheet[row_index]:
                cell.fill = fill

    def _format_ranking_header(self, sheet) -> None:
        sheet.row_dimensions[1].height = 34

        for cell in sheet[1]:
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )

    def _set_ranking_column_widths(self, sheet) -> None:
        widths = {
            "A": 8,
            "B": 18,
            "C": 10,
            "D": 10,
            "E": 10,
            "F": 16,
            "G": 16,
        }

        for column, width in widths.items():
            sheet.column_dimensions[column].width = width

    def _set_badminton_ranking_column_widths(self, sheet) -> None:
        widths = {
            "A": 8,
            "B": 18,
            "C": 12,
            "D": 10,
            "E": 10,
            "F": 16,
            "G": 16,
            "H": 10,
        }

        for column, width in widths.items():
            sheet.column_dimensions[column].width = width

    def _set_static_unusual_games_ranking_column_widths(self, sheet) -> None:
        widths = {
            "A": 8,
            "B": 18,
            "C": 12,
            "D": 10,
            "E": 10,
            "F": 10,
            "G": 16,
            "H": 16,
            "I": 10,
        }

        for column, width in widths.items():
            sheet.column_dimensions[column].width = width

    def _ranking_formula(
        self,
        first_calculation_row: int,
        last_calculation_row: int,
        rank: int,
        column_index: int,
    ) -> str:
        return (
            f"=INDEX(SORTBY(Calculs!$A${first_calculation_row}:$F${last_calculation_row},"
            f"Calculs!$D${first_calculation_row}:$D${last_calculation_row},-1,"
            f"Calculs!$E${first_calculation_row}:$E${last_calculation_row},-1,"
            f"Calculs!$F${first_calculation_row}:$F${last_calculation_row},1,"
            f"Calculs!$B${first_calculation_row}:$B${last_calculation_row},-1,"
            f"Calculs!$A${first_calculation_row}:$A${last_calculation_row},1),"
            f"{rank},{column_index})"
        )

    def _fill_calculations(
        self,
        sheet,
        tournament: Tournament,
        planning_row_count: int,
    ) -> None:
        if tournament.mode == "badminton":
            self._fill_badminton_calculations(sheet, tournament)
            return

        sheet.append([
            "Joueur",
            "Victoires",
            "Défaites",
            "Points",
            "Difficulté du parcours",
            "Force des partenaires",
        ])

        first_result_row = 2
        last_result_row = planning_row_count + 1

        for row_index, _player in enumerate(tournament.players, start=2):
            player_cell = f"A{row_index}"
            sheet.append([
                self._player_formula(row_index),
                self._victories_formula(player_cell, first_result_row, last_result_row),
                self._defeats_formula(player_cell, first_result_row, last_result_row),
                f"=B{row_index}*Paramètres!$F$2+C{row_index}*Paramètres!$F$3",
                self._buchholz_formula(
                    player_cell,
                    first_result_row,
                    last_result_row,
                    len(tournament.players) + 1,
                ),
                self._partner_coefficient_formula(
                    player_cell,
                    first_result_row,
                    last_result_row,
                    len(tournament.players) + 1,
                ),
            ])

        self._apply_body_border(sheet)
        self._set_calculations_column_widths(sheet)

    def _fill_badminton_calculations(self, sheet, tournament: Tournament) -> None:
        sheet.append([
            "Joueur",
            "Matchs joués",
            "Victoires",
            "Défaites",
            "Difficulté du parcours",
            "Force des partenaires",
            "Repos",
        ])

        rows_by_player_name = {
            row["Joueur"]: row
            for row in badminton_ranking_rows(tournament)
        }
        for player in tournament.players:
            player_stats = rows_by_player_name[player.name]
            sheet.append([
                player.name,
                player_stats["Matchs joués"],
                player_stats["Victoires"],
                player_stats["Défaites"],
                player_stats["Difficulté du parcours"],
                player_stats["Force des partenaires"],
                player_stats["Repos"],
            ])

        self._apply_body_border(sheet)
        self._set_badminton_calculations_column_widths(sheet)

    def _fill_statistics(
        self,
        sheet,
        tournament: Tournament,
        planning_row_count: int,
        games: list[str],
    ) -> None:
        first_tournament_row = 2
        last_tournament_row = planning_row_count + 1

        sheet.append([
            "Joueur",
            "Matchs joués",
            "Victoires",
            "Défaites",
            "Taux de victoire",
            "Jeux différents joués",
        ])

        for row_index, _player in enumerate(tournament.players, start=2):
            sheet.append([
                f"=Calculs!A{row_index}",
                self._player_match_count_formula(row_index, first_tournament_row, last_tournament_row),
                f"=Calculs!B{row_index}",
                f"=Calculs!C{row_index}",
                f"=IF(B{row_index}=0,0,C{row_index}/B{row_index})",
                self._different_games_count_formula(
                    row_index,
                    first_tournament_row,
                    last_tournament_row,
                ),
            ])

        games_header_row = len(tournament.players) + 4
        sheet.cell(row=games_header_row, column=1, value="Jeu")
        sheet.cell(row=games_header_row, column=2, value="Nombre de matchs")
        sheet.cell(row=games_header_row, column=3, value="Victoires Equipe A")
        sheet.cell(row=games_header_row, column=4, value="Victoires Equipe B")

        for row_index, _game in enumerate(games, start=games_header_row + 1):
            parameter_row = row_index - games_header_row + 1
            sheet.cell(row=row_index, column=1, value=self._game_formula(parameter_row))
            sheet.cell(
                row=row_index,
                column=2,
                value=f"=COUNTIF(Tournoi!$B${first_tournament_row}:$B${last_tournament_row},A{row_index})",
            )
            sheet.cell(
                row=row_index,
                column=3,
                value=(
                    f'=COUNTIFS(Tournoi!$B${first_tournament_row}:$B${last_tournament_row},A{row_index},'
                    f'Tournoi!$G${first_tournament_row}:$G${last_tournament_row},"Equipe A")'
                ),
            )
            sheet.cell(
                row=row_index,
                column=4,
                value=(
                    f'=COUNTIFS(Tournoi!$B${first_tournament_row}:$B${last_tournament_row},A{row_index},'
                    f'Tournoi!$G${first_tournament_row}:$G${last_tournament_row},"Equipe B")'
                ),
            )

        self._apply_title_style(sheet[1])
        self._apply_planning_header_style(sheet[games_header_row])
        self._apply_body_border(sheet)
        self._set_statistics_column_widths(sheet)

    def _fill_rules(self, sheet, tournament: Tournament, games: list[str]) -> None:
        sheet.title = "Règles"
        sheet.freeze_panes = "A2"

        sections = (
            self._badminton_rules_sections()
            if tournament.mode == "badminton"
            else self._unusual_games_rules_sections(tournament, games)
        )

        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=5)
        title_cell = sheet.cell(row=1, column=1, value="Règles du tournoi")
        title_cell.fill = self.TITLE_FILL
        title_cell.font = Font(color="FFFFFF", bold=True, size=14)
        title_cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.row_dimensions[1].height = 28

        row_index = 3
        for title, paragraphs in sections:
            sheet.merge_cells(start_row=row_index, start_column=1, end_row=row_index, end_column=5)
            title_cell = sheet.cell(row=row_index, column=1, value=title)
            title_cell.fill = self.HEADER_FILL
            title_cell.font = Font(bold=True, size=12)
            title_cell.alignment = Alignment(vertical="center")
            sheet.row_dimensions[row_index].height = 24
            row_index += 1

            for paragraph in paragraphs:
                sheet.merge_cells(start_row=row_index, start_column=1, end_row=row_index, end_column=5)
                cell = sheet.cell(row=row_index, column=1, value=paragraph)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                sheet.row_dimensions[row_index].height = self._rules_row_height(paragraph)
                row_index += 1

            row_index += 1

        for column in ("A", "B", "C", "D", "E"):
            sheet.column_dimensions[column].width = 24

        self._apply_body_border(sheet)

    def _unusual_games_rules_sections(self, tournament: Tournament, games: list[str]):
        return [
            (
                "Fonctionnement général",
                [
                    "Le tournoi se joue en 2 contre 2. À chaque manche, le planning indique le jeu, les deux équipes et les éventuels joueurs au repos.",
                    "Après chaque match, renseigner uniquement la colonne Équipe gagnante dans la feuille Tournoi avec Equipe A ou Equipe B.",
                ],
            ),
            (
                "Victoires",
                [
                    "Une victoire rapporte 1 point. Une défaite rapporte 0 point.",
                    "Le classement est calculé automatiquement à partir des résultats saisis dans la feuille Tournoi.",
                ],
            ),
            (
                "Critères de départage",
                [
                    "1. Nombre de victoires.",
                    "2. Difficulté du parcours : somme des points obtenus par les adversaires rencontrés.",
                    "3. Force des partenaires : somme des points obtenus par les partenaires rencontrés. En cas d'égalité, une valeur plus basse est meilleure.",
                    "4. Tirage au sort.",
                ],
            ),
            (
                "Règles des jeux",
                self._selected_game_rule_paragraphs(tournament, games),
            ),
        ]

    def _selected_game_rule_paragraphs(
        self,
        tournament: Tournament,
        games: list[str],
    ) -> list[str]:
        paragraphs = []
        for game in games:
            metadata = (tournament.game_rules or {}).get(game) or game_metadata_for(game)
            paragraphs.append(formatted_game_rule(game, metadata))

        return paragraphs or ["Aucun jeu sélectionné."]

    def _badminton_rules_sections(self):
        return [
            (
                "Fonctionnement général",
                [
                    "Le tournoi se joue en double, avec des équipes de deux joueurs.",
                    "Une manche contient plusieurs terrains. Sur chaque terrain, un match oppose Équipe A et Équipe B.",
                    "Le gagnant est saisi dans l’application Streamlit ou dans la colonne Équipe gagnante du fichier Excel.",
                ],
            ),
            (
                "Points et classement",
                [
                    "Une victoire rapporte 1 point. Une défaite rapporte 0 point.",
                    "Les critères de départage ci-dessous ne sont utilisés qu’en cas d’égalité.",
                    "1. Nombre de victoires.",
                    "2. Difficulté du parcours : somme des points des adversaires rencontrés. Une valeur élevée signifie que le joueur a affronté des adversaires performants.",
                    "3. Force des partenaires : somme des points des partenaires rencontrés. À résultats égaux, une valeur plus faible signifie que la performance a été obtenue avec des partenaires globalement moins bien classés.",
                    "4. Défaites.",
                    "5. Ordre alphabétique.",
                ],
            ),
            (
                "Repos et manches suivantes",
                [
                    "Selon le nombre de joueurs et de terrains, certains joueurs peuvent être au repos pendant une manche.",
                    "Les manches suivantes peuvent être générées dynamiquement selon les résultats, les repos et les rencontres précédentes.",
                ],
            ),
        ]

    def _rules_row_height(self, text: str) -> int:
        if len(text) > 180:
            return 62
        if len(text) > 120:
            return 48
        return 34

    def _set_calculations_column_widths(self, sheet) -> None:
        widths = {
            "A": 18,
            "B": 10,
            "C": 10,
            "D": 10,
            "E": 24,
            "F": 24,
        }

        for column, width in widths.items():
            sheet.column_dimensions[column].width = width

    def _set_badminton_calculations_column_widths(self, sheet) -> None:
        widths = {
            "A": 18,
            "B": 12,
            "C": 10,
            "D": 10,
            "E": 16,
            "F": 16,
            "G": 10,
        }

        for column, width in widths.items():
            sheet.column_dimensions[column].width = width

    def _set_statistics_column_widths(self, sheet) -> None:
        widths = {
            "A": 18,
            "B": 14,
            "C": 10,
            "D": 16,
            "E": 16,
            "F": 20,
        }

        for column, width in widths.items():
            sheet.column_dimensions[column].width = width

    def _badminton_player_stats(self, tournament: Tournament) -> dict[int, dict[str, int]]:
        stats = {
            player.id: {
                "victories": 0,
                "defeats": 0,
                "points": 0,
                "rests": 0,
            }
            for player in tournament.players
        }

        for rnd in tournament.rounds:
            for player in rnd.resting_players:
                stats[player.id]["rests"] += 1

            for match in rnd.matches:
                if match.winner not in (1, 2):
                    continue
                winning_team = match.team1 if match.winner == 1 else match.team2
                losing_team = match.team2 if match.winner == 1 else match.team1
                for player in winning_team.players():
                    stats[player.id]["victories"] += 1
                    stats[player.id]["points"] += 1
                for player in losing_team.players():
                    stats[player.id]["defeats"] += 1

        return stats

    def _player_match_count_formula(
        self,
        row_index: int,
        first_tournament_row: int,
        last_tournament_row: int,
    ) -> str:
        return (
            f"=COUNTIF(Tournoi!$C${first_tournament_row}:$F${last_tournament_row},"
            f"A{row_index})"
        )

    def _different_games_count_formula(
        self,
        row_index: int,
        first_tournament_row: int,
        last_tournament_row: int,
    ) -> str:
        player_condition = (
            f"(Tournoi!$C${first_tournament_row}:$C${last_tournament_row}=A{row_index})"
            f"+(Tournoi!$D${first_tournament_row}:$D${last_tournament_row}=A{row_index})"
            f"+(Tournoi!$E${first_tournament_row}:$E${last_tournament_row}=A{row_index})"
            f"+(Tournoi!$F${first_tournament_row}:$F${last_tournament_row}=A{row_index})"
        )
        return (
            f"=COUNTA(UNIQUE(FILTER(Tournoi!$B${first_tournament_row}:$B${last_tournament_row},"
            f"{player_condition})))"
        )

    def _victories_formula(
        self,
        player_cell: str,
        first_result_row: int,
        last_result_row: int,
    ) -> str:
        # Compte les lignes où le joueur figure en équipe A et l'équipe A a gagné,
        # plus les lignes où il figure en équipe B et l'équipe B a gagné.
        return (
            f'=SUMPRODUCT((Tournoi!$G${first_result_row}:$G${last_result_row}="Equipe A")'
            f'*((Tournoi!$C${first_result_row}:$C${last_result_row}={player_cell})'
            f'+(Tournoi!$D${first_result_row}:$D${last_result_row}={player_cell})))'
            f'+SUMPRODUCT((Tournoi!$G${first_result_row}:$G${last_result_row}="Equipe B")'
            f'*((Tournoi!$E${first_result_row}:$E${last_result_row}={player_cell})'
            f'+(Tournoi!$F${first_result_row}:$F${last_result_row}={player_cell})))'
        )

    def _buchholz_formula(
        self,
        player_cell: str,
        first_tournament_row: int,
        last_tournament_row: int,
        last_calculation_row: int,
    ) -> str:
        # Somme des points de tous les adversaires rencontrés (critère Buchholz).
        player_range = f"Calculs!$A$2:$A${last_calculation_row}"
        points_range = f"Calculs!$D$2:$D${last_calculation_row}"

        return (
            f"=SUMPRODUCT(((Tournoi!$C${first_tournament_row}:$C${last_tournament_row}={player_cell})"
            f"+(Tournoi!$D${first_tournament_row}:$D${last_tournament_row}={player_cell}))"
            f"*(XLOOKUP(Tournoi!$E${first_tournament_row}:$E${last_tournament_row},{player_range},{points_range})"
            f"+XLOOKUP(Tournoi!$F${first_tournament_row}:$F${last_tournament_row},{player_range},{points_range})))"
            f"+SUMPRODUCT(((Tournoi!$E${first_tournament_row}:$E${last_tournament_row}={player_cell})"
            f"+(Tournoi!$F${first_tournament_row}:$F${last_tournament_row}={player_cell}))"
            f"*(XLOOKUP(Tournoi!$C${first_tournament_row}:$C${last_tournament_row},{player_range},{points_range})"
            f"+XLOOKUP(Tournoi!$D${first_tournament_row}:$D${last_tournament_row},{player_range},{points_range})))"
        )

    def _partner_coefficient_formula(
        self,
        player_cell: str,
        first_tournament_row: int,
        last_tournament_row: int,
        last_calculation_row: int,
    ) -> str:
        # Somme des points de tous les partenaires rencontrés (force des partenaires).
        player_range = f"Calculs!$A$2:$A${last_calculation_row}"
        points_range = f"Calculs!$D$2:$D${last_calculation_row}"

        return (
            f"=SUMPRODUCT((Tournoi!$C${first_tournament_row}:$C${last_tournament_row}={player_cell})"
            f"*XLOOKUP(Tournoi!$D${first_tournament_row}:$D${last_tournament_row},{player_range},{points_range}))"
            f"+SUMPRODUCT((Tournoi!$D${first_tournament_row}:$D${last_tournament_row}={player_cell})"
            f"*XLOOKUP(Tournoi!$C${first_tournament_row}:$C${last_tournament_row},{player_range},{points_range}))"
            f"+SUMPRODUCT((Tournoi!$E${first_tournament_row}:$E${last_tournament_row}={player_cell})"
            f"*XLOOKUP(Tournoi!$F${first_tournament_row}:$F${last_tournament_row},{player_range},{points_range}))"
            f"+SUMPRODUCT((Tournoi!$F${first_tournament_row}:$F${last_tournament_row}={player_cell})"
            f"*XLOOKUP(Tournoi!$E${first_tournament_row}:$E${last_tournament_row},{player_range},{points_range}))"
        )

    def _defeats_formula(
        self,
        player_cell: str,
        first_result_row: int,
        last_result_row: int,
    ) -> str:
        return (
            f'=SUMPRODUCT((Tournoi!$G${first_result_row}:$G${last_result_row}="Equipe B")'
            f'*((Tournoi!$C${first_result_row}:$C${last_result_row}={player_cell})'
            f'+(Tournoi!$D${first_result_row}:$D${last_result_row}={player_cell})))'
            f'+SUMPRODUCT((Tournoi!$G${first_result_row}:$G${last_result_row}="Equipe A")'
            f'*((Tournoi!$E${first_result_row}:$E${last_result_row}={player_cell})'
            f'+(Tournoi!$F${first_result_row}:$F${last_result_row}={player_cell})))'
        )

    def _planning_rows(self, tournament: Tournament) -> list[list[str | int]]:
        rows = []
        player_rows = {
            player.id: index
            for index, player in enumerate(tournament.players, start=2)
        }
        game_rows = {
            game: index
            for index, game in enumerate(self._games(tournament), start=2)
        }

        for rnd in tournament.rounds:
            resting_players = ", ".join(player.name for player in rnd.resting_players)
            absent_players = ", ".join(player.name for player in rnd.absent_players)
            for match_index, match in enumerate(rnd.matches, start=1):
                game_value = (
                    self._game_formula(game_rows[match.game])
                    if match.game in game_rows
                    else match.game or ""
                )
                rows.append(
                    [
                        rnd.number,
                        f"Terrain {match.court or match_index}",
                        game_value,
                        self._player_formula(player_rows[match.team1.player1.id]),
                        self._optional_player_formula(player_rows, match.team1.player2),
                        self._player_formula(player_rows[match.team2.player1.id]),
                        self._optional_player_formula(player_rows, match.team2.player2),
                        resting_players,
                        {
                            1: "Equipe A",
                            2: "Equipe B",
                        }.get(match.winner, ""),
                        absent_players,
                    ]
                )

        return rows

    def _games(self, tournament: Tournament) -> list[str]:
        used_games = [
            match.game
            for rnd in tournament.rounds
            for match in rnd.matches
            if match.game is not None
        ]
        used_game_set = set(used_games)

        if tournament.game_order:
            return [
                game
                for game in tournament.game_order
                if game in used_game_set
            ]

        if used_game_set and used_game_set <= set(GAMES):
            return [
                game
                for game in GAMES
                if game in used_game_set
            ]

        games = []
        for game in used_games:
            if game not in games:
                games.append(game)

        return games

    def _game_match_counts(self, tournament: Tournament, games: list[str]) -> dict[str, int]:
        used_game_set = set(games)

        if used_game_set and used_game_set <= set(GAME_MATCH_COUNTS):
            return {
                game: GAME_MATCH_COUNTS[game]
                for game in games
            }

        counter = Counter(
            match.game
            for rnd in tournament.rounds
            for match in rnd.matches
            if match.game is not None
        )
        return {
            game: counter[game]
            for game in games
        }

    def _player_formula(self, row_index: int) -> str:
        return f"=Paramètres!$A${row_index}"

    def _optional_player_formula(self, player_rows: dict[int, int], player) -> str:
        """Cellule vide pour le joueur seul d'un match à 2 contre 1."""
        return "" if player is None else self._player_formula(player_rows[player.id])

    def _game_formula(self, row_index: int) -> str:
        return f"=Paramètres!$C${row_index}"

    def _apply_title_style(self, cells) -> None:
        for cell in cells:
            if cell.value is None:
                continue

            cell.fill = self.TITLE_FILL
            cell.font = self.TITLE_FONT
            cell.alignment = Alignment(horizontal="center")

    def _apply_planning_header_style(self, cells) -> None:
        for cell in cells:
            cell.fill = self.HEADER_FILL
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center")

    def _apply_round_fill(self, sheet, winner_column: int | None = None) -> None:
        max_column = sheet.max_column

        for row in sheet.iter_rows(min_row=2, max_col=max_column):
            round_number = row[0].value
            fill = self.ROUND_FILLS[int(round_number) % 2]

            for cell in row:
                if winner_column is not None and cell.column == winner_column:
                    cell.fill = self.WINNER_FILL
                else:
                    cell.fill = fill

    def _apply_body_border(self, sheet) -> None:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None:
                    cell.border = self.THIN_BORDER

    def _auto_adjust_columns(self, sheet) -> None:
        for column_cells in sheet.columns:
            max_length = 0
            column_letter = get_column_letter(column_cells[0].column)

            for cell in column_cells:
                if cell.value is None:
                    continue

                max_length = max(max_length, len(str(cell.value)))

            sheet.column_dimensions[column_letter].width = max_length + 2
