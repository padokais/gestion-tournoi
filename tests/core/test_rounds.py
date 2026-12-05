from collections import Counter

import pytest

from config import (
    joueurs_actifs_par_manche,
    joueurs_au_repos_par_manche,
    manches_par_tournoi,
    matchs_par_manche,
)
from models import Player
from planning_generator import PlanningGenerator


def test_number_of_rounds(tournament):
    player_count = len(tournament.players)
    assert len(tournament.rounds) == manches_par_tournoi(player_count)


def test_teams_per_round(tournament):
    player_count = len(tournament.players)
    for rnd in tournament.rounds:
        assert len(rnd.teams) == matchs_par_manche(player_count) * 2


def test_each_player_once_per_round(tournament):
    player_count = len(tournament.players)
    expected = set(range(player_count))

    for rnd in tournament.rounds:
        seen = []

        for team in rnd.teams:
            seen.extend(team.ids())

        resting_ids = [player.id for player in rnd.resting_players]

        assert set(seen) | set(resting_ids) == expected
        assert set(seen).isdisjoint(resting_ids)
        assert len(seen) == len(set(seen))
        assert len(resting_ids) == len(set(resting_ids))


@pytest.mark.parametrize("player_count", [8, 10, 11, 12, 14, 16])
def test_2v2_rounds_with_resting_players(player_count):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(player_count)
    ]
    tournament = PlanningGenerator(players).generate_rounds()
    expected_player_ids = set(range(player_count))
    rest_counter = Counter()
    pair_counter = Counter()

    assert len(tournament.rounds) == manches_par_tournoi(player_count)

    for rnd in tournament.rounds:
        active_ids = [
            player_id
            for team in rnd.teams
            for player_id in team.ids()
        ]
        resting_ids = [player.id for player in rnd.resting_players]

        assert len(rnd.teams) == matchs_par_manche(player_count) * 2
        assert len(active_ids) == joueurs_actifs_par_manche(player_count)
        assert len(resting_ids) == joueurs_au_repos_par_manche(player_count)
        assert len(active_ids) == len(set(active_ids))
        assert len(resting_ids) == len(set(resting_ids))
        assert set(active_ids).isdisjoint(resting_ids)
        assert set(active_ids) | set(resting_ids) == expected_player_ids

        rest_counter.update(resting_ids)
        pair_counter.update(team.ids() for team in rnd.teams)

    rest_counts = [rest_counter[player_id] for player_id in expected_player_ids]
    assert max(rest_counts) - min(rest_counts) <= 1
    assert all(count == 1 for count in pair_counter.values())


def test_limited_round_count_generates_exact_number_of_rounds():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(12)
    ]

    tournament = PlanningGenerator(players, round_count=5).generate_rounds()

    assert len(tournament.rounds) == 5


def test_limited_odd_player_rounds_keep_resting_players_balanced():
    player_count = 11
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(player_count)
    ]
    tournament = PlanningGenerator(players, round_count=5).generate_rounds()
    rest_counter = Counter(
        player.id
        for rnd in tournament.rounds
        for player in rnd.resting_players
    )

    assert len(tournament.rounds) == 5
    assert all(len(rnd.matches) == 0 for rnd in tournament.rounds)

    for rnd in tournament.rounds:
        active_ids = [
            player_id
            for team in rnd.teams
            for player_id in team.ids()
        ]
        resting_ids = [player.id for player in rnd.resting_players]

        assert len(active_ids) == joueurs_actifs_par_manche(player_count)
        assert len(resting_ids) == joueurs_au_repos_par_manche(player_count)
        assert set(active_ids).isdisjoint(resting_ids)
        assert set(active_ids) | set(resting_ids) == set(range(player_count))

    rest_counts = [rest_counter[player_id] for player_id in range(player_count)]
    assert max(rest_counts) - min(rest_counts) <= 1


def test_forced_absence_puts_player_at_rest_in_round_one():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(11)
    ]
    tournament = PlanningGenerator(
        players,
        absences=[{"joueur": "Joueur 1", "manches": [1]}],
    ).generate_rounds()
    round_one = tournament.rounds[0]
    active_ids = {
        player_id
        for team in round_one.teams
        for player_id in team.ids()
    }
    resting_ids = {player.id for player in round_one.resting_players}
    absent_ids = {player.id for player in round_one.absent_players}

    assert 0 not in active_ids
    assert 0 not in resting_ids
    assert 0 in absent_ids
    assert len(active_ids) == joueurs_actifs_par_manche(11)
    assert len(resting_ids) == 2


