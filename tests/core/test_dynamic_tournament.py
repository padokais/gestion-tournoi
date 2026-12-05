from collections import Counter

from dynamic_tournament import (
    count_adversaries,
    count_games,
    count_known_results,
    count_partners,
    count_rests,
    generate_remaining_rounds,
    state_from_tournament,
)
from game_allocator import GameAllocator
from models import Match, Player, Round, Team, Tournament
from planning_generator import PlanningGenerator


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


def test_generate_remaining_rounds_after_three_played_rounds():
    tournament = _generated_tournament(round_count=11)
    played_rounds = tournament.rounds[:3]
    state = state_from_tournament(Tournament(tournament.players, played_rounds))

    remaining_rounds = generate_remaining_rounds(tournament, state)

    assert [rnd.number for rnd in remaining_rounds] == list(range(4, 12))
    assert len(remaining_rounds) == 8
    assert tournament.rounds[:3] == played_rounds
    assert all(rnd.matches for rnd in remaining_rounds)
    assert all(match.game for rnd in remaining_rounds for match in rnd.matches)
    assert remaining_rounds[0] is not tournament.rounds[3]


def test_generate_remaining_rounds_after_five_played_rounds():
    tournament = _generated_tournament(round_count=11)
    played_rounds = tournament.rounds[:5]
    state = state_from_tournament(Tournament(tournament.players, played_rounds))

    remaining_rounds = generate_remaining_rounds(tournament, state)

    assert [rnd.number for rnd in remaining_rounds] == list(range(6, 12))
    assert len(remaining_rounds) == 6
    assert all(len(rnd.matches) == 3 for rnd in remaining_rounds)


def test_generate_remaining_rounds_with_added_absence():
    tournament = _generated_tournament(round_count=11)
    played_rounds = tournament.rounds[:3]
    state = state_from_tournament(Tournament(tournament.players, played_rounds))
    absent_player = tournament.players[0]

    remaining_rounds = generate_remaining_rounds(
        tournament,
        state,
        absences=[{"joueur": absent_player.name, "manches": [4]}],
    )

    round_four = remaining_rounds[0]
    active_ids = {
        player.id
        for match in round_four.matches
        for team in (match.team1, match.team2)
        for player in team.players()
    }
    resting_ids = {player.id for player in round_four.resting_players}
    absent_ids = {player.id for player in round_four.absent_players}

    assert absent_player.id not in active_ids
    assert absent_player.id not in resting_ids
    assert absent_player.id in absent_ids


def test_generate_remaining_rounds_with_removed_player():
    tournament = _generated_tournament(round_count=11)
    played_rounds = tournament.rounds[:3]
    state = state_from_tournament(Tournament(tournament.players, played_rounds))
    remaining_players = tournament.players[:-1]
    removed_player = tournament.players[-1]

    remaining_rounds = generate_remaining_rounds(
        tournament,
        state,
        players=remaining_players,
    )

    assert len(remaining_rounds) == 8
    assert all(len(rnd.matches) == 2 for rnd in remaining_rounds)
    assert all(len(rnd.resting_players) == 3 for rnd in remaining_rounds)
    for rnd in remaining_rounds:
        round_player_ids = {
            player.id
            for match in rnd.matches
            for team in (match.team1, match.team2)
            for player in team.players()
        }
        round_player_ids.update(player.id for player in rnd.resting_players)
        assert removed_player.id not in round_player_ids


def _generated_tournament(round_count: int) -> Tournament:
    players = [Player(id=index, name=f"Joueur {index + 1}") for index in range(12)]
    games = ["Cornhole", "Kubb", "Mölkky"]
    game_match_counts = {
        "Cornhole": 11,
        "Kubb": 11,
        "Mölkky": 11,
    }

    return PlanningGenerator(
        players,
        round_count=round_count,
        game_allocator=GameAllocator(
            games=games,
            game_match_counts=game_match_counts,
        ),
    ).generate_tournament()
