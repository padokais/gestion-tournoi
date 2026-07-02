from config import NB_PLAYERS


def test_number_of_rounds(tournament):
    assert len(tournament.rounds) == NB_PLAYERS - 1


def test_teams_per_round(tournament):
    for rnd in tournament.rounds:
        assert len(rnd.teams) == NB_PLAYERS // 2


def test_each_player_once_per_round(tournament):
    expected = set(range(NB_PLAYERS))

    for rnd in tournament.rounds:
        seen = []

        for team in rnd.teams:
            seen.extend(team.ids())

        assert set(seen) == expected
        assert len(seen) == len(set(seen))