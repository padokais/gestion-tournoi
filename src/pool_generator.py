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
    Construit les poules de la phase 2.

    - Prend les `teams_advancing_per_pool` premières équipes de chaque poule.
    - Regroupe les équipes de même rang dans des «brackets» (toutes les 1ères,
      toutes les 2èmes, …).
    - Divise chaque bracket en `phase2_pool_count // len(phase1.pools)` poules
      (ou 1 poule si indivisible) avec cross-seeding pour éviter les rematches.
    """
    from pool_ranking import rank_pool  # import local pour éviter la circularité

    # Récupère le classement de chaque poule de la phase 1
    ranked_per_pool: list[list[FixedTeam]] = [
        [standing.team for standing in rank_pool(pool)]
        for pool in phase1.pools
    ]

    # Regroupe par rang : bracket[0] = toutes les 1ères, bracket[1] = toutes les 2èmes…
    brackets: list[list[FixedTeam]] = []
    for rank in range(teams_advancing_per_pool):
        bracket = [
            ranked_per_pool[pool_index][rank]
            for pool_index in range(len(phase1.pools))
            if rank < len(ranked_per_pool[pool_index])
        ]
        brackets.append(bracket)

    # Fusionne les brackets par paires pour former les poules de phase 2
    # Ex : bracket 0 (1ères) + bracket 1 (2èmes) → «poule forte»
    merged_groups: list[list[FixedTeam]] = []
    i = 0
    while i < len(brackets):
        group = brackets[i]
        if i + 1 < len(brackets):
            group = group + brackets[i + 1]
        merged_groups.append(group)
        i += 2

    # Cross-seeding au sein de chaque groupe : divise en phase2_pool_count poules
    pools_per_group = max(1, phase2_pool_count // len(merged_groups))
    pools: list[Pool] = []
    pool_number = 1

    for group in merged_groups:
        # Serpentine : 1er du bracket 0 avec 2ème du bracket 1, etc.
        sub_pool_count = min(pools_per_group, len(group) // 2)
        sub_pool_count = max(1, sub_pool_count)
        for sub_index in range(sub_pool_count):
            sub_teams = group[sub_index::sub_pool_count]
            name = chr(ord("A") + pool_number - 1)
            pool = Pool(number=pool_number, name=f"Poule {name}", teams=sub_teams)
            pool.matches = generate_pool_matches(pool)
            pools.append(pool)
            pool_number += 1

    return PoolPhase(number=2, pools=pools, teams_advancing_per_pool=0)


# ---------------------------------------------------------------------------
# Options de configuration pour la phase 2
# ---------------------------------------------------------------------------

def phase2_options(
    team_count: int,
    pool_count: int,
    teams_advancing_per_pool: int,
) -> list[dict]:
    """
    Calcule les options de configuration pour la phase 2 en fonction du nombre
    d'équipes qualifiées et de poules souhaitées.

    Retourne une liste de dicts {pool_count, teams_per_pool, label}.
    """
    total_advancing = pool_count * teams_advancing_per_pool
    if total_advancing < 2:
        return []

    options = []
    for n_pools in range(1, total_advancing + 1):
        if total_advancing % n_pools != 0:
            continue
        teams_per_pool = total_advancing // n_pools
        if teams_per_pool < 2:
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
    return options
