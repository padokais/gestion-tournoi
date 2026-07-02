from models import Player, Team, Round, Tournament
from match_optimizer import MatchOptimizer
from game_allocator import GameAllocator


class PlanningGenerator:
    def __init__(self, players: list[Player]):
        if len(players) % 2 != 0:
            raise ValueError("Le nombre de joueurs doit être pair.")
        self.players = players

    def generate_rounds(self) -> Tournament:
        players = self.players[:]
        nb_players = len(players)
        rounds: list[Round] = []

        for round_index in range(nb_players - 1):
            teams: list[Team] = []

            for i in range(nb_players // 2):
                teams.append(
                    Team(
                        players[i],
                        players[nb_players - 1 - i],
                    )
                )

            rounds.append(Round(number=round_index + 1, teams=teams))

            players = [players[0]] + [players[-1]] + players[1:-1]

        return Tournament(players=self.players, rounds=rounds)

    def generate_tournament(self) -> Tournament:
        tournament = self.generate_rounds()
        tournament = MatchOptimizer().optimize(tournament)
        tournament = GameAllocator().assign_games(tournament)
        return tournament