"""Niveau estimé des joueurs sans niveau saisi, d'après leurs résultats."""

import random

from level_estimate import estimate_levels


def test_known_players_never_move():
    levels = {1: 3, 2: 3, 3: 1, 4: 1}
    # Les confirmés perdent tout : leurs niveaux saisis restent pourtant les mêmes.
    matches = [((1, 2), (3, 4), 2)] * 10
    assert estimate_levels(levels, set(), matches) == levels


def test_unknown_player_starts_intermediate():
    levels = {1: 2, 2: 2, 3: 2, 4: 2}
    assert estimate_levels(levels, {1}, []) == levels


def test_winning_against_stronger_opponents_raises_the_level():
    # Inconnu (1) avec un débutant, gagne contre deux intermédiaires : il est fort.
    levels = {1: 2, 2: 1, 3: 2, 4: 2, 5: 1, 6: 3, 7: 3}
    matches = [((1, 2), (3, 4), 1), ((1, 5), (3, 4), 1), ((1, 2), (6, 4), 1)]
    assert estimate_levels(levels, {1}, matches)[1] == 3


def test_losing_with_strong_partners_lowers_the_level():
    levels = {1: 2, 2: 3, 3: 2, 4: 2, 5: 3}
    matches = [((1, 2), (3, 4), 2), ((1, 5), (3, 4), 2), ((3, 4), (1, 2), 1)]
    assert estimate_levels(levels, {1}, matches)[1] == 1


def test_one_lucky_win_is_not_enough():
    levels = {1: 2, 2: 2, 3: 2, 4: 2}
    assert estimate_levels(levels, {1}, [((1, 2), (3, 4), 1)])[1] == 2


def test_true_levels_are_found_among_known_players():
    # 10 inconnus parmi 24 joueurs, environ 25 matchs chacun ; les résultats
    # suivent les vrais niveaux (1 niveau d'écart : 83 %).
    rng = random.Random(3)
    true = {player_id: player_id % 3 + 1 for player_id in range(24)}
    unknown = set(range(0, 24, 3)) | {1, 5}
    known = {player_id: (2 if player_id in unknown else level) for player_id, level in true.items()}
    win_rate = {0: 0.5, 1: 0.83, 2: 0.93}
    matches = []
    for _ in range(300):
        a, b, c, d = rng.sample(range(24), 4)
        gap = true[a] + true[b] - true[c] - true[d]
        favourite = 1 if gap >= 0 else 2
        winner = favourite if rng.random() < win_rate.get(abs(gap), 0.97) else 3 - favourite
        matches.append(((a, b), (c, d), winner))
    found = estimate_levels(known, unknown, matches)
    assert sum(found[player_id] == true[player_id] for player_id in unknown) >= len(unknown) - 2
    assert all(found[player_id] == level for player_id, level in known.items() if player_id not in unknown)
