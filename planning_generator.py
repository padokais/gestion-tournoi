from collections import Counter
from itertools import combinations

from config import joueurs_actifs_par_manche, joueurs_au_repos_par_manche, manches_par_tournoi
from models import Player, Team, Round, Tournament
from match_optimizer import MatchOptimizer
from game_allocator import GameAllocator


class PlanningGenerator:
    def __init__(
        self,
        players: list[Player],
        match_optimizer: MatchOptimizer | None = None,
        game_allocator: GameAllocator | None = None,
        round_count: int | None = None,
    ):
        if len(players) < 4:
            raise ValueError("Le tournoi doit contenir au moins 4 joueurs.")
        if round_count is not None and round_count < 1:
            raise ValueError("Le nombre de manches doit être au moins 1.")
        self.players = players
        self.match_optimizer = match_optimizer or MatchOptimizer()
        self.game_allocator = game_allocator or GameAllocator()
        self.round_count = round_count

    def generate_rounds(self) -> Tournament:
        players = self.players[:]
        nb_players = len(self.players)
        round_count = self.round_count or manches_par_tournoi(nb_players)
        rotation = self._rotation_players(players)
        round_teams: list[list[Team]] = []
        base_resting_players: list[list[Player]] = []

        for round_index in range(round_count):
            teams: list[Team] = []
            resting_players: list[Player] = []

            for i in range(len(rotation) // 2):
                player1 = rotation[i]
                player2 = rotation[len(rotation) - 1 - i]

                if player1 is None:
                    resting_players.append(player2)
                    continue

                if player2 is None:
                    resting_players.append(player1)
                    continue

                teams.append(Team(player1, player2))

            round_teams.append(teams)
            base_resting_players.append(resting_players)

            rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

        inactive_teams_by_round = self._select_inactive_teams(
            round_teams,
            base_resting_players,
        )

        rounds = []
        for round_index, (teams, resting_players, inactive_teams) in enumerate(
            zip(round_teams, base_resting_players, inactive_teams_by_round),
            start=1,
        ):
            inactive_team_ids = {team.ids() for team in inactive_teams}
            active_teams = [
                team
                for team in teams
                if team.ids() not in inactive_team_ids
            ]
            round_resting_players = resting_players[:]
            for team in inactive_teams:
                round_resting_players.extend(team.players())

            rounds.append(
                Round(
                    number=round_index,
                    teams=active_teams,
                    resting_players=sorted(round_resting_players, key=lambda player: player.id),
                )
            )

        return Tournament(players=self.players, rounds=rounds)

    def _rotation_players(self, players: list[Player]) -> list[Player | None]:
        if len(players) % 2:
            return players + [None]
        return players

    def _select_inactive_teams(
        self,
        round_teams: list[list[Team]],
        base_resting_players: list[list[Player]],
    ) -> list[tuple[Team, ...]]:
        nb_players = len(self.players)
        active_team_count = joueurs_actifs_par_manche(nb_players) // 2
        inactive_team_count = len(round_teams[0]) - active_team_count

        if inactive_team_count < 0:
            raise ValueError("Pas assez d'équipes pour générer les matchs demandés.")

        if inactive_team_count == 0:
            return [tuple() for _ in round_teams]

        exact_selection = self._select_inactive_teams_with_targets(
            round_teams,
            base_resting_players,
            inactive_team_count,
        )
        if exact_selection is not None:
            return exact_selection

        return self._select_inactive_teams_greedily(
            round_teams,
            base_resting_players,
            inactive_team_count,
        )

    def _select_inactive_teams_with_targets(
        self,
        round_teams: list[list[Team]],
        base_resting_players: list[list[Player]],
        inactive_team_count: int,
    ) -> list[tuple[Team, ...]] | None:
        rest_slots = len(round_teams) * joueurs_au_repos_par_manche(len(self.players))
        min_rests = rest_slots // len(self.players)
        max_rests = min_rests + (1 if rest_slots % len(self.players) else 0)
        choices_by_round = [
            list(combinations(teams, inactive_team_count))
            for teams in round_teams
        ]
        rest_counts = Counter({player.id: 0 for player in self.players})
        selected: list[tuple[Team, ...]] = []

        def apply_choice(round_index: int, choice: tuple[Team, ...], delta: int) -> None:
            for player in base_resting_players[round_index]:
                rest_counts[player.id] += delta
            for team in choice:
                for player in team.players():
                    rest_counts[player.id] += delta

        def can_still_balance(round_index: int) -> bool:
            remaining_rounds = len(round_teams) - round_index - 1
            for count in rest_counts.values():
                if count > max_rests:
                    return False
                if count + remaining_rounds < min_rests:
                    return False
            return True

        def search(round_index: int) -> bool:
            if round_index == len(round_teams):
                return all(min_rests <= count <= max_rests for count in rest_counts.values())

            choices = sorted(
                choices_by_round[round_index],
                key=lambda choice: (
                    sum(rest_counts[player.id] for team in choice for player in team.players()),
                    max(rest_counts[player.id] for team in choice for player in team.players()),
                    tuple(team.ids() for team in choice),
                ),
            )

            for choice in choices:
                apply_choice(round_index, choice, 1)
                selected.append(choice)

                if can_still_balance(round_index) and search(round_index + 1):
                    return True

                selected.pop()
                apply_choice(round_index, choice, -1)

            return False

        if search(0):
            return selected

        return None

    def _select_inactive_teams_greedily(
        self,
        round_teams: list[list[Team]],
        base_resting_players: list[list[Player]],
        inactive_team_count: int,
    ) -> list[tuple[Team, ...]]:
        rest_counts = Counter({player.id: 0 for player in self.players})
        selected = []

        for teams, resting_players in zip(round_teams, base_resting_players):
            for player in resting_players:
                rest_counts[player.id] += 1

            choices = list(combinations(teams, inactive_team_count))
            choice = min(
                choices,
                key=lambda teams_choice: (
                    sum(
                        rest_counts[player.id]
                        for team in teams_choice
                        for player in team.players()
                    ),
                    tuple(team.ids() for team in teams_choice),
                ),
            )
            for team in choice:
                for player in team.players():
                    rest_counts[player.id] += 1
            selected.append(choice)

        return selected

    def generate_tournament(self) -> Tournament:
        tournament = self.generate_rounds()
        tournament = self.match_optimizer.optimize(tournament)
        tournament = self.game_allocator.assign_games(tournament)
        return tournament
