"""
Workflow public pour le mode tournoi par poules.

Point d'entrée pour l'UI :
- create_pool_tournament   : crée le tournoi et génère la phase 1
- submit_match_score       : enregistre le score d'un match
- next_pending_matches     : matchs jouables maintenant (équipes libres)
- advance_to_next_phase    : construit la phase suivante quand la phase courante est terminée
- can_advance              : vérifie si la phase courante est terminée
"""
from __future__ import annotations

from pool_generator import (
    assign_teams_to_pools,
    generate_phase2,
    phase2_options,
    schedule_phase,
)
from pool_models import (
    FixedTeam,
    Pool,
    PoolMatch,
    PoolPhase,
    PoolPlayer,
    PoolTournament,
    ScoreConfig,
)
from pool_ranking import rank_pool


def create_pool_tournament(
    teams_input: list[dict],
    courts: int,
    pool_count: int,
    teams_advancing_per_pool: int = 2,
    phase2_pool_count: int | None = None,
    score_config: ScoreConfig | None = None,
    name: str | None = None,
    date: str | None = None,
) -> PoolTournament:
    """
    Crée un tournoi par poules.

    teams_input : liste de dicts {"player1": str, "player2": str, "name": str|None}
    courts      : nombre de terrains
    pool_count  : nombre de poules en phase 1 (≤ courts)
    teams_advancing_per_pool : équipes qualifiées par poule pour la phase 2
    phase2_pool_count : nombre de poules en phase 2 (None = auto)
    """
    if pool_count > courts:
        raise ValueError(
            f"Le nombre de poules ({pool_count}) ne peut pas dépasser "
            f"le nombre de terrains ({courts})."
        )
    if len(teams_input) < pool_count * 2:
        raise ValueError(
            f"Il faut au moins 2 équipes par poule "
            f"({pool_count} poules × 2 = {pool_count * 2} équipes minimum)."
        )

    # Construire les équipes avec des IDs stables
    teams = _build_fixed_teams(teams_input)

    # Phase 1
    pools = assign_teams_to_pools(teams, pool_count)
    phase1 = PoolPhase(
        number=1,
        pools=pools,
        teams_advancing_per_pool=teams_advancing_per_pool,
    )
    schedule_phase(phase1, courts)

    # Calcule le nombre de poules de phase 2 si non fourni
    if phase2_pool_count is None:
        options = phase2_options(len(teams), pool_count, teams_advancing_per_pool)
        phase2_pool_count = options[0]["pool_count"] if options else 1

    return PoolTournament(
        teams=teams,
        phases=[phase1],
        courts=courts,
        score_config=score_config or ScoreConfig(),
        name=name,
        date=date,
        # On stocke la config de phase 2 dans les métadonnées de la phase 1
    )


def submit_match_score(
    tournament: PoolTournament,
    match_id: int,
    score1: int,
    score2: int,
) -> str | None:
    """
    Enregistre le score d'un match.
    Retourne un message d'erreur si le score est invalide, None si OK.
    """
    if not tournament.score_config.is_valid_result(score1, score2):
        return tournament.score_config.validation_hint()

    match = _find_match(tournament, match_id)
    if match is None:
        return "Match introuvable."
    if match.is_played:
        return "Ce match a déjà un score."

    match.score1 = score1
    match.score2 = score2
    return None


def reset_match_score(tournament: PoolTournament, match_id: int) -> None:
    """Annule le score d'un match pour permettre une correction."""
    match = _find_match(tournament, match_id)
    if match is not None:
        match.score1 = None
        match.score2 = None


def can_advance(tournament: PoolTournament) -> bool:
    """True si la dernière phase est terminée et que le tournoi n'est pas clos."""
    if not tournament.phases or tournament.finished:
        return False
    return tournament.phases[-1].is_complete


def advance_to_next_phase(
    tournament: PoolTournament,
    phase2_pool_count: int | None = None,
) -> None:
    """
    Construit la phase suivante et l'ajoute au tournoi.
    Raise ValueError si la phase courante n'est pas terminée.
    """
    if not tournament.phases:
        raise ValueError("Aucune phase initialisée.")
    current = tournament.phases[-1]
    if not current.is_complete:
        raise ValueError("La phase courante n'est pas encore terminée.")

    next_phase = generate_phase2(
        phase1=current,
        teams_advancing_per_pool=current.teams_advancing_per_pool,
        phase2_pool_count=phase2_pool_count or len(current.pools),
        standings_fn=rank_pool,
    )
    schedule_phase(next_phase, tournament.courts)
    tournament.phases.append(next_phase)


def next_pending_matches(
    tournament: PoolTournament,
    limit: int | None = None,
) -> list[PoolMatch]:
    """
    Retourne les prochains matchs à jouer (non encore joués, dans l'ordre du
    scheduling).
    """
    phase = tournament.current_phase
    if phase is None:
        return []

    all_matches: list[PoolMatch] = [
        m for pool in phase.pools for m in pool.matches
    ]
    pending = [m for m in all_matches if not m.is_played]
    if limit is not None:
        return pending[:limit]
    return pending


def pool_phase2_options(
    tournament: PoolTournament,
) -> list[dict]:
    """Options de configuration pour la phase 2 (à afficher dans l'UI)."""
    phase1 = tournament.phases[0] if tournament.phases else None
    if phase1 is None:
        return []
    return phase2_options(
        len(tournament.teams),
        len(phase1.pools),
        phase1.teams_advancing_per_pool,
    )


# ---------------------------------------------------------------------------
# Helpers internes
# ---------------------------------------------------------------------------

def _build_fixed_teams(teams_input: list[dict]) -> list[FixedTeam]:
    player_id_counter = 0
    player_registry: dict[str, PoolPlayer] = {}
    teams: list[FixedTeam] = []

    for team_id, entry in enumerate(teams_input, start=1):
        p1_name = str(entry["player1"]).strip()
        p2_name = str(entry["player2"]).strip()

        if p1_name not in player_registry:
            player_id_counter += 1
            player_registry[p1_name] = PoolPlayer(id=player_id_counter, name=p1_name)
        if p2_name not in player_registry:
            player_id_counter += 1
            player_registry[p2_name] = PoolPlayer(id=player_id_counter, name=p2_name)

        teams.append(FixedTeam(
            id=team_id,
            player1=player_registry[p1_name],
            player2=player_registry[p2_name],
            name=entry.get("name") or None,
        ))

    return teams


def _find_match(tournament: PoolTournament, match_id: int) -> PoolMatch | None:
    for phase in tournament.phases:
        for pool in phase.pools:
            for match in pool.matches:
                if match.id == match_id:
                    return match
    return None
