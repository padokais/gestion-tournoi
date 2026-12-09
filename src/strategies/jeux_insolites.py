"""
Stratégie jeux insolites : planning complet généré dès le départ.
"""

from models import Player, Tournament
from game_allocator import GameAllocator
from planning_generator import PlanningGenerator
from strategies.base import TournamentStrategy


class JeuxInsolitesStrategy(TournamentStrategy):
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
        game_allocator = (
            GameAllocator(games, game_match_counts)
            if games is not None and game_match_counts is not None
            else None
        )
        generator_arguments = {
            "round_count": round_count,
            "absences": absences,
        }
        if game_allocator is not None:
            generator_arguments["game_allocator"] = game_allocator

        tournament = PlanningGenerator(
            players,
            **generator_arguments,
        ).generate_tournament()
        if hasattr(tournament, "absences"):
            tournament.absences = absences or []
        return tournament
