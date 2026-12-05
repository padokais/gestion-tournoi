import pytest
from openpyxl import load_workbook

from badminton_ranking import BADMINTON_RANKING_HEADERS
from badminton_workflow import (
    create_badminton_tournament,
    export_played_tournament,
    generate_next_round,
    ranking_rows,
    validate_current_round,
)


def player_names(count=8):
    return [f"Joueur {index + 1}" for index in range(count)]


def test_interactive_workflow_validates_round_and_updates_ranking():
    tournament = create_badminton_tournament(player_names(), courts=2)

    state = validate_current_round(tournament, 0, [1, 2])
    ranking = ranking_rows(tournament, 1)

    assert len(state.played_rounds) == 1
    assert state.known_results == {(1, 1): 1, (1, 2): 2}
    assert sum(row["Victoires"] for row in ranking) == 4
    assert sum(row["Défaites"] for row in ranking) == 4
    assert sum(row["Victoires"] for row in ranking) == 4
    assert sum(row["Matchs joués"] for row in ranking) == 8


def test_interactive_workflow_requires_every_result():
    tournament = create_badminton_tournament(player_names(), courts=2)

    with pytest.raises(
        ValueError,
        match="Un résultat doit être renseigné pour chaque match",
    ):
        validate_current_round(tournament, 0, [1])


def test_interactive_workflow_generates_next_round_from_played_state():
    tournament = create_badminton_tournament(player_names(10), courts=2)
    validate_current_round(tournament, 0, [1, 2])

    generate_next_round(tournament, played_round_count=1)

    assert len(tournament.rounds) == 2
    assert tournament.rounds[1].number == 2
    assert len(tournament.rounds[1].matches) == 2
    assert len(tournament.rounds[1].resting_players) == 2


def test_interactive_workflow_can_generate_planned_partial_round():
    tournament = create_badminton_tournament(player_names(22), courts=5)
    validate_current_round(tournament, 0, [1, 2, 1, 2, 1])
    generate_next_round(tournament, played_round_count=1, match_count=1)

    assert len(tournament.rounds[1].matches) == 1
    assert len(tournament.rounds[1].resting_players) == 18


def test_interactive_export_contains_all_rounds_with_partial_results(tmp_path):
    tournament = create_badminton_tournament(player_names(), courts=2)
    validate_current_round(tournament, 0, [1, 2])
    generate_next_round(tournament, played_round_count=1)

    output_path = export_played_tournament(
        tournament,
        played_round_count=1,
        output_path=tmp_path / "badminton.xlsx",
    )
    sheet = load_workbook(output_path, data_only=False)["Tournoi"]
    workbook = load_workbook(output_path, data_only=False)

    # Toutes les manches sont exportées (1 header + 2 matchs × 2 manches)
    assert sheet.max_row == 5
    # Résultats de la manche jouée
    assert sheet["G2"].value == "Equipe A"
    assert sheet["G3"].value == "Equipe B"
    # Manche suivante sans résultat
    assert sheet["G4"].value in ("", None)
    assert sheet["G5"].value in ("", None)
    assert [cell.value for cell in workbook["Classement"][1]] == BADMINTON_RANKING_HEADERS
    assert [cell.value for cell in workbook["Calculs"][1]] == [
        "Joueur",
        "Matchs joués",
        "Victoires",
        "Défaites",
        "Difficulté du parcours",
        "Force des partenaires",
        "Repos",
    ]


def test_interactive_ranking_matches_excel_export(tmp_path):
    tournament = create_badminton_tournament(player_names(10), courts=2)
    validate_current_round(tournament, 0, [1, 2])
    expected_rows = ranking_rows(tournament, 1)

    output_path = export_played_tournament(
        tournament,
        played_round_count=1,
        output_path=tmp_path / "badminton.xlsx",
    )
    ranking_sheet = load_workbook(output_path, data_only=False)["Classement"]

    exported_rows = [
        {
            header: ranking_sheet.cell(row=row_index, column=column_index).value
            for column_index, header in enumerate(BADMINTON_RANKING_HEADERS, start=1)
        }
        for row_index in range(2, ranking_sheet.max_row + 1)
    ]
    assert exported_rows == expected_rows
