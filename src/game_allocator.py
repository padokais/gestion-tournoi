from collections import Counter, defaultdict
from collections.abc import Generator
from itertools import combinations, permutations

from config import GAMES, GAME_MATCH_COUNTS
from models import Match, Player, Tournament


class GameAllocator:
    EXACT_MATCH_LIMIT = 2

    def __init__(
        self,
        games: list[str] | None = None,
        game_match_counts: dict[str, int] | None = None,
        beam_width: int = 200,
        adaptive_beam_width: int = 120,
        adaptive_candidate_limit: int = 120,
    ):
        self.games = games or GAMES
        self.game_match_counts = (
            game_match_counts
            if game_match_counts is not None
            else GAME_MATCH_COUNTS
        )
        self.beam_width = beam_width
        self.adaptive_beam_width = adaptive_beam_width
        self.adaptive_candidate_limit = adaptive_candidate_limit

    def assign_games(self, tournament: Tournament) -> Tournament:
        target_counts = self._target_game_counts(tournament)
        max_match_count = max((len(rnd.matches) for rnd in tournament.rounds), default=0)
        use_exact_search = (
            max_match_count <= self.EXACT_MATCH_LIMIT
            and len(tournament.rounds) <= 11
        )
        beam_width = (
            self.beam_width
            if use_exact_search
            else self.adaptive_beam_width
        )
        candidate_limit = (
            None
            if use_exact_search
            else self.adaptive_candidate_limit
        )

        states = [
            {
                "assignments": [],
                "game_usage": Counter(),
                "player_game_usage": defaultdict(Counter),
                "score": 0,
            }
        ]

        for rnd in tournament.rounds:
            new_states = []

            for state in states:
                for games_for_round in self._round_game_candidates(
                    rnd,
                    state,
                    target_counts,
                    candidate_limit,
                ):
                    if not self._can_use_games(games_for_round, state["game_usage"], target_counts):
                        continue

                    next_state = self._apply_round_assignment(
                        state,
                        rnd,
                        games_for_round,
                        target_counts,
                    )

                    new_states.append(next_state)

            if not new_states:
                raise RuntimeError("Impossible d'affecter les jeux avec les contraintes actuelles.")

            new_states.sort(key=lambda s: s["score"])
            states = new_states[:beam_width]

        best = min(states, key=lambda s: self._final_score(s, tournament))

        for rnd, games_for_round in zip(tournament.rounds, best["assignments"]):
            for match, game in zip(rnd.matches, games_for_round):
                match.game = game

        return tournament

    def _round_game_candidates(
        self,
        rnd,
        state: dict,
        target_counts: dict[str, int],
        candidate_limit: int | None,
    ) -> Generator[tuple[str, ...], None, None]:
        if candidate_limit is None:
            for games_for_round in permutations(self.games, len(rnd.matches)):
                if not self._can_use_games(games_for_round, state["game_usage"], target_counts):
                    continue
                yield games_for_round
            return

        match_count = len(rnd.matches)
        available_games = [
            game
            for game in self.games
            if state["game_usage"][game] < target_counts[game]
        ]
        candidates = set()

        for games in combinations(available_games, match_count):
            for games_for_round in self._limited_game_orders(rnd, games, state):
                if self._can_use_games(games_for_round, state["game_usage"], target_counts):
                    candidates.add(games_for_round)

        sorted_candidates = sorted(
            candidates,
            key=lambda games_for_round: self._candidate_score(
                rnd,
                games_for_round,
                state,
                target_counts,
            )
        )

        for games_for_round in sorted_candidates[:candidate_limit]:
            yield games_for_round

    def _limited_game_orders(
        self,
        rnd,
        games: tuple[str, ...],
        state: dict,
    ) -> set[tuple[str, ...]]:
        games_by_need = tuple(
            sorted(
                games,
                key=lambda game: (
                    state["game_usage"][game],
                    game,
                ),
            )
        )
        orders = {games_by_need, tuple(reversed(games_by_need))}

        for offset in range(len(games_by_need)):
            orders.add(games_by_need[offset:] + games_by_need[:offset])

        orders.add(self._greedy_game_order(rnd, games_by_need, state, reverse_matches=False))
        orders.add(self._greedy_game_order(rnd, games_by_need, state, reverse_matches=True))

        return orders

    def _greedy_game_order(
        self,
        rnd,
        games: tuple[str, ...],
        state: dict,
        reverse_matches: bool,
    ) -> tuple[str, ...]:
        remaining_games = list(games)
        ordered_games = [None] * len(rnd.matches)
        match_indexes = list(range(len(rnd.matches)))

        if reverse_matches:
            match_indexes.reverse()

        for match_index in match_indexes:
            match = rnd.matches[match_index]
            selected_game = min(
                remaining_games,
                key=lambda game: (
                    sum(
                        state["player_game_usage"][player.id][game]
                        for player in self._players_in_match(match)
                    ),
                    state["game_usage"][game],
                    game,
                ),
            )
            ordered_games[match_index] = selected_game
            remaining_games.remove(selected_game)

        return tuple(ordered_games)

    def _candidate_score(
        self,
        rnd,
        games_for_round: tuple[str, ...],
        state: dict,
        target_counts: dict[str, int],
    ) -> tuple[int, int, int, tuple[str, ...]]:
        game_usage = state["game_usage"]
        player_game_usage = state["player_game_usage"]
        quota_pressure = 0
        player_repetition = 0
        player_missing = 0

        for match, game in zip(rnd.matches, games_for_round):
            quota_pressure += game_usage[game] - target_counts[game]

            for player in self._players_in_match(match):
                if player_game_usage[player.id][game]:
                    player_repetition += player_game_usage[player.id][game] * 10
                else:
                    player_missing -= 1

        return (
            quota_pressure,
            player_repetition,
            player_missing,
            games_for_round,
        )

    def _target_game_counts(self, tournament: Tournament) -> dict[str, int]:
        total_matches = sum(len(rnd.matches) for rnd in tournament.rounds)
        missing_games = set(self.games) - set(self.game_match_counts)
        unknown_games = set(self.game_match_counts) - set(self.games)

        if missing_games:
            raise ValueError(
                "Aucun quota n'est défini pour les jeux : "
                + ", ".join(sorted(missing_games))
            )

        if unknown_games:
            raise ValueError(
                "Des quotas sont définis pour des jeux absents de la liste : "
                + ", ".join(sorted(unknown_games))
            )

        target_counts = {
            game: self.game_match_counts[game]
            for game in self.games
        }

        if sum(target_counts.values()) != total_matches:
            return self._balanced_target_counts(total_matches)

        return target_counts

    def _balanced_target_counts(self, total_matches: int) -> dict[str, int]:
        if not self.games:
            return {}

        base_count = total_matches // len(self.games)
        extra_matches = total_matches % len(self.games)
        return {
            game: base_count + (1 if index < extra_matches else 0)
            for index, game in enumerate(self.games)
        }

    def _can_use_games(
        self,
        games_for_round: tuple[str, ...],
        game_usage: Counter,
        target_counts: dict[str, int],
    ) -> bool:
        temp = game_usage.copy()

        for game in games_for_round:
            temp[game] += 1
            if temp[game] > target_counts[game]:
                return False

        return True

    def _apply_round_assignment(
        self,
        state: dict,
        rnd,
        games_for_round: tuple[str, ...],
        target_counts: dict[str, int],
    ) -> dict:
        game_usage = state["game_usage"].copy()

        player_game_usage = defaultdict(Counter)
        for player_id, counter in state["player_game_usage"].items():
            player_game_usage[player_id] = counter.copy()

        for match, game in zip(rnd.matches, games_for_round):
            game_usage[game] += 1

            for player in self._players_in_match(match):
                player_game_usage[player.id][game] += 1

        score = self._partial_score(game_usage, player_game_usage, target_counts)

        return {
            "assignments": state["assignments"] + [games_for_round],
            "game_usage": game_usage,
            "player_game_usage": player_game_usage,
            "score": score,
        }

    def _partial_score(
        self,
        game_usage: Counter,
        player_game_usage: dict[int, Counter],
        target_counts: dict[str, int],
    ) -> int:
        score = 0

        for game, count in game_usage.items():
            if count > target_counts[game]:
                score += 10_000 * (count - target_counts[game])

        for counter in player_game_usage.values():
            for game_count in counter.values():
                if game_count == 2:
                    score += 2
                elif game_count == 3:
                    score += 50
                elif game_count >= 4:
                    score += 500

            missing_games = len(self.games) - len(counter)
            score += missing_games * 500

        return score

    def _final_score(self, state: dict, tournament: Tournament) -> int:
        score = state["score"]
        player_game_usage = state["player_game_usage"]

        for player in tournament.players:
            games_played = len(player_game_usage[player.id])
            missing = len(self.games) - games_played
            score += missing * 10_000

        return score

    def _players_in_match(self, match: Match) -> tuple[Player, Player, Player, Player]:
        return (
            match.team1.player1,
            match.team1.player2,
            match.team2.player1,
            match.team2.player2,
        )
