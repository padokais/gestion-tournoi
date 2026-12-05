from collections import Counter

import pytest
from openpyxl import load_workbook

from badminton_ranking import BADMINTON_RANKING_HEADERS, badminton_ranking_rows
from config import (
    DEFAULT_PLAYERS,
    TOURNAMENT_DATE,
    TOURNAMENT_NAME,
    TOURNAMENT_OUTPUT,
    joueurs_actifs_par_manche,
    joueurs_au_repos_par_manche,
    manches_par_tournoi,
    matchs_par_manche,
)
from excel_export import ExcelExporter
from game_allocator import GameAllocator
from models import Player
from planning_generator import PlanningGenerator
from strategies import get_strategy
from streamlit_config import build_streamlit_config, generate_from_streamlit_config


TEST_GAMES = [
    "Jeu 1",
    "Jeu 2",
    "Jeu 3",
    "Jeu 4",
    "Jeu 5",
    "Jeu 6",
    "Jeu 7",
]


def test_excel_file_is_created(tournament, tmp_path):
    output_path = tmp_path / "tournoi.xlsx"

    exported_path = ExcelExporter(output_path).export(tournament)

    assert exported_path == output_path
    assert output_path.exists()


def test_badminton_export_displays_courts_instead_of_games(tmp_path):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(30)
    ]
    tournament = get_strategy("badminton").generate_tournament(
        players,
        courts=5,
    )

    output_path = ExcelExporter(tmp_path / "badminton.xlsx").export(tournament)
    sheet = load_workbook(output_path, data_only=False)["Tournoi"]

    assert sheet["B1"].value == "Terrain"
    assert [sheet.cell(row=row, column=2).value for row in range(2, 7)] == [
        "Terrain 1",
        "Terrain 2",
        "Terrain 3",
        "Terrain 4",
        "Terrain 5",
    ]
    assert sheet["H2"].value == ", ".join(
        player.name for player in tournament.rounds[0].resting_players
    )


def test_badminton_export_uses_specific_ranking_calculations_and_rules(tmp_path, monkeypatch):
    monkeypatch.setattr("strategies.badminton.random.shuffle", lambda x: None)
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(10)
    ]
    tournament = get_strategy("badminton").generate_tournament(
        players,
        courts=2,
    )
    tournament.rounds[0].matches[0].winner = 1
    tournament.rounds[0].matches[1].winner = 2

    output_path = ExcelExporter(tmp_path / "badminton.xlsx").export(tournament)
    workbook = load_workbook(output_path, data_only=False)
    calculations = workbook["Calculs"]
    ranking = workbook["Classement"]
    rules = workbook["Règles"]

    assert [cell.value for cell in calculations[1]] == [
        "Joueur",
        "Matchs joués",
        "Victoires",
        "Défaites",
        "Points",
        "Difficulté du parcours",
        "Force des partenaires",
        "Repos",
    ]
    assert calculations["C2"].value == 1
    assert calculations["E2"].value == calculations["C2"].value
    assert calculations["H10"].value == 1
    assert calculations.max_column == 8

    assert [cell.value for cell in ranking[1]] == BADMINTON_RANKING_HEADERS
    assert ranking["B2"].value == "Joueur 1"
    assert ranking["C2"].value == 1
    assert ranking["D2"].value == 1
    assert ranking["F2"].value == ranking["D2"].value
    assert not isinstance(ranking["B2"].value, str) or not ranking["B2"].value.startswith("=")
    assert ranking.max_column == 9

    expected_first_row = badminton_ranking_rows(tournament)[0]
    assert [ranking.cell(row=2, column=column).value for column in range(1, 10)] == [
        expected_first_row[header]
        for header in BADMINTON_RANKING_HEADERS
    ]
    assert {
        cell.fill.fgColor.rgb for cell in ranking[2]
    } == {"00FFD966"}
    assert {
        cell.fill.fgColor.rgb for cell in ranking[3]
    } == {"00D9E1F2"}
    assert {
        cell.fill.fgColor.rgb for cell in ranking[4]
    } == {"00F4B183"}
    assert {
        cell.fill.fgColor.rgb
        for cell in ranking[ranking.max_row]
    } == {"00F4CCCC"}

    rule_values = [
        cell.value
        for row in rules.iter_rows()
        for cell in row
        if cell.value
    ]
    assert any("se joue en double" in value for value in rule_values)
    assert any("plusieurs terrains" in value for value in rule_values)
    assert any("victoire rapporte 1 point" in value for value in rule_values)
    assert any("Difficulté du parcours" in value for value in rule_values)
    assert any("Force des partenaires" in value for value in rule_values)
    assert any("ne sont utilisés qu’en cas d’égalité" in value for value in rule_values)
    assert any("générées dynamiquement" in value for value in rule_values)
    assert not any("Cornhole" in value for value in rule_values)
    assert not any("Règles des jeux" == value for value in rule_values)


