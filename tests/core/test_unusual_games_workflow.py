from openpyxl import load_workbook

from excel_import import full_tournament_from_excel, tournament_from_excel
from game_allocator import GameAllocator
from models import Player
from planning_generator import PlanningGenerator
from unusual_games_ranking import UNUSUAL_GAMES_RANKING_HEADERS
from unusual_games_workflow import (
    export_tournament_with_results,
    ranking_rows,
    validate_current_round,
)


def _tournament(round_count=2):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(8)
    ]
    games = ["Kubb", "Cornhole"]
    return PlanningGenerator(
        players,
        round_count=round_count,
        game_allocator=GameAllocator(
            games,
            {
                "Kubb": round_count,
                "Cornhole": round_count,
            },
        ),
    ).generate_tournament()


def test_unusual_games_workflow_validates_round_and_updates_ranking():
    tournament = _tournament()

    state = validate_current_round(tournament, 0, [1, 2])
    ranking = ranking_rows(tournament, 1)

    assert len(state.played_rounds) == 1
    assert state.known_results == {(1, 1): 1, (1, 2): 2}
    assert sum(row["Matchs joués"] for row in ranking) == 8
    assert sum(row["Victoires"] for row in ranking) == 4
    assert sum(row["Défaites"] for row in ranking) == 4
    assert sum(row["Points"] for row in ranking) == 4


def test_unusual_games_workflow_keeps_validated_round_locked_when_next_round_is_played():
    tournament = _tournament()

    validate_current_round(tournament, 0, [1, 2])
    first_round_winners = [
        match.winner
        for match in tournament.rounds[0].matches
    ]
    validate_current_round(tournament, 1, [2, 1])

    assert [match.winner for match in tournament.rounds[0].matches] == first_round_winners
    assert [match.winner for match in tournament.rounds[1].matches] == [2, 1]


def test_unusual_games_export_contains_results_and_python_ranking(tmp_path):
    tournament = _tournament()
    validate_current_round(tournament, 0, [1, 2])
    expected_rows = ranking_rows(tournament, 1)

    output_path = export_tournament_with_results(
        tournament,
        tmp_path / "jeux-insolites.xlsx",
    )
    workbook = load_workbook(output_path, data_only=False)
    tournament_sheet = workbook["Tournoi"]
    ranking_sheet = workbook["Classement"]

    assert tournament_sheet["G2"].value == "Equipe A"
    assert tournament_sheet["G3"].value == "Equipe B"
    assert [cell.value for cell in ranking_sheet[1]] == UNUSUAL_GAMES_RANKING_HEADERS
    exported_rows = [
        {
            header: ranking_sheet.cell(row=row_index, column=column_index).value
            for column_index, header in enumerate(UNUSUAL_GAMES_RANKING_HEADERS, start=1)
        }
        for row_index in range(2, ranking_sheet.max_row + 1)
    ]
    assert exported_rows == expected_rows


def test_unusual_games_resume_from_excel_starts_after_first_incomplete_round(tmp_path):
    tournament = _tournament(round_count=3)
    validate_current_round(tournament, 0, [1, 2])
    output_path = export_tournament_with_results(
        tournament,
        tmp_path / "jeux-insolites.xlsx",
    )

    played_tournament = tournament_from_excel(output_path)
    full_tournament = full_tournament_from_excel(output_path)

    assert len(played_tournament.rounds) == 1
    assert len(full_tournament.rounds) == 3
    assert [match.winner for match in played_tournament.rounds[0].matches] == [1, 2]
    assert all(
        match.winner is None
        for rnd in full_tournament.rounds[1:]
        for match in rnd.matches
    )


def _tournament_with(player_count: int, round_count: int):
    from config import game_match_counts_for

    players = [Player(id=index, name=f"Joueur {index + 1}") for index in range(player_count)]
    games = ["Kubb", "Cornhole", "Mölkky"]
    return PlanningGenerator(
        players,
        round_count=round_count,
        game_allocator=GameAllocator(games, game_match_counts_for(player_count, games, round_count)),
    ).generate_tournament()


def test_paused_players_leave_the_remaining_rounds_and_can_come_back():
    from unusual_games_workflow import paused_players, replan_with_paused_players

    tournament = _tournament_with(13, 5)
    validate_current_round(tournament, 0, [1] * len(tournament.rounds[0].matches))
    first_round = [(m.team1.ids(), m.team2.ids()) for m in tournament.rounds[0].matches]

    replan_with_paused_players(tournament, 1, ["Joueur 3", "Joueur 7"])

    assert [(m.team1.ids(), m.team2.ids()) for m in tournament.rounds[0].matches] == first_round
    assert len(tournament.rounds) == 5
    for rnd in tournament.rounds[1:]:
        playing = {p.name for m in rnd.matches for team in (m.team1, m.team2) for p in (team.player1, team.player2)}
        assert not playing & {"Joueur 3", "Joueur 7"}
        assert all(m.game for m in rnd.matches)
        assert len(rnd.matches) == 2  # 11 présents : 2 matchs, 3 au repos
    assert paused_players(tournament, 1) == ["Joueur 3", "Joueur 7"]

    replan_with_paused_players(tournament, 1, [])
    assert paused_players(tournament, 1) == []
    assert len(tournament.rounds[1].matches) == 3
    assert tournament.absences == []


def test_pausing_too_many_players_is_refused():
    import pytest
    from unusual_games_workflow import replan_with_paused_players

    tournament = _tournament_with(8, 2)
    with pytest.raises(ValueError, match="au moins 4"):
        replan_with_paused_players(tournament, 0, [f"Joueur {i}" for i in range(1, 6)])
