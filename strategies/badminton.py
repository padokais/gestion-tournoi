from models import Player, Tournament
from strategies.base import TournamentStrategy


class BadmintonStrategy(TournamentStrategy):
    def generate_tournament(
        self,
        players: list[Player],
        *,
        round_count: int | None = None,
        absences: list[dict] | None = None,
    ) -> Tournament:
        raise NotImplementedError(
            "La configuration badminton est reconnue, "
            "mais le générateur badminton arrivera dans une prochaine release."
        )