def test_unusual_games_rules_are_built_from_selected_games(tmp_path):
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi règles",
        tournament_date="2026-08-15",
        rounds=2,
        players_text="\n".join(f"Joueur {index + 1}" for index in range(8)),
        selected_games=["Cornhole"],
        custom_games=[
            {
                "nom": "Spikeball",
                "regle": "Faire rebondir la balle sur le filet.",
                "distance": "Terrain libre",
                "condition_victoire": "Première équipe à 21 points.",
            }
        ],
    )
    tournament = generate_from_streamlit_config(configuration)

    output_path = ExcelExporter(tmp_path / "tournoi-regles.xlsx").export(tournament)
    rules = load_workbook(output_path)["Règles"]
    values = [
        cell.value
        for row in rules.iter_rows()
        for cell in row
        if cell.value
    ]

    assert any("Cornhole" in value for value in values)
    assert any("Spikeball" in value for value in values)
    assert any("Objectif :" in value for value in values)
    assert any("Déroulement :" in value for value in values)
    assert any("Distance : Terrain libre" in value for value in values)
    assert any("Victoire : Première équipe à 21 points." in value for value in values)
    assert any("Faire rebondir la balle" in value for value in values)
    assert not any("Mölkky" in value for value in values)


def test_unusual_games_excel_keeps_ordered_games_in_parameters_and_rules(tmp_path):
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi règles",
        tournament_date="2026-08-15",
        rounds=2,
        players_text="\n".join(f"Joueur {index + 1}" for index in range(8)),
        ordered_games=[
            {"id": "catalog:Kubb", "type": "catalog", "nom": "Kubb"},
            {
                "id": "custom:1",
                "type": "custom",
                "nom": "Spikeball",
                "regle": "Faire rebondir la balle sur le filet.",
            },
            {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        ],
    )
    tournament = generate_from_streamlit_config(configuration)

    output_path = ExcelExporter(tmp_path / "tournoi-ordre.xlsx").export(tournament)
    workbook = load_workbook(output_path)

    parameters = workbook["Paramètres"]
    assert [parameters.cell(row=row, column=3).value for row in range(2, 5)] == [
        "Kubb",
        "Spikeball",
        "Cornhole",
    ]

    rules = workbook["Règles"]
    rule_values = [
        cell.value
        for row in rules.iter_rows()
        for cell in row
        if isinstance(cell.value, str)
    ]
    kubb_index = next(index for index, value in enumerate(rule_values) if "Kubb" in value)
    spikeball_index = next(
        index
        for index, value in enumerate(rule_values)
        if "Spikeball" in value
    )
    cornhole_index = next(
        index
        for index, value in enumerate(rule_values)
        if "Cornhole" in value
    )
    assert kubb_index < spikeball_index < cornhole_index


def test_default_excel_file_uses_tournament_name(tournament, monkeypatch, tmp_path):
    output_path = tmp_path / TOURNAMENT_OUTPUT.name

    monkeypatch.setattr("excel_export.TOURNAMENT_OUTPUT", output_path)

    exported_path = ExcelExporter().export(tournament)

    assert exported_path == output_path
    assert output_path.exists()


def test_excel_export_creates_output_directory(tournament, tmp_path):
    output_path = tmp_path / "missing-output" / "tournoi.xlsx"

    exported_path = ExcelExporter(output_path).export(tournament)

    assert exported_path == output_path
    assert output_path.exists()
    assert output_path.parent.exists()


