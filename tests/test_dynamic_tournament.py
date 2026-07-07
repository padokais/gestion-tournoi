from collections import Counter

from dynamic_tournament import (
    count_adversaries,
    count_games,
    count_known_results,
    count_partners,
    count_rests,
    state_from_tournament,
)
from models import Match, Player, Round, Team, Tournament


def _sample_tournament() -> Tournament:
    players = [Player(id=index, name=f"Joueur {index + 1}") for index in range(5)]

    team_01 = Team(players[0], players[1])
    team_23 = Team(players[2], players[3])
    team_02 = Team(players[0], players[2])
    team_14 = Team(players[1], players[4])

    return Tournament(
        players=players,
        rounds=[
            Round(
                number=1,
                teams=[team_01, team_23],
                matches=[Match(team_01, team_23, game="Kubb", winner=1)],
                resting_players=[players[4]],
            ),
            Round(
                number=2,
                teams=[team_02, team_14],
                matches=[Match(team_02, team_14, game="Cornhole", winner=2)],
                resting_players=[players[3]],
            ),
        ],
    )


def test_count_partners_from_existing_tournament():
    counts = count_partners(_sample_tournament())

    assert counts[(0, 1)] == 1
    assert counts[(2, 3)] == 1
    assert counts[(0, 2)] == 1
    assert counts[(1, 4)] == 1
    assert counts[(0, 4)] == 0


def test_count_adversaries_from_existing_tournament():
    counts = count_adversaries(_sample_tournament())

    assert counts[(0, 2)] == 1
    assert counts[(0, 3)] == 1
    assert counts[(1, 2)] == 2
    assert counts[(1, 3)] == 1
    assert counts[(0, 1)] == 1
    assert counts[(2, 4)] == 1
    assert counts[(3, 4)] == 0


def test_count_rests_from_existing_tournament():
    counts = count_rests(_sample_tournament())

    assert counts[3] == 1
    assert counts[4] == 1
    assert counts[0] == 0


def test_count_games_by_player_from_existing_tournament():
    counts = count_games(_sample_tournament())

    assert counts[0] == Counter({"Kubb": 1, "Cornhole": 1})
    assert counts[1] == Counter({"Kubb": 1, "Cornhole": 1})
    assert counts[2] == Counter({"Kubb": 1, "Cornhole": 1})
    assert counts[3] == Counter({"Kubb": 1})
    assert counts[4] == Counter({"Cornhole": 1})


def test_count_games_ignores_matches_without_game():
    players = [Player(id=index, name=f"Joueur {index + 1}") for index in range(4)]
    team_01 = Team(players[0], players[1])
    team_23 = Team(players[2], players[3])
    tournament = Tournament(
        players=players,
        rounds=[
            Round(
                number=1,
                teams=[team_01, team_23],
                matches=[Match(team_01, team_23)],
            )
        ],
    )

    assert count_games(tournament) == {player.id: Counter() for player in players}


def test_count_known_results_from_existing_tournament():
    results = count_known_results(_sample_tournament())

    assert results == {
        (1, 1): 1,
        (2, 1): 2,
    }


def test_build_state_from_existing_tournament():
    tournament = _sample_tournament()

    state = state_from_tournament(tournament)

    assert state.played_rounds == tournament.rounds
    assert state.known_results == count_known_results(tournament)
    assert state.partner_counts == count_partners(tournament)
    assert state.opponent_counts == count_adversaries(tournament)
    assert state.rest_counts == count_rests(tournament)
    assert state.player_game_counts == count_games(tournament)
