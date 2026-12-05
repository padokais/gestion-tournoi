from collections import Counter

from config import matchs_par_manche


def test_matches_per_round(tournament):
    player_count = len(tournament.players)
    for rnd in tournament.rounds:
        assert len(rnd.matches) == matchs_par_manche(player_count)


def test_no_player_duplicate_inside_match(tournament):
    for rnd in tournament.rounds:
        for match in rnd.matches:
            ids = list(match.team1.ids()) + list(match.team2.ids())
            assert len(ids) == len(set(ids))


def test_max_opponent_repetition_is_reasonable(tournament):
    opponent_counts = Counter()

    for rnd in tournament.rounds:
        for match in rnd.matches:
            for pair in match.opponent_pairs():
                opponent_counts[pair] += 1

    assert max(opponent_counts.values()) <= 3
