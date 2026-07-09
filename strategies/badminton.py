from models import Match, Player, Round, Team, Tournament
from strategies.base import TournamentStrategy


class BadmintonStrategy(TournamentStrategy):
    def generate_tournament(
        self,
        players: list[Player],
        *,
        round_count: int | None = None,
        absences: list[dict] | None = None,
        courts: int | None = None,
    ) -> Tournament:
        if type(courts) is not int or courts <= 0:
            raise ValueError(
                "Le nombre de terrains doit être un entier strictement positif."
            )

        absent_names = {
            str(absence.get("joueur", "")).strip()
            for absence in (absences or [])
            if 1 in (absence.get("manches") or [])
        }
        available_players = [
            player for player in players if player.name not in absent_names
        ]
        match_count = min(courts, len(available_players) // 4)
        active_player_count = match_count * 4
        active_players = available_players[:active_player_count]
        active_player_ids = {player.id for player in active_players}
        resting_players = [
            player for player in players if player.id not in active_player_ids
        ]

        teams = [
            Team(active_players[index], active_players[index + 1])
            for index in range(0, active_player_count, 2)
        ]
        matches = [
            Match(
                teams[index],
                teams[index + 1],
                game="Badminton",
                court=index // 2 + 1,
            )
            for index in range(0, len(teams), 2)
        ]
        first_round = Round(
            number=1,
            teams=teams,
            matches=matches,
            resting_players=resting_players,
        )

        return Tournament(
            players=players,
            rounds=[first_round],
            mode="badminton",
        )
