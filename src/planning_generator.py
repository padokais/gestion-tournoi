"""
Génération du planning des jeux insolites : manches, binômes et repos
répartis équitablement, absences prévues comprises.
"""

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
        absences: list[dict] | None = None,
    ):
        if len(players) < 4:
            raise ValueError("Le tournoi doit contenir au moins 4 joueurs.")
        if round_count is not None and round_count < 1:
            raise ValueError("Le nombre de manches doit être au moins 1.")
        self.players = players
        self.match_optimizer = match_optimizer or MatchOptimizer()
        self.game_allocator = game_allocator or GameAllocator()
        self.round_count = round_count
        self.absent_player_ids_by_round = self._absent_player_ids_by_round(absences or [])

    def generate_rounds(self) -> Tournament:
        if self.absent_player_ids_by_round:
            return self._generate_rounds_with_dynamic_absences()

        players = self.players[:]
        nb_players = len(self.players)
        round_count = self.round_count or manches_par_tournoi(nb_players)
        rotation = self._rotation_players(players)
        round_teams: list[list[Team]] = []
        base_resting_players: list[list[Player]] = []
        forced_inactive_teams: list[tuple[Team, ...]] = []

        for round_index in range(round_count):
            round_number = round_index + 1
            forced_absent_ids = self.absent_player_ids_by_round.get(round_number, set())
            teams: list[Team] = []
            resting_players: list[Player] = []

            # Rotation circulaire : chaque position i est appariée avec la position symétrique.
            # Un None en bout de liste représente le joueur fictif qui force le repos.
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
            forced_inactive_teams.append(
                tuple(
                    team
                    for team in teams
                    if any(player.id in forced_absent_ids for player in team.players())
                )
            )

            # Avance la rotation : premier fixe, les autres tournent d'un cran.
            rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

        inactive_teams_by_round = self._select_inactive_teams(
            round_teams,
            base_resting_players,
            forced_inactive_teams,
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

    def _generate_rounds_with_dynamic_absences(self) -> Tournament:
        round_count = self.round_count or manches_par_tournoi(len(self.players))
        rest_counts = Counter({player.id: 0 for player in self.players})
        partner_counts = Counter()
        rounds = []

        for round_number in range(1, round_count + 1):
            absent_ids = self.absent_player_ids_by_round.get(round_number, set())
            absent_players = [
                player for player in self.players if player.id in absent_ids
            ]
            available_players = [
                player for player in self.players if player.id not in absent_ids
            ]
            if len(available_players) < 4:
                raise ValueError(
                    f"La manche {round_number} ne peut pas être organisée : "
                    f"seulement {len(available_players)} joueurs sont disponibles."
                )

            possible_match_count = len(available_players) // 4
            active_player_count = possible_match_count * 4
            planned_rest_count = len(available_players) - active_player_count
            resting_players = sorted(
                available_players,
                key=lambda player: (rest_counts[player.id], player.id),
            )[:planned_rest_count]
            resting_ids = {player.id for player in resting_players}
            active_players = [
                player for player in available_players if player.id not in resting_ids
            ]
            teams = self._build_balanced_teams(active_players, partner_counts)

            for player in resting_players:
                rest_counts[player.id] += 1
            for team in teams:
                partner_counts[team.ids()] += 1

            rounds.append(
                Round(
                    number=round_number,
                    teams=teams,
                    resting_players=sorted(resting_players, key=lambda player: player.id),
                    absent_players=sorted(absent_players, key=lambda player: player.id),
                )
            )

        return Tournament(players=self.players, rounds=rounds)

    def _build_balanced_teams(self, players: list[Player], partner_counts: Counter) -> list[Team]:
        remaining_players = sorted(players, key=lambda player: player.id)
        teams = []

        while remaining_players:
            player = remaining_players.pop(0)
            partner = min(
                remaining_players,
                key=lambda candidate: (
                    partner_counts[tuple(sorted((player.id, candidate.id)))],
                    candidate.id,
                ),
            )
            remaining_players.remove(partner)
            teams.append(Team(player, partner))

        return teams

    def _rotation_players(self, players: list[Player]) -> list[Player | None]:
        if len(players) % 2:
            return players + [None]
        return players

    def _absent_player_ids_by_round(self, absences: list[dict]) -> dict[int, set[int]]:
        player_ids_by_name = {
            player.name: player.id
            for player in self.players
        }
        absent_player_ids_by_round: dict[int, set[int]] = {}

        for absence in absences:
            player_id = player_ids_by_name.get(str(absence.get("joueur", "")).strip())
            if player_id is None:
                continue

            for round_number in absence.get("manches") or []:
                if not isinstance(round_number, int):
                    continue

                absent_player_ids_by_round.setdefault(round_number, set()).add(player_id)

        return absent_player_ids_by_round

    def _select_inactive_teams(
        self,
        round_teams: list[list[Team]],
        base_resting_players: list[list[Player]],
        forced_inactive_teams: list[tuple[Team, ...]],
    ) -> list[tuple[Team, ...]]:
        nb_players = len(self.players)
        active_team_count = joueurs_actifs_par_manche(nb_players) // 2
        additional_inactive_counts = []

        for round_index, teams in enumerate(round_teams):
            forced_inactive_count = len(forced_inactive_teams[round_index])
            additional_inactive_count = len(teams) - forced_inactive_count - active_team_count

            if additional_inactive_count < 0:
                raise ValueError(
                    f"Trop de joueurs absents en manche {round_index + 1} "
                    "pour créer les matchs prévus."
                )

            additional_inactive_counts.append(additional_inactive_count)

        if all(count == 0 for count in additional_inactive_counts):
            return forced_inactive_teams

        exact_selection = self._select_inactive_teams_with_targets(
            round_teams,
            base_resting_players,
            forced_inactive_teams,
            additional_inactive_counts,
        )
        if exact_selection is not None:
            return exact_selection

        return self._select_inactive_teams_greedily(
            round_teams,
            base_resting_players,
            forced_inactive_teams,
            additional_inactive_counts,
        )

    def _select_inactive_teams_with_targets(
        self,
        round_teams: list[list[Team]],
        base_resting_players: list[list[Player]],
        forced_inactive_teams: list[tuple[Team, ...]],
        additional_inactive_counts: list[int],
    ) -> list[tuple[Team, ...]] | None:
        # Backtracking : cherche une affectation de repos telle que chaque joueur
        # se retrouve exactement min_rests ou max_rests fois au repos sur l'ensemble du tournoi.
        # Retourne None si aucune solution parfaitement équilibrée n'existe.
        rest_slots = len(round_teams) * joueurs_au_repos_par_manche(len(self.players))
        min_rests = rest_slots // len(self.players)
        max_rests = min_rests + (1 if rest_slots % len(self.players) else 0)
        choices_by_round = [
            list(
                combinations(
                    [
                        team
                        for team in teams
                        if team not in set(forced_inactive_teams[round_index])
                    ],
                    additional_inactive_counts[round_index],
                )
            )
            for round_index, teams in enumerate(round_teams)
        ]
        rest_counts = Counter({player.id: 0 for player in self.players})
        selected: list[tuple[Team, ...]] = []

        def apply_choice(round_index: int, choice: tuple[Team, ...], delta: int) -> None:
            for player in base_resting_players[round_index]:
                rest_counts[player.id] += delta
            for team in forced_inactive_teams[round_index]:
                for player in team.players():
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
                    max(
                        (
                            rest_counts[player.id]
                            for team in choice
                            for player in team.players()
                        ),
                        default=0,
                    ),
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
            return [
                forced_inactive_teams[round_index] + selected_teams
                for round_index, selected_teams in enumerate(selected)
            ]

        return None

    def _select_inactive_teams_greedily(
        self,
        round_teams: list[list[Team]],
        base_resting_players: list[list[Player]],
        forced_inactive_teams: list[tuple[Team, ...]],
        additional_inactive_counts: list[int],
    ) -> list[tuple[Team, ...]]:
        # Fallback quand le backtracking n'a trouvé aucune solution parfaite :
        # on choisit manche par manche l'équipe au repos la moins souvent mise de côté.
        rest_counts = Counter({player.id: 0 for player in self.players})
        selected = []

        for round_index, (teams, resting_players) in enumerate(zip(round_teams, base_resting_players)):
            for player in resting_players:
                rest_counts[player.id] += 1

            forced_teams = forced_inactive_teams[round_index]
            for team in forced_teams:
                for player in team.players():
                    rest_counts[player.id] += 1

            candidates = [
                team
                for team in teams
                if team not in set(forced_teams)
            ]
            choices = list(combinations(candidates, additional_inactive_counts[round_index]))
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
            selected.append(forced_teams + choice)

        return selected

    def generate_tournament(self) -> Tournament:
        tournament = self.generate_rounds()
        tournament = self.match_optimizer.optimize(tournament)
        tournament = self.game_allocator.assign_games(tournament)
        return tournament
