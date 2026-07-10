from copy import deepcopy

from openpyxl import load_workbook

from dynamic_tournament import TournamentState, state_from_tournament
from excel_export import ExcelExporter
from excel_import import full_tournament_from_excel, state_from_excel
from models import Tournament
from models import Player
from strategies import get_strategy


def test_excel_import_from_blank_file_has_no_played_rounds(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)

    state = state_from_excel(output_path)

    assert state.played_rounds == []
    assert state.known_results == {}
    assert not state.partner_counts
    assert not state.opponent_counts
    assert not state.rest_counts


def test_excel_import_reads_first_completed_round(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_winners(output_path, tournament, played_round_count=1)
    expected_tournament = _played_tournament(tournament, played_round_count=1)

    _assert_equivalent_states(
        state_from_excel(output_path),
        state_from_tournament(expected_tournament),
    )


def test_excel_import_reads_three_completed_rounds(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_winners(output_path, tournament, played_round_count=3)
    expected_tournament = _played_tournament(tournament, played_round_count=3)

    _assert_equivalent_states(
        state_from_excel(output_path),
        state_from_tournament(expected_tournament),
    )


def test_excel_import_ignores_incomplete_round(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_winners(output_path, tournament, played_round_count=2)
    _clear_last_winner_of_round(output_path, tournament, round_number=2)
    expected_tournament = _played_tournament(tournament, played_round_count=1)

    imported_state = state_from_excel(output_path)

    _assert_equivalent_states(
        imported_state,
        state_from_tournament(expected_tournament),
    )
    assert [rnd.number for rnd in imported_state.played_rounds] == [1]


def test_excel_import_matches_state_built_from_tournament(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_winners(output_path, tournament, played_round_count=3)
    expected_tournament = _played_tournament(tournament, played_round_count=3)

    imported_state = TournamentState.from_excel(output_path)
    expected_state = TournamentState.from_tournament(expected_tournament)

    assert imported_state.partner_counts == expected_state.partner_counts
    assert imported_state.opponent_counts == expected_state.opponent_counts
    assert imported_state.rest_counts == expected_state.rest_counts
    assert imported_state.player_game_counts == expected_state.player_game_counts
    assert imported_state.known_results == expected_state.known_results


def test_excel_import_restores_badminton_mode_and_courts(tmp_path):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(30)
    ]
    tournament = get_strategy("badminton").generate_tournament(players, courts=5)
    output_path = ExcelExporter(tmp_path / "badminton.xlsx").export(tournament)

    imported = full_tournament_from_excel(output_path)

    assert imported.mode == "badminton"
    assert imported.courts == 5
    assert [match.court for match in imported.rounds[0].matches] == [1, 2, 3, 4, 5]
    assert all(match.game == "Badminton" for match in imported.rounds[0].matches)


def test_excel_import_restores_absent_players_separately_from_rests(tmp_path):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]
    tournament = get_strategy("badminton").generate_tournament(
        players,
        courts=5,
        absences=[
            {"joueur": "Joueur 1", "manches": [1]},
            {"joueur": "Joueur 2", "manches": [1]},
        ],
    )
    output_path = ExcelExporter(tmp_path / "badminton-absences.xlsx").export(tournament)

    imported = full_tournament_from_excel(output_path)
    state = TournamentState.from_tournament(imported)

    assert [player.name for player in imported.rounds[0].absent_players] == [
        "Joueur 1",
        "Joueur 2",
    ]
    assert "Joueur 1" not in [
        player.name
        for player in imported.rounds[0].resting_players
    ]
    assert state.absence_counts[0] == 1
    assert state.rest_counts[0] == 0


def _fill_winners(output_path, tournament, played_round_count: int) -> None:
    workbook = load_workbook(output_path)
    sheet = workbook["Tournoi"]
    row_index = 2

    for rnd in tournament.rounds[:played_round_count]:
        for match_index, _match in enumerate(rnd.matches):
            sheet.cell(row=row_index, column=7).value = (
                "Equipe A" if match_index % 2 == 0 else "Equipe B"
            )
            row_index += 1

    workbook.save(output_path)


def _clear_last_winner_of_round(output_path, tournament, round_number: int) -> None:
    workbook = load_workbook(output_path)
    sheet = workbook["Tournoi"]
    row_index = 2 + sum(len(rnd.matches) for rnd in tournament.rounds[: round_number - 1])
    row_index += len(tournament.rounds[round_number - 1].matches) - 1
    sheet.cell(row=row_index, column=7).value = None
    workbook.save(output_path)


def _played_tournament(tournament, played_round_count: int) -> Tournament:
    played_tournament = Tournament(
        players=list(tournament.players),
        rounds=deepcopy(tournament.rounds[:played_round_count]),
    )

    for rnd in played_tournament.rounds:
        for match_index, match in enumerate(rnd.matches):
            match.winner = 1 if match_index % 2 == 0 else 2

    return played_tournament


def _assert_equivalent_states(imported_state, expected_state) -> None:
    assert [rnd.number for rnd in imported_state.played_rounds] == [
        rnd.number for rnd in expected_state.played_rounds
    ]
    assert [
        len(rnd.matches) for rnd in imported_state.played_rounds
    ] == [
        len(rnd.matches) for rnd in expected_state.played_rounds
    ]
    assert imported_state.partner_counts == expected_state.partner_counts
    assert imported_state.opponent_counts == expected_state.opponent_counts
    assert imported_state.rest_counts == expected_state.rest_counts
    assert imported_state.player_game_counts == expected_state.player_game_counts
    assert imported_state.known_results == expected_state.known_results