def test_excel_workbook_layout_for_current_config(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    workbook = load_workbook(output_path)

    exported_games = []
    for rnd in tournament.rounds:
        for match in rnd.matches:
            if match.game not in exported_games:
                exported_games.append(match.game)
    exported_game_match_counts = Counter(
        match.game
        for rnd in tournament.rounds
        for match in rnd.matches
    )
    assert_dynamic_workbook(
        workbook,
        tournament,
        exported_games,
        exported_game_match_counts,
    )

    parameters = workbook["Paramètres"]
    metadata_start_row = max(len(tournament.players), len(exported_games)) + 4
    assert parameters.cell(row=metadata_start_row, column=5).value == "Tournoi"
    assert parameters.cell(row=metadata_start_row, column=6).value == TOURNAMENT_NAME
    assert parameters.cell(row=metadata_start_row + 1, column=5).value == "Date"
    assert parameters.cell(row=metadata_start_row + 1, column=6).value == TOURNAMENT_DATE

    for row_index, player_name in enumerate(DEFAULT_PLAYERS, start=2):
        assert parameters.cell(row=row_index, column=1).value == player_name


@pytest.mark.parametrize("player_count", [8, 10, 12, 16, 20, 28])
def test_excel_export_is_dynamic_for_supported_player_counts(player_count, tmp_path):
    tournament, games, game_match_counts = generate_tournament(player_count)
    output_path = ExcelExporter(tmp_path / f"tournoi-{player_count}.xlsx").export(tournament)
    workbook = load_workbook(output_path)

    assert_dynamic_workbook(workbook, tournament, games, game_match_counts)


def test_excel_export_displays_forced_absences_separately_from_rests(tmp_path):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(11)
    ]
    game_match_counts = balanced_game_match_counts(11, TEST_GAMES)
    tournament = PlanningGenerator(
        players,
        game_allocator=GameAllocator(TEST_GAMES, game_match_counts),
        absences=[{"joueur": "Joueur 1", "manches": [1]}],
    ).generate_tournament()
    output_path = ExcelExporter(tmp_path / "tournoi-absences.xlsx").export(tournament)
    workbook = load_workbook(output_path)
    tournament_sheet = workbook["Tournoi"]

    assert "Joueur 1" not in (tournament_sheet["H2"].value or "")
    assert "Joueur 1" in tournament_sheet["I2"].value


