from config import NB_PLAYERS


def test_all_pairs_are_unique(tournament):
    pairs = []

    for rnd in tournament.rounds:
        for team in rnd.teams:
            pairs.append(team.ids())

    expected = NB_PLAYERS * (NB_PLAYERS - 1) // 2

    assert len(pairs) == expected
    assert len(set(pairs)) == expected