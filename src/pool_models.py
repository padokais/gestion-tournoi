from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PoolPlayer:
    id: int
    name: str


@dataclass
class FixedTeam:
    id: int
    player1: PoolPlayer
    player2: PoolPlayer
    name: str | None = None

    def label(self) -> str:
        return self.name or f"{self.player1.name} / {self.player2.name}"

    def player_ids(self) -> frozenset[int]:
        return frozenset({self.player1.id, self.player2.id})


@dataclass
class PoolMatch:
    id: int
    team1: FixedTeam
    team2: FixedTeam
    court: int | None = None
    round_number: int | None = None
    score1: int | None = None  # points marqués par team1
    score2: int | None = None  # points marqués par team2

    @property
    def is_played(self) -> bool:
        return self.score1 is not None and self.score2 is not None

    @property
    def winner(self) -> int | None:
        """1 si team1 gagne, 2 si team2 gagne, None si non joué."""
        if not self.is_played:
            return None
        if self.score1 > self.score2:  # type: ignore[operator]
            return 1
        if self.score2 > self.score1:  # type: ignore[operator]
            return 2
        return None  # égalité (ne devrait pas arriver avec les règles standard)

    @property
    def point_diff_for_team1(self) -> int:
        if not self.is_played:
            return 0
        return (self.score1 or 0) - (self.score2 or 0)


@dataclass
class Pool:
    number: int
    name: str
    teams: list[FixedTeam]
    matches: list[PoolMatch] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        return bool(self.matches) and all(m.is_played for m in self.matches)


@dataclass
class PoolPhase:
    number: int
    pools: list[Pool]
    # Nombre d'équipes qualifiées par poule pour la phase suivante (0 = dernière phase)
    teams_advancing_per_pool: int = 0

    @property
    def is_complete(self) -> bool:
        return all(pool.is_complete for pool in self.pools)


@dataclass
class ScoreConfig:
    """Règles de validation du score pour un sport donné."""
    target: int = 15        # score cible pour gagner
    min_lead: int = 2       # écart minimum requis
    max_score: int = 21     # score maximum (point d'or)
    sport: str = "badminton"

    def is_valid_result(self, score1: int, score2: int) -> bool:
        """Vérifie qu'un résultat est valide selon les règles du sport."""
        if score1 < 0 or score2 < 0:
            return False
        high, low = max(score1, score2), min(score1, score2)
        # Le gagnant doit atteindre le target OU le max_score
        if high < self.target:
            return False
        if high == self.max_score:
            return True  # point d'or, peu importe l'écart
        if high > self.max_score:
            return False
        # Entre target et max_score : écart minimum requis
        return high - low >= self.min_lead

    def validation_hint(self) -> str:
        return (
            f"On joue en {self.target}, "
            f"{self.min_lead} points d'écart minimum, "
            f"maximum {self.max_score}."
        )


@dataclass
class PoolTournament:
    teams: list[FixedTeam]
    phases: list[PoolPhase]
    courts: int
    score_config: ScoreConfig = field(default_factory=ScoreConfig)
    name: str | None = None
    date: str | None = None
    finished: bool = False
    paused: bool = False

    @property
    def players(self) -> list[PoolPlayer]:
        seen: set[int] = set()
        result = []
        for team in self.teams:
            for player in (team.player1, team.player2):
                if player.id not in seen:
                    seen.add(player.id)
                    result.append(player)
        return result

    @property
    def current_phase(self) -> PoolPhase | None:
        for phase in self.phases:
            if not phase.is_complete:
                return phase
        return None

    @property
    def is_complete(self) -> bool:
        return self.finished