def assert_dynamic_workbook(workbook, tournament, games, game_match_counts):
    player_count = len(tournament.players)
    tournament_row_count = sum(len(rnd.matches) for rnd in tournament.rounds)
    last_tournament_row = tournament_row_count + 1
    last_calculation_row = player_count + 1
    games_header_row = player_count + 4
    metadata_start_row = max(player_count, len(games)) + 4

    assert workbook.sheetnames == [
        "Paramètres",
        "Tournoi",
        "Calculs",
        "Classement",
        "Statistiques",
        "Règles",
    ]
    assert "Planning" not in workbook.sheetnames
    assert "Résultats" not in workbook.sheetnames

    parameters = workbook["Paramètres"]
    assert parameters["A1"].value == "Joueurs"
    assert parameters["C1"].value == "Jeux"
    assert parameters["D1"].value == "Matchs souhaités"
    assert parameters["E1"].value == "Paramètres"
    assert parameters["E2"].value == "Points victoire"
    assert parameters["F2"].value == 1
    assert parameters["E3"].value == "Points défaite"
    assert parameters["F3"].value == 0
    assert parameters["E5"].value == "Contrôle des matchs"
    assert parameters["F6"].value == "=COUNTA(Tournoi!$B:$B)-1"
    assert parameters["F7"].value == f"=SUM($D$2:$D${len(games) + 1})"
    assert parameters["F8"].value == "=F7-F6"
    assert len(parameters.conditional_formatting) == 1

    assert parameters.cell(row=metadata_start_row + 2, column=5).value == "Nombre de joueurs"
    assert parameters.cell(row=metadata_start_row + 2, column=6).value == player_count
    assert parameters.cell(row=metadata_start_row + 3, column=5).value == "Nombre de manches"
    assert parameters.cell(row=metadata_start_row + 3, column=6).value == len(tournament.rounds)
    assert parameters.cell(row=metadata_start_row + 4, column=5).value == "Matchs par manche"
    assert parameters.cell(row=metadata_start_row + 4, column=6).value == matchs_par_manche(player_count)
    assert parameters.cell(row=metadata_start_row + 5, column=5).value == "Joueurs actifs par manche"
    assert parameters.cell(row=metadata_start_row + 5, column=6).value == joueurs_actifs_par_manche(player_count)
    assert parameters.cell(row=metadata_start_row + 6, column=5).value == "Joueurs au repos par manche"
    assert parameters.cell(row=metadata_start_row + 6, column=6).value == joueurs_au_repos_par_manche(player_count)

    for row_index, player in enumerate(tournament.players, start=2):
        assert parameters.cell(row=row_index, column=1).value == player.name

    for row_index, game in enumerate(games, start=2):
        assert parameters.cell(row=row_index, column=3).value == game
        assert parameters.cell(row=row_index, column=4).value == game_match_counts[game]

    tournament_sheet = workbook["Tournoi"]
    assert [cell.value for cell in tournament_sheet[1]] == [
        "Manche",
        "Jeu",
        "Equipe A - Joueur 1",
        "Equipe A - Joueur 2",
        "Equipe B - Joueur 1",
        "Equipe B - Joueur 2",
        "Équipe gagnante",
        "Repos",
        "Absents",
    ]
    assert tournament_sheet.max_row == last_tournament_row
    assert tournament_sheet.freeze_panes == "A2"
    assert tournament_sheet["B2"].value.startswith("=Paramètres!$C$")
    assert tournament_sheet["C2"].value.startswith("=Paramètres!$A$")
    assert tournament_sheet["G2"].fill.fgColor.rgb == "00FFF2CC"
    validations = list(tournament_sheet.data_validations.dataValidation)
    assert len(validations) == 1
    assert validations[0].formula1 == '"Equipe A,Equipe B"'
    assert f"G2:G{last_tournament_row}" in str(validations[0].sqref)

    first_round_match_count = len(tournament.rounds[0].matches)
    first_merge = f"A2:A{first_round_match_count + 1}"
    assert first_merge in [str(merged_range) for merged_range in tournament_sheet.merged_cells.ranges]
    assert tournament_sheet["A2"].alignment.horizontal == "center"
    assert tournament_sheet["A2"].alignment.vertical == "center"

    first_resting_players = ", ".join(player.name for player in tournament.rounds[0].resting_players)
    assert tournament_sheet["H2"].value in (None, "", first_resting_players)
    first_absent_players = ", ".join(player.name for player in tournament.rounds[0].absent_players)
    assert tournament_sheet["I2"].value in (None, "", first_absent_players)

    calculations = workbook["Calculs"]
    assert calculations.sheet_state == "hidden"
    assert calculations.max_row == last_calculation_row
    assert [cell.value for cell in calculations[1]] == [
        "Joueur",
        "Victoires",
        "Défaites",
        "Points",
        "Difficulté du parcours",
        "Force des partenaires",
    ]
    assert calculations["A2"].value == "=Paramètres!$A$2"
    assert f"Tournoi!$G$2:$G${last_tournament_row}" in calculations["B2"].value
    assert f"Tournoi!$C$2:$C${last_tournament_row}" in calculations["B2"].value
    assert f"Tournoi!$F$2:$F${last_tournament_row}" in calculations["C2"].value
    assert calculations["D2"].value == "=B2*Paramètres!$F$2+C2*Paramètres!$F$3"
    assert f"Calculs!$A$2:$A${last_calculation_row}" in calculations["E2"].value
    assert f"Calculs!$D$2:$D${last_calculation_row}" in calculations["E2"].value
    assert f"Tournoi!$B$2:$B${last_tournament_row}" not in calculations["E2"].value
    assert f"Calculs!$D$2:$D${last_calculation_row}" in calculations["F2"].value

    for row_index in range(2, last_calculation_row + 1):
        assert calculations[f"E{row_index}"].value.startswith("=SUMPRODUCT")
        assert calculations[f"F{row_index}"].value.startswith("=SUMPRODUCT")

    ranking = workbook["Classement"]
    assert ranking.freeze_panes == "A2"
    assert ranking.max_row == player_count + 1
    assert ranking["A2"].value == 1
    assert ranking.cell(row=last_calculation_row, column=1).value == player_count
    assert ranking["B2"].value.startswith(
        f"=INDEX(SORTBY(Calculs!$A$2:$F${last_calculation_row},"
    )
    assert f"Calculs!$D$2:$D${last_calculation_row},-1" in ranking["B2"].value
    assert f"Calculs!$E$2:$E${last_calculation_row},-1" in ranking["B2"].value
    assert f"Calculs!$F$2:$F${last_calculation_row},1" in ranking["B2"].value
    assert f"Calculs!$B$2:$B${last_calculation_row},-1" in ranking["B2"].value
    assert f"Calculs!$A$2:$A${last_calculation_row},1" in ranking["B2"].value
    assert {
        cell.fill.fgColor.rgb for cell in ranking[2]
    } == {"00FFD966"}
    assert {
        cell.fill.fgColor.rgb for cell in ranking[3]
    } == {"00D9E1F2"}
    assert {
        cell.fill.fgColor.rgb for cell in ranking[4]
    } == {"00F4B183"}
    assert {
        cell.fill.fgColor.rgb
        for cell in ranking[last_calculation_row]
    } == {"00F4CCCC"}
    assert ranking["F1"].alignment.wrap_text
    assert ranking["G1"].alignment.wrap_text
    assert ranking["F1"].alignment.vertical == "center"
    assert ranking["G1"].alignment.vertical == "center"
    assert ranking.column_dimensions["F"].width == 16
    assert ranking.column_dimensions["G"].width == 16
    assert "Critères de départage" not in [
        cell.value
        for row in ranking.iter_rows()
        for cell in row
    ]

    statistics = workbook["Statistiques"]
    assert statistics.sheet_state == "hidden"
    assert statistics.max_row == games_header_row + len(games)
    assert statistics["A2"].value == "=Calculs!A2"
    assert statistics["B2"].value == f"=COUNTIF(Tournoi!$C$2:$F${last_tournament_row},A2)"
    assert statistics["F2"].value.startswith(
        f"=COUNTA(UNIQUE(FILTER(Tournoi!$B$2:$B${last_tournament_row},"
    )
    assert [cell.value for cell in statistics[games_header_row][:4]] == [
        "Jeu",
        "Nombre de matchs",
        "Victoires Equipe A",
        "Victoires Equipe B",
    ]
    first_game_row = games_header_row + 1
    assert statistics.cell(row=first_game_row, column=1).value == "=Paramètres!$C$2"
    assert statistics.cell(row=first_game_row, column=2).value == (
        f"=COUNTIF(Tournoi!$B$2:$B${last_tournament_row},A{first_game_row})"
    )
    assert statistics.cell(row=first_game_row, column=3).value == (
        f'=COUNTIFS(Tournoi!$B$2:$B${last_tournament_row},A{first_game_row},'
        f'Tournoi!$G$2:$G${last_tournament_row},"Equipe A")'
    )

    rules = workbook["Règles"]
    values = [
        cell.value
        for row in rules.iter_rows()
        for cell in row
        if cell.value
    ]
    assert "Règles du tournoi" in values
    assert "Fonctionnement général" in values
    assert "Points" in values
    assert "Critères de départage" in values
    assert "Règles des jeux" in values
    assert any(
        game in value
        for game in games
        for value in values
    )
    assert rules["A4"].alignment.wrap_text
    assert "A1:E1" in [str(merged_range) for merged_range in rules.merged_cells.ranges]


def generate_tournament(player_count):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(player_count)
    ]
    game_match_counts = balanced_game_match_counts(player_count, TEST_GAMES)
    tournament = PlanningGenerator(
        players,
        game_allocator=GameAllocator(TEST_GAMES, game_match_counts),
    ).generate_tournament()
    exported_games = []
    for rnd in tournament.rounds:
        for match in rnd.matches:
            if match.game not in exported_games:
                exported_games.append(match.game)
    exported_game_match_counts = Counter(
        match.game
        for rnd in tournament.rounds
        for match in rnd.matches
    )
    return tournament, exported_games, exported_game_match_counts


def balanced_game_match_counts(player_count, games):
    total_matches = manches_par_tournoi(player_count) * matchs_par_manche(player_count)
    base_count = total_matches // len(games)
    extra_matches = total_matches % len(games)

    return {
        game: base_count + (1 if index < extra_matches else 0)
        for index, game in enumerate(games)
    }
