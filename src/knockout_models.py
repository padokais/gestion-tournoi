"""Modèles de données pour le tableau à élimination directe."""
from __future__ import annotations

from dataclasses import dataclass, field

from pool_models import ScoreConfig


@dataclass
class KnockoutTeam:
    id: int
    label: str  # "Paris", "1er Poule A", nom libre

    def __str__(self) -> str:
        return self.label


@dataclass
class KnockoutMatch:
    id: int
    round_number: int
    position: int           # position 1-indexée dans le tour
    team1: KnockoutTeam | None = None   # None = à déterminer
    team2: KnockoutTeam | None = None   # None = à déterminer ou BYE
    score1: int | None = None
    score2: int | None = None
    court: int | None = None
    is_bye: bool = False    # team1 passe automatiquement (pas d'adversaire)

    @property
    def is_played(self) -> bool:
        return self.is_bye or (self.score1 is not None and self.score2 is not None)

    @property
    def is_ready(self) -> bool:
        """True si les deux équipes sont connues et le match peut être joué."""
        return not self.is_played and self.team1 is not None and (self.team2 is not None or self.is_bye)

    @property
    def winner(self) -> KnockoutTeam | None:
        if self.is_bye:
            return self.team1
        if self.score1 is None or self.score2 is None:
            return None
        if self.score1 > self.score2:
            return self.team1
        if self.score2 > self.score1:
            return self.team2
        return None  # égalité — ne devrait pas arriver avec ScoreConfig standard


@dataclass
class KnockoutRound:
    number: int
    name: str   # "Finale", "Demi-finales", "Quarts de finale"…
    matches: list[KnockoutMatch] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        return bool(self.matches) and all(m.is_played for m in self.matches)

    @property
    def real_matches(self) -> list[KnockoutMatch]:
        """Matchs non-bye uniquement."""
        return [m for m in self.matches if not m.is_bye]


@dataclass
class KnockoutBracket:
    teams: list[KnockoutTeam]
    rounds: list[KnockoutRound]
    courts: int
    score_config: ScoreConfig = field(default_factory=ScoreConfig)
    name: str | None = None
    date: str | None = None
    finished: bool = False
    paused: bool = False

    @property
    def current_round(self) -> KnockoutRound | None:
        for r in self.rounds:
            if not r.is_complete:
                return r
        return None

    @property
    def is_complete(self) -> bool:
        return self.finished or (bool(self.rounds) and all(r.is_complete for r in self.rounds))

    @property
    def winner(self) -> KnockoutTeam | None:
        if not self.rounds:
            return None
        final = self.rounds[-1]
        if not final.matches:
            return None
        return final.matches[0].winner

    @property
    def third_place_match(self) -> KnockoutMatch | None:
        """Match pour la 3e place (si ajouté)."""
        if not self.rounds:
            return None
        for m in self.rounds[-1].matches:
            if m.position == 0:  # convention : position 0 = petite finale
                return m
        return None