def test_multiple_forced_absences_for_one_player_are_respected():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(11)
    ]
    tournament = PlanningGenerator(
        players,
        absences=[{"joueur": "Joueur 1", "manches": [1, 2, 3]}],
    ).generate_rounds()

    for round_index in [0, 1, 2]:
        active_ids = {
            player_id
            for team in tournament.rounds[round_index].teams
            for player_id in team.ids()
        }
        resting_ids = {player.id for player in tournament.rounds[round_index].resting_players}
        absent_ids = {player.id for player in tournament.rounds[round_index].absent_players}

        assert 0 not in active_ids
        assert 0 not in resting_ids
        assert 0 in absent_ids


def test_resting_players_stay_balanced_with_forced_absences():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(11)
    ]
    tournament = PlanningGenerator(
        players,
        absences=[
            {"joueur": "Joueur 1", "manches": [1]},
            {"joueur": "Joueur 2", "manches": [2]},
            {"joueur": "Joueur 3", "manches": [3]},
        ],
    ).generate_rounds()
    rest_counter = Counter(
        player.id
        for rnd in tournament.rounds
        for player in rnd.resting_players
    )
    rest_counts = [rest_counter[player_id] for player_id in range(11)]

    assert max(rest_counts) - min(rest_counts) <= 1


def test_forced_absences_allow_dynamic_match_count():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(11)
    ]
    tournament = PlanningGenerator(
        players,
        absences=[
            {"joueur": "Joueur 1", "manches": [1]},
            {"joueur": "Joueur 2", "manches": [1]},
            {"joueur": "Joueur 3", "manches": [1]},
        ],
    ).generate_rounds()
    round_one = tournament.rounds[0]

    assert len(round_one.teams) == 4
    assert len(round_one.resting_players) == 0
    assert len(round_one.absent_players) == 3

def test_forced_absences_raise_when_less_than_four_players_available():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(8)
    ]
    generator = PlanningGenerator(
        players,
        absences=[
            {"joueur": f"Joueur {index + 1}", "manches": [1]}
            for index in range(5)
        ],
    )

    with pytest.raises(
        ValueError,
        match="La manche 1 ne peut pas être organisée : seulement 3 joueurs sont disponibles",
    ):
        generator.generate_rounds()


def test_dynamic_absences_for_13_players_reduce_match_count_and_separate_absents():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]
    tournament = PlanningGenerator(
        players,
        absences=[
            {"joueur": "Joueur 1", "manches": [1]},
            {"joueur": "Joueur 2", "manches": [1]},
        ],
    ).generate_rounds()
    round_one = tournament.rounds[0]

    assert len(round_one.teams) == 4
    assert len(round_one.resting_players) == 3
    assert len(round_one.absent_players) == 2
    assert {
        player.id
        for team in round_one.teams
        for player in team.players()
    }.isdisjoint({0, 1})


def test_dynamic_absences_allow_variable_match_count_between_rounds():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]
    tournament = PlanningGenerator(
        players,
        round_count=2,
        absences=[
            {"joueur": f"Joueur {index + 1}", "manches": [1]}
            for index in range(5)
        ],
    ).generate_rounds()

    assert [len(rnd.teams) // 2 for rnd in tournament.rounds] == [2, 3]
    assert len(tournament.rounds[0].absent_players) == 5
    assert len(tournament.rounds[0].resting_players) == 0
    assert len(tournament.rounds[1].absent_players) == 0
    assert len(tournament.rounds[1].resting_players) == 1


def test_dynamic_absences_do_not_count_as_balanced_rests():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(13)
    ]
    tournament = PlanningGenerator(
        players,
        round_count=2,
        absences=[
            {"joueur": "Joueur 1", "manches": [1]},
            {"joueur": "Joueur 2", "manches": [1]},
        ],
    ).generate_rounds()
    round_one_resting_ids = {player.id for player in tournament.rounds[0].resting_players}
    round_one_absent_ids = {player.id for player in tournament.rounds[0].absent_players}

    assert round_one_absent_ids == {0, 1}
    assert round_one_resting_ids.isdisjoint(round_one_absent_ids)
