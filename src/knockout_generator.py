"""Génération du tableau à élimination directe avec seeding standard."""
from __future__ import annotations

import math
from itertools import count

from knockout_models import KnockoutBracket, KnockoutMatch, KnockoutRound, KnockoutTeam
from pool_models import ScoreConfig

_match_id = count(10_000)   # séparé des IDs pool pour éviter les collisions


def _next_id() -> int:
    return next(_match_id)


# ---------------------------------------------------------------------------
# Noms des tours
# ---------------------------------------------------------------------------

_ROUND_NAMES = {
    1: "Finale",
    2: "Demi-finales",
    4: "Quarts de finale",
    8: "Huitièmes de finale",
    16: "Seizièmes de finale",
}


def _round_name(match_count: int) -> str:
    return _ROUND_NAMES.get(match_count, f"Tour ({match_count} matchs)")


# ---------------------------------------------------------------------------
# Seeding standard : garantit que #1 et #2 ne se rencontrent qu'en finale
# ---------------------------------------------------------------------------

def _bracket_seed_order(size: int) -> list[int]:
    """
    Retourne l'ordre de placement des têtes de série dans le bracket.
    _bracket_seed_order(8) → [0, 7, 3, 4, 2, 5, 1, 6]
    Les positions paires et impaires de chaque paire forment un match :
    (0,7)=seeds(1,8), (3,4)=seeds(4,5), (2,5)=seeds(3,6), (1,6)=seeds(2,7)
    """
    if size == 2:
        return [0, 1]
    half = size // 2
    left = _bracket_seed_order(half)
    right = [size - 1 - p for p in left]
    result: list[int] = []
    for l, r in zip(left, right):
        result.extend([l, r])
    return result


# ---------------------------------------------------------------------------
# Génération du bracket complet
# ---------------------------------------------------------------------------

def generate_bracket(
    teams: list[KnockoutTeam],
    courts: int,
    score_config: ScoreConfig | None = None,
    name: str | None = None,
    date: str | None = None,
    with_third_place: bool = False,
) -> KnockoutBracket:
    """
    Crée un tableau à élimination directe.

    - teams     : équipes dans l'ordre de tête de série (seed 1 = favori)
    - courts    : terrains disponibles
    - with_third_place : ajouter un match pour la 3e place
    """
    n = len(teams)
    if n < 2:
        raise ValueError("Il faut au moins 2 équipes pour un tableau.")

    bracket_size = 2 ** math.ceil(math.log2(n))
    byes = bracket_size - n

    # Placement des équipes selon le seeding standard
    seed_order = _bracket_seed_order(bracket_size)
    slots: list[KnockoutTeam | None] = list(teams) + [None] * byes
    ordered_slots = [slots[i] if i < len(slots) else None for i in seed_order]

    # Tour 1 : paires de slots consécutifs (0,1), (2,3), …
    n_rounds = int(math.log2(bracket_size))
    rounds: list[KnockoutRound] = []

    r1_matches: list[KnockoutMatch] = []
    for i in range(0, bracket_size, 2):
        t1 = ordered_slots[i]
        t2 = ordered_slots[i + 1]
        is_bye = t1 is not None and t2 is None
        r1_matches.append(KnockoutMatch(
            id=_next_id(),
            round_number=1,
            position=i // 2 + 1,
            team1=t1,
            team2=t2,
            is_bye=is_bye,
        ))
    rounds.append(KnockoutRound(number=1, name=_round_name(len(r1_matches)), matches=r1_matches))

    # Tours suivants : slots vides (TBD), remplis au fur et à mesure
    for r in range(2, n_rounds + 1):
        n_matches = bracket_size // (2 ** r)
        matches = [
            KnockoutMatch(id=_next_id(), round_number=r, position=p + 1)
            for p in range(n_matches)
        ]
        rounds.append(KnockoutRound(number=r, name=_round_name(n_matches), matches=matches))

    bracket = KnockoutBracket(
        teams=teams,
        rounds=rounds,
        courts=courts,
        score_config=score_config or ScoreConfig(),
        name=name,
        date=date,
    )

    # Propager les byes du tour 1 immédiatement
    _propagate_winners(bracket, 0)

    # Match pour la 3e place (ajouté après la demi-finale, position 0)
    if with_third_place and len(rounds) >= 2:
        sf_round = rounds[-2]
        if len(sf_round.matches) == 2:
            final_round = rounds[-1]
            final_round.matches.append(KnockoutMatch(
                id=_next_id(),
                round_number=final_round.number,
                position=0,  # convention petite finale
            ))

    return bracket


def _propagate_winners(bracket: KnockoutBracket, round_index: int) -> None:
    """Place les vainqueurs du tour `round_index` dans le tour suivant."""
    if round_index + 1 >= len(bracket.rounds):
        return
    rnd = bracket.rounds[round_index]
    next_rnd = bracket.rounds[round_index + 1]

    for match in rnd.matches:
        winner = match.winner
        if winner is None:
            continue
        # Le match à alimenter dans le tour suivant
        next_match_idx = (match.position - 1) // 2
        if next_match_idx >= len(next_rnd.matches):
            continue
        next_match = next_rnd.matches[next_match_idx]
        if match.position % 2 == 1:   # position impaire → team1
            next_match.team1 = winner
        else:                           # position paire → team2
            next_match.team2 = winner
