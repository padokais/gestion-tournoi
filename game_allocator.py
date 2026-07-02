from collections import Counter, defaultdict
from itertools import permutations

from config import GAMES
from models import Tournament


class GameAllocator:
    def __init__(self, games: list[str] | None = None):
        self.games = games or GAMES

    def assign_games(self, tournament: Tournament) -> Tournament:
        game_usage = Counter()
        player_game_usage = defaultdict(Counter)

        target_total = self._target_game_counts(tournament)

        for rnd in tournament.rounds:
            best_assignment = None
            best_score = None

            for selected_games in permutations(self.games, len(rnd.matches)):
                score = self._score_round(
                    rnd.matches,
                    selected_games,
                    game_usage,
                    player_game_usage,
                    target_total,
                )

                if best_score is None or score < best_score:
                    best_score = score
                    best_assignment = selected_games

            for match, game in zip(rnd.matches, best_assignment):
                match.game = game
                game_usage[game] += 1

                for player in (
                    match.team1.player1,
                    match.team1.player2,
                    match.team2.player1,
                    match.team2.player2,
                ):
                    player_game_usage[player.id][game] += 1

        return tournament

    def _target_game_counts(self, tournament: Tournament) -> dict[str, int]:
        total_matches = sum(len(rnd.matches) for rnd in tournament.rounds)
        base = total_matches // len(self.games)
        extra = total_matches % len(self.games)

        result = {}

        for i, game in enumerate(self.games):
            result[game] = base + (1 if i < extra else 0)

        return result

    def _score_round(
        self,
        matches,
        selected_games,
        game_usage,
        player_game_usage,
        target_total,
    ) -> int:
        score = 0
        temp_game_usage = game_usage.copy()

        temp_player_game_usage = defaultdict(Counter)
        for player_id, counter in player_game_usage.items():
            temp_player_game_usage[player_id] = counter.copy()

        for match, game in zip(matches, selected_games):
            temp_game_usage[game] += 1

            if temp_game_usage[game] > target_total[game]:
                score += 1000 * (temp_game_usage[game] - target_total[game])

            for player in (
                match.team1.player1,
                match.team1.player2,
                match.team2.player1,
                match.team2.player2,
            ):
                temp_player_game_usage[player.id][game] += 1

                count = temp_player_game_usage[player.id][game]
                if count == 2:
                    score += 1
                elif count == 3:
                    score += 20
                elif count >= 4:
                    score += 200

        for counter in temp_player_game_usage.values():
            missing_games = len(self.games) - len(counter)
            score += missing_games * 3

        return score