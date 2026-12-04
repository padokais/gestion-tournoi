def test_all_pairs_are_unique(tournament):
    pairs = []

    for rnd in tournament.rounds:
        for team in rnd.teams:
            pairs.append(team.ids())

    player_count = len(tournament.players)
    expected = player_count * (player_count - 1) // 2

    assert len(pairs) == expected
    assert len(set(pairs)) == expected