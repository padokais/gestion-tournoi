from models import Player, Tournament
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
    ) -> Tournament:
        return PlanningGenerator(
            players,
            round_count=round_count,
            absences=absences,
        ).generate_tournament()
