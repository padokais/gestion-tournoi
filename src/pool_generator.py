"""
Génération des poules, planification des matchs et construction de la phase 2.

Algorithmes :
- Round-robin : chaque équipe rencontre toutes les autres une fois.
- Scheduling : file d'attente par temps d'attente → le terrain libre va au match
  dont les deux équipes attendent depuis le plus longtemps.
- Phase 2 : les N meilleures équipes de chaque poule sont regroupées, avec
  cross-seeding pour éviter les rematches de la phase 1.
"""
from __future__ import annotations

import random
from itertools import count

from pool_models import FixedTeam, Pool, PoolMatch, PoolPhase, PoolTournament


_match_id = count(1)


def _next_id() -> int:
    return next(_match_id)


# ---------------------------------------------------------------------------
# Round-robin
# ---------------------------------------------------------------------------

def generate_pool_matches(pool: Pool) -> list[PoolMatch]:
    """Génère tous les matchs d'un round-robin complet pour une poule."""
    matches = []
    teams = pool.teams
    for i in range(len(teams)):
        for j in range(i + 1, len(teams)):
            matches.append(PoolMatch(id=_next_id(), team1=teams[i], team2=teams[j]))
    return matches


# ---------------------------------------------------------------------------
# Scheduling multi-terrains par file d'attente
# ---------------------------------------------------------------------------

def schedule_phase(phase: PoolPhase, courts: int) -> list[list[PoolMatch]]:
    """
    Répartit tous les matchs de la phase sur les terrains disponibles.

    Retourne une liste de «rounds» (chaque round = matchs joués en parallèle).
    Contrainte : une équipe ne joue qu'une fois par round.
    Priorité    : parmi les matchs jouables, ceux dont les équipes attendent
                  depuis le plus de rounds passent en premier.
    """
    all_matches: list[PoolMatch] = [
        m for pool in phase.pools for m in pool.matches
    ]
    pending = list(all_matches)
    rounds: list[list[PoolMatch]] = []
    # Nombre de rounds d'attente par équipe depuis son dernier match
    wait: dict[int, int] = {team.id: 0 for pool in phase.pools for team in pool.teams}

    while pending:
        busy: set[int] = set()
        round_matches: list[PoolMatch] = []

        # Priorité : somme des temps d'attente des deux équipes (décroissant)
        candidates = sorted(
            pending,
            key=lambda m: -(wait[m.team1.id] + wait[m.team2.id]),
        )

        for match in candidates:
            if len(round_matches) >= courts:
                break
            if match.team1.id in busy or match.team2.id in busy:
                continue
            round_matches.append(match)
            busy.add(match.team1.id)
            busy.add(match.team2.id)

        round_number = len(rounds) + 1
        for match in round_matches:
            pending.remove(match)
            match.court = round_matches.index(match) + 1
            match.round_number = round_number

        # Mise à jour des temps d'attente
        for team_id in wait:
            if team_id in busy:
                wait[team_id] = 0
            else:
                wait[team_id] += 1

        rounds.append(round_matches)

    return rounds


# ---------------------------------------------------------------------------
# Répartition des équipes en poules
# ---------------------------------------------------------------------------

def assign_teams_to_pools(
    teams: list[FixedTeam],
    pool_count: int,
) -> list[Pool]:
    """
    Répartit les équipes aléatoirement dans pool_count poules de taille équilibrée.
    Les poules sont nommées A, B, C…
    """
    shuffled = list(teams)
    random.shuffle(shuffled)
    pools = []
    for i in range(pool_count):
        pool_teams = shuffled[i::pool_count]  # interleave pour l'équilibre
        name = chr(ord("A") + i)
        pool = Pool(number=i + 1, name=f"Poule {name}", teams=pool_teams)
        pool.matches = generate_pool_matches(pool)
        pools.append(pool)
    return pools


# ---------------------------------------------------------------------------
# Génération de la phase 2
# ---------------------------------------------------------------------------

