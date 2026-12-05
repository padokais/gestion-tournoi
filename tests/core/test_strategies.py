import pytest

from dynamic_tournament import TournamentState
from models import Player
from strategies import BadmintonStrategy, JeuxInsolitesStrategy, get_strategy


def test_jeux_insolites_mode_uses_current_generator(monkeypatch):
    players = [Player(id=index, name=f"Joueur {index + 1}") for index in range(8)]
    expected_tournament = object()
    received_arguments = {}

    class FakePlanningGenerator:
        def __init__(self, generated_players, round_count=None, absences=None):
            received_arguments.update(
                players=generated_players,
                round_count=round_count,
                absences=absences,
            )

        def generate_tournament(self):
            return expected_tournament

    monkeypatch.setattr(
        "strategies.jeux_insolites.PlanningGenerator",
        FakePlanningGenerator,
    )

    strategy = get_strategy("jeux_insolites")
    tournament = strategy.generate_tournament(
        players,
        round_count=5,
        absences=[{"joueur": "Joueur 1", "manches": [2]}],
    )

    assert isinstance(strategy, JeuxInsolitesStrategy)
    assert tournament is expected_tournament
    assert received_arguments == {
        "players": players,
        "round_count": 5,
        "absences": [{"joueur": "Joueur 1", "manches": [2]}],
    }


def test_unknown_mode_raises_explicit_error():
    with pytest.raises(ValueError, match='Le mode de tournoi "inconnu" est inconnu'):
        get_strategy("inconnu")


@pytest.mark.parametrize(
    ("player_count", "court_count", "expected_matches", "expected_rests"),
    [
        (8, 2, 2, 0),
        (12, 3, 3, 0),
        (20, 5, 5, 0),
        (30, 5, 5, 10),
    ],
)
def test_badminton_generates_one_round(
    player_count,
    court_count,
    expected_matches,
    expected_rests,
):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(player_count)
    ]
    strategy = get_strategy("badminton")
    tournament = strategy.generate_tournament(players, courts=court_count)

    assert isinstance(strategy, BadmintonStrategy)
    assert tournament.mode == "badminton"
    assert len(tournament.rounds) == 1

    first_round = tournament.rounds[0]
    assert len(first_round.matches) == expected_matches
    assert len(first_round.teams) == expected_matches * 2
    assert len(first_round.resting_players) == expected_rests
    assert [match.court for match in first_round.matches] == list(
        range(1, expected_matches + 1)
    )

    active_ids = [
        player.id
        for match in first_round.matches
        for team in (match.team1, match.team2)
        for player in team.players()
    ]
    resting_ids = [player.id for player in first_round.resting_players]
    partner_pairs = [team.ids() for team in first_round.teams]

    assert len(active_ids) == len(set(active_ids))
    assert set(active_ids).isdisjoint(resting_ids)
    assert set(active_ids) | set(resting_ids) == {
        player.id for player in players
    }
    assert len(partner_pairs) == len(set(partner_pairs))


def test_badminton_limits_matches_to_available_players():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(10)
    ]

    tournament = get_strategy("badminton").generate_tournament(
        players,
        courts=5,
    )

    assert len(tournament.rounds[0].matches) == 2
    assert len(tournament.rounds[0].resting_players) == 2


def test_badminton_absences_reduce_matches_and_separate_absents():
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
    round_one = tournament.rounds[0]

    assert len(round_one.matches) == 2
    assert len(round_one.teams) == 4
    assert len(round_one.resting_players) == 3
    assert len(round_one.absent_players) == 2


def test_badminton_many_absences_can_leave_no_planned_rests():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]

    tournament = get_strategy("badminton").generate_tournament(
        players,
        courts=5,
        absences=[
            {"joueur": f"Joueur {index + 1}", "manches": [1]}
            for index in range(5)
        ],
    )
    round_one = tournament.rounds[0]

    assert len(round_one.matches) == 2
    assert len(round_one.resting_players) == 0
    assert len(round_one.absent_players) == 5


def test_badminton_absences_allow_one_match_with_four_available_players():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]

    tournament = get_strategy("badminton").generate_tournament(
        players,
        courts=5,
        absences=[
            {"joueur": f"Joueur {index + 1}", "manches": [1]}
            for index in range(9)
        ],
    )

    assert len(tournament.rounds[0].matches) == 1
    assert len(tournament.rounds[0].resting_players) == 0
    assert len(tournament.rounds[0].absent_players) == 9


def test_badminton_absences_raise_with_less_than_four_available_players():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]

    with pytest.raises(
        ValueError,
        match="La manche 1 ne peut pas être organisée : seulement 3 joueurs sont disponibles",
    ):
        get_strategy("badminton").generate_tournament(
            players,
            courts=5,
            absences=[
                {"joueur": f"Joueur {index + 1}", "manches": [1]}
                for index in range(10)
            ],
        )


def test_badminton_next_round_prioritizes_players_who_rested():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(30)
    ]
    strategy = get_strategy("badminton")
    tournament = strategy.generate_tournament(players, courts=5)
    for match in tournament.rounds[0].matches:
        match.winner = 1
    state = TournamentState.from_tournament(tournament)

    next_round = strategy.generate_next_round(tournament, state)
    active_ids = {
        player.id
        for match in next_round.matches
        for team in (match.team1, match.team2)
        for player in team.players()
    }

    assert {player.id for player in tournament.rounds[0].resting_players} <= active_ids
    assert len(next_round.matches) == 5
    assert next_round.number == 2


def test_badminton_next_round_avoids_pairing_previous_winners():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(30)
    ]
    strategy = get_strategy("badminton")
    tournament = strategy.generate_tournament(players, courts=5)
    for match in tournament.rounds[0].matches:
        match.winner = 1
    state = TournamentState.from_tournament(tournament)
    previous_winner_ids = {
        player.id
        for match in tournament.rounds[0].matches
        for player in match.team1.players()
    }
    previous_partner_pairs = {
        team.ids() for team in tournament.rounds[0].teams
    }

    next_round = strategy.generate_next_round(tournament, state)

    assert all(
        not (
            team.player1.id in previous_winner_ids
            and team.player2.id in previous_winner_ids
        )
        for team in next_round.teams
    )
    assert previous_partner_pairs.isdisjoint(
        team.ids() for team in next_round.teams
    )
