from dataclasses import dataclass
from math import ceil, gcd


MINIMAL_DURATION = "duree_minimale"
MAXIMUM_PLAY_TIME = "temps_de_jeu_maximal"


@dataclass(frozen=True)
class BadmintonRoundPlan:
    strategy: str
    player_count: int
    court_count: int
    round_count: int
    matches_per_player: int
    rests_per_player: int
    total_matches: int
    unused_court_slots: int
    matches_by_round: list[int]


def badminton_round_plan(
    player_count: int,
    court_count: int,
    strategy: str,
) -> BadmintonRoundPlan:
    if player_count < 1:
        raise ValueError("Le nombre de joueurs doit être strictement positif.")
    if court_count < 1:
        raise ValueError("Le nombre de terrains doit être strictement positif.")

    max_matches = _max_matches_per_round(player_count, court_count)
    if max_matches < 1:
        raise ValueError("Il faut au moins 4 joueurs disponibles pour créer un match.")

    if strategy == MINIMAL_DURATION:
        round_count, matches_per_player = _minimal_duration_plan(
            player_count,
            max_matches,
        )
    elif strategy == MAXIMUM_PLAY_TIME:
        round_count, matches_per_player = _maximum_play_time_plan(
            player_count,
            max_matches,
        )
    else:
        raise ValueError(f'Stratégie automatique inconnue : "{strategy}".')

    total_matches = player_count * matches_per_player // 4
    matches_by_round = _distribute_matches(total_matches, round_count, max_matches)
    return BadmintonRoundPlan(
        strategy=strategy,
        player_count=player_count,
        court_count=court_count,
        round_count=round_count,
        matches_per_player=matches_per_player,
        rests_per_player=round_count - matches_per_player,
        total_matches=total_matches,
        unused_court_slots=sum(court_count - match_count for match_count in matches_by_round),
        matches_by_round=matches_by_round,
    )


def manual_badminton_round_plan(
    player_count: int,
    court_count: int,
    round_count: int,
) -> BadmintonRoundPlan:
    if round_count < 1:
        raise ValueError("Le nombre de manches doit être au moins 1.")

    max_matches = _max_matches_per_round(player_count, court_count)
    total_matches = round_count * max_matches
    active_slots = total_matches * 4
    matches_per_player = active_slots // player_count
    rests_per_player = max(0, round_count - matches_per_player)
    matches_by_round = [max_matches for _ in range(round_count)]

    return BadmintonRoundPlan(
        strategy="manuel",
        player_count=player_count,
        court_count=court_count,
        round_count=round_count,
        matches_per_player=matches_per_player,
        rests_per_player=rests_per_player,
        total_matches=total_matches,
        unused_court_slots=sum(court_count - match_count for match_count in matches_by_round),
        matches_by_round=matches_by_round,
    )


def _minimal_duration_plan(player_count: int, max_matches: int) -> tuple[int, int]:
    matches_per_player = _smallest_equal_match_count(player_count)
    total_matches = player_count * matches_per_player // 4
    round_count = ceil(total_matches / max_matches)

    capacity = round_count * max_matches
    while (player_count * (matches_per_player + 1)) // 4 <= capacity:
        if player_count * (matches_per_player + 1) % 4 == 0:
            matches_per_player += 1
        else:
            break

    return round_count, matches_per_player


def _maximum_play_time_plan(player_count: int, max_matches: int) -> tuple[int, int]:
    active_player_count = max_matches * 4
    resting_player_count = player_count - active_player_count

    if resting_player_count == 0:
        return 1, 1

    round_count = player_count // gcd(player_count, resting_player_count)
    matches_per_player = round_count * active_player_count // player_count
    return round_count, matches_per_player


def _smallest_equal_match_count(player_count: int) -> int:
    match_count = 1
    while player_count * match_count % 4 != 0:
        match_count += 1
    return match_count


def _max_matches_per_round(player_count: int, court_count: int) -> int:
    return min(court_count, player_count // 4)


def _distribute_matches(
    total_matches: int,
    round_count: int,
    max_matches: int,
) -> list[int]:
    matches_by_round = []
    remaining_matches = total_matches

    for remaining_rounds in range(round_count, 0, -1):
        match_count = min(max_matches, remaining_matches - (remaining_rounds - 1))
        matches_by_round.append(match_count)
        remaining_matches -= match_count

    return matches_by_round