def generate_phase2(
    phase1: PoolPhase,
    teams_advancing_per_pool: int,
    phase2_pool_count: int,
    standings_fn,
) -> PoolPhase:
    """
    Construit les poules de la phase suivante.

    Deux stratégies de regroupement selon phase2_pool_count :
    - phase2_pool_count >= nb brackets → montée/descente : 1 poule par rang
      (toutes les 1ères ensemble, toutes les 2èmes ensemble, …)
    - phase2_pool_count < nb brackets  → fusion par paires de rangs
      (1ères+2èmes → poule forte, 3èmes+4èmes → poule moyenne, …)
    """
    from pool_ranking import rank_pool  # import local pour éviter la circularité

    ranked_per_pool: list[list[FixedTeam]] = [
        [standing.team for standing in rank_pool(pool)]
        for pool in phase1.pools
    ]

    brackets: list[list[FixedTeam]] = []
    for rank in range(teams_advancing_per_pool):
        bracket = [
            ranked_per_pool[pool_index][rank]
            for pool_index in range(len(phase1.pools))
            if rank < len(ranked_per_pool[pool_index])
        ]
        if bracket:
            brackets.append(bracket)

    n_brackets = len(brackets)

    if phase2_pool_count >= n_brackets:
        # Montée/descente : chaque rang forme une poule distincte
        merged_groups = brackets
    else:
        # Fusion par paires : 1ères+2èmes, 3èmes+4èmes, derniers seuls si impair
        merged_groups = []
        i = 0
        while i < n_brackets:
            group = brackets[i]
            if i + 1 < n_brackets:
                group = group + brackets[i + 1]
            merged_groups.append(group)
            i += 2

    pools_per_group = max(1, phase2_pool_count // len(merged_groups))
    pools: list[Pool] = []
    pool_number = 1

    for group in merged_groups:
        sub_pool_count = min(pools_per_group, len(group) // 2)
        sub_pool_count = max(1, sub_pool_count)
        for sub_index in range(sub_pool_count):
            sub_teams = group[sub_index::sub_pool_count]
            name = chr(ord("A") + pool_number - 1)
            pool = Pool(number=pool_number, name=f"Poule {name}", teams=sub_teams)
            pool.matches = generate_pool_matches(pool)
            pools.append(pool)
            pool_number += 1

    return PoolPhase(number=phase1.number + 1, pools=pools, teams_advancing_per_pool=0)


# ---------------------------------------------------------------------------
# Options de configuration pour la phase 2
# ---------------------------------------------------------------------------

def phase2_options(
    team_count: int,
    pool_count: int,
    teams_advancing_per_pool: int,
) -> list[dict]:
    """
    Retourne les options de configuration pour la phase suivante.

    Chaque option est un dict {pool_count, teams_per_pool, label}.
    Inclut les partages égaux et, quand applicable, le format montée/descente.
    """
    total_advancing = pool_count * teams_advancing_per_pool
    if total_advancing < 2:
        return []

    options = []

    # Partages en poules de taille égale (minimum 3 équipes par poule)
    for n_pools in range(1, total_advancing + 1):
        if total_advancing % n_pools != 0:
            continue
        teams_per_pool = total_advancing // n_pools
        if teams_per_pool < 3:
            continue
        label = (
            f"{n_pools} poule{'s' if n_pools > 1 else ''} "
            f"de {teams_per_pool} équipes"
        )
        options.append({
            "pool_count": n_pools,
            "teams_per_pool": teams_per_pool,
            "label": label,
        })

    # Format montée/descente par fusion de paires de rangs (poules de tailles inégales)
    # Ex : 4 poules × 5 qualifiés → 5 brackets → fusion paires → 3 groupes (8+8+4)
    if teams_advancing_per_pool >= 3:
        n_brackets = teams_advancing_per_pool
        bracket_size = pool_count
        groups: list[int] = []
        i = 0
        while i < n_brackets:
            size = bracket_size * (2 if i + 1 < n_brackets else 1)
            groups.append(size)
            i += 2
        n_groups = len(groups)
        already_covered = any(opt["pool_count"] == n_groups for opt in options)
        if not already_covered and all(s >= 2 for s in groups):
            sizes_str = " + ".join(str(s) for s in groups)
            label = f"Montée/descente — {n_groups} poules ({sizes_str})"
            options.append({
                "pool_count": n_groups,
                "teams_per_pool": max(groups),
                "label": label,
            })

    return options
