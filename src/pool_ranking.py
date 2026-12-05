"""
Classement des équipes dans une poule et classement final du tournoi.

Critères de départage (dans l'ordre) :
  1. Nombre de victoires
  2. Différence de points (points marqués - points encaissés)
  3. Confrontation directe (victoire contre l'autre équipe en cas d'égalité à 2)
  4. Points marqués (total)
  5. Tirage au sort (ordre stable — id de l'équipe)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pool_models import FixedTeam, Pool, PoolMatch, PoolPhase, PoolTournament


@dataclass
class PoolStanding:
    team: FixedTeam
    wins: int = 0
    losses: int = 0
    points_for: int = 0
    points_against: int = 0

    @property
    def matches_played(self) -> int:
        return self.wins + self.losses

    @property
    def point_diff(self) -> int:
        return self.points_for - self.points_against


def rank_pool(pool: Pool) -> list[PoolStanding]:
    """Retourne le classement des équipes d'une poule, du 1er au dernier."""
    standings: dict[int, PoolStanding] = {
        team.id: PoolStanding(team=team)
        for team in pool.teams
    }

    for match in pool.matches:
        if not match.is_played:
            continue
        s1, s2 = match.score1 or 0, match.score2 or 0
        st1, st2 = standings[match.team1.id], standings[match.team2.id]
        st1.points_for += s1
        st1.points_against += s2
        st2.points_for += s2
        st2.points_against += s1
        if match.winner == 1:
            st1.wins += 1
            st2.losses += 1
        elif match.winner == 2:
            st2.wins += 1
            st1.losses += 1

    ranked = list(standings.values())
    ranked.sort(key=lambda s: _sort_key(s, pool, standings), reverse=True)
    return ranked


def _sort_key(
    standing: PoolStanding,
    pool: Pool,
    all_standings: dict[int, PoolStanding],
) -> tuple:
    """Clé de tri (order: wins desc, point_diff desc, h2h, points_for desc, id asc)."""
    return (
        standing.wins,
        standing.point_diff,
        _head_to_head_wins(standing.team, pool, all_standings),
        standing.points_for,
        -standing.team.id,  # stable : ids plus petits en dernier
    )


def _head_to_head_wins(
    team: FixedTeam,
    pool: Pool,
    all_standings: dict[int, PoolStanding],
) -> int:
    """Nombre de victoires en confrontation directe contre les équipes à égalité."""
    wins = 0
    for match in pool.matches:
        if not match.is_played:
            continue
        if match.team1.id == team.id and match.winner == 1:
            opponent_id = match.team2.id
        elif match.team2.id == team.id and match.winner == 2:
            opponent_id = match.team1.id
        else:
            continue
        opponent = all_standings.get(opponent_id)
        if opponent and opponent.wins == all_standings[team.id].wins:
            wins += 1
    return wins


# ---------------------------------------------------------------------------
# Classement final (après toutes les phases)
# ---------------------------------------------------------------------------

@dataclass
class FinalStanding:
    rank: int
    team: FixedTeam
    phase: int           # phase où le classement final a été établi
    pool_name: str       # nom de la poule finale
    wins: int
    losses: int
    points_for: int
    points_against: int

    @property
    def point_diff(self) -> int:
        return self.points_for - self.points_against


def final_rankings(tournament: PoolTournament) -> list[FinalStanding]:
    """
    Calcule le classement final à partir de la dernière phase complète.
    Les équipes sont classées par poule (poule A = meilleurs) puis par rang
    dans leur poule.
    """
    last_complete = None
    for phase in tournament.phases:
        if phase.is_complete:
            last_complete = phase
        else:
            break
    if last_complete is None:
        last_complete = tournament.phases[-1] if tournament.phases else None
    if last_complete is None:
        return []

    standings: list[FinalStanding] = []
    rank = 1
    for pool in last_complete.pools:
        for pool_standing in rank_pool(pool):
            standings.append(FinalStanding(
                rank=rank,
                team=pool_standing.team,
                phase=last_complete.number,
                pool_name=pool.name,
                wins=pool_standing.wins,
                losses=pool_standing.losses,
                points_for=pool_standing.points_for,
                points_against=pool_standing.points_against,
            ))
            rank += 1

    return standings
