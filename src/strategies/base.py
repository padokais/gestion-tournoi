"""
Interface commune des stratégies de génération (une par sport).
"""

from abc import ABC, abstractmethod

from models import Player, Tournament


class TournamentStrategy(ABC):
    @abstractmethod
    def generate_tournament(
        self,
        players: list[Player],
        *,
        round_count: int | None = None,
        absences: list[dict] | None = None,
        courts: int | None = None,
        games: list[str] | None = None,
        game_match_counts: dict[str, int] | None = None,
        match_count: int | None = None,
    ) -> Tournament:
        pass
