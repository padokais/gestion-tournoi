from collections import Counter, defaultdict
from collections.abc import Generator
from itertools import combinations, permutations

from config import GAMES, GAME_MATCH_COUNTS
from models import Match, Player, Tournament


class _GameCounts(dict):
    """Compteur léger (copie en C) : une clé absente vaut 0 sans être ajoutée."""

    def __missing__(self, key):
        return 0


def _repeat_penalty(count: int) -> int:
    if count >= 4:
        return 500
    return {2: 2, 3: 50}.get(count, 0)


# Variation du score partiel quand un joueur fait un jeu une fois de plus,
# selon le nombre de fois où il l'a déjà fait (au-delà de 3 : plus de variation).
# Le premier passage retire aussi la pénalité de jeu manquant (500).
_PLAY_DELTA = tuple(
    _repeat_penalty(played + 1) - _repeat_penalty(played) - (500 if played == 0 else 0)
    for played in range(4)
)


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
            states = self._next_beam(states, rnd, target_counts, candidate_limit, beam_width)
            if not states:
                raise RuntimeError("Impossible d'affecter les jeux avec les contraintes actuelles.")

        best = min(states, key=lambda s: self._final_score(s, tournament))

        for rnd, games_for_round in zip(tournament.rounds, best["assignments"]):
            for match, game in zip(rnd.matches, games_for_round):
                match.game = game

        return tournament

    def _round_game_candidates(
        self,
        rnd,
        match_ids: list[tuple[int, ...]],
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
            for games_for_round in self._limited_game_orders(match_ids, games, state):
                if self._can_use_games(games_for_round, state["game_usage"], target_counts):
                    candidates.add(games_for_round)

        sorted_candidates = sorted(
            candidates,
            key=lambda games_for_round: self._candidate_score(
                match_ids,
                games_for_round,
                state,
                target_counts,
            )
        )

        for games_for_round in sorted_candidates[:candidate_limit]:
            yield games_for_round

    def _limited_game_orders(
        self,
        match_ids: list[tuple[int, ...]],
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

        orders.add(self._greedy_game_order(match_ids, games_by_need, state, reverse_matches=False))
        orders.add(self._greedy_game_order(match_ids, games_by_need, state, reverse_matches=True))

        return orders

    def _greedy_game_order(
        self,
        match_ids: list[tuple[int, ...]],
        games: tuple[str, ...],
        state: dict,
        reverse_matches: bool,
    ) -> tuple[str, ...]:
        remaining_games = list(games)
        ordered_games = [None] * len(match_ids)
        match_indexes = list(range(len(match_ids)))

        if reverse_matches:
            match_indexes.reverse()

        usage = state["player_game_usage"]
        for match_index in match_indexes:
            # Lire usage[player_id] crée un compteur vide pour un nouveau joueur :
            # le score partiel en tient compte, on garde donc ces lectures telles quelles.
            player_usages = [usage[player_id] for player_id in match_ids[match_index]]
            selected_game = min(
                remaining_games,
                key=lambda game: (
                    sum(player_usage[game] for player_usage in player_usages),
                    state["game_usage"][game],
                    game,
                ),
            )
            ordered_games[match_index] = selected_game
            remaining_games.remove(selected_game)

        return tuple(ordered_games)

    def _candidate_score(
        self,
        match_ids: list[tuple[int, ...]],
        games_for_round: tuple[str, ...],
        state: dict,
        target_counts: dict[str, int],
    ) -> tuple[int, int, int, tuple[str, ...]]:
        game_usage = state["game_usage"]
        player_game_usage = state["player_game_usage"]
        quota_pressure = 0
        player_repetition = 0
        player_missing = 0

        for player_ids, game in zip(match_ids, games_for_round):
            quota_pressure += game_usage[game] - target_counts[game]

            for player_id in player_ids:
                played = player_game_usage[player_id][game]
                if played:
                    player_repetition += played * 10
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
        added: dict[str, int] = {}
        for game in games_for_round:
            added[game] = added.get(game, 0) + 1
            if game_usage[game] + added[game] > target_counts[game]:
                return False

        return True

    def _next_beam(
        self,
        states: list[dict],
        rnd,
        target_counts: dict[str, int],
        candidate_limit: int | None,
        beam_width: int,
    ) -> list[dict]:
        """
        Étend chaque état avec les jeux possibles pour ``rnd`` et garde les
        ``beam_width`` meilleurs. Les candidats sont d'abord seulement notés ;
        seuls les états conservés sont construits (même ordre, mêmes scores).
        """
        # Joueurs de chaque match, calculés une seule fois pour toute la manche.
        match_ids = [tuple(player.id for player in self._players_in_match(match)) for match in rnd.matches]
        scored = []
        for state in states:
            # Les candidats respectent déjà les quotas de jeux.
            for games_for_round in self._round_game_candidates(
                rnd,
                match_ids,
                state,
                target_counts,
                candidate_limit,
            ):
                score = self._assignment_score(state, match_ids, games_for_round, target_counts)
                scored.append((score, state, games_for_round))
        scored.sort(key=lambda item: item[0])
        return [
            self._apply_round_assignment(state, match_ids, games_for_round, target_counts, score)
            for score, state, games_for_round in scored[:beam_width]
        ]

    def _assignment_score(
        self,
        state: dict,
        match_ids: list[tuple[int, ...]],
        games_for_round: tuple[str, ...],
        target_counts: dict[str, int],
    ) -> int:
        """Score qu'aurait l'état après cette manche, sans le construire."""
        get_usage = state["player_game_usage"].get
        score = self._current_partial_score(state, target_counts)
        new_player_penalty = len(self.games) * 500
        play_delta = _PLAY_DELTA
        added: dict[str, int] = {}
        for player_ids, game in zip(match_ids, games_for_round):
            added[game] = added.get(game, 0) + 1
            for player_id in player_ids:
                previous = get_usage(player_id)
                if previous is None:
                    score += new_player_penalty + play_delta[0]
                    continue
                played = previous[game]
                if played < 4:
                    score += play_delta[played]
        for game, count in added.items():
            target = target_counts[game]
            before = state["game_usage"][game]
            score += 10_000 * (max(0, before + count - target) - max(0, before - target))
        return score

    def _apply_round_assignment(
        self,
        state: dict,
        match_ids: list[tuple[int, ...]],
        games_for_round: tuple[str, ...],
        target_counts: dict[str, int],
        score: int,
    ) -> dict:
        parent_usage = state["player_game_usage"]
        game_usage = state["game_usage"].copy()

        # Seuls les compteurs des joueurs de la manche changent : les autres sont
        # partagés avec l'état parent (jamais modifiés en place ensuite).
        player_game_usage = defaultdict(_GameCounts, parent_usage)
        touched: set[int] = set()
        for player_ids, game in zip(match_ids, games_for_round):
            game_usage[game] += 1

            for player_id in player_ids:
                if player_id not in touched:
                    touched.add(player_id)
                    previous = parent_usage.get(player_id)
                    player_game_usage[player_id] = (
                        _GameCounts() if previous is None else _GameCounts(previous)
                    )
                player_game_usage[player_id][game] += 1

        return {
            "assignments": state["assignments"] + [games_for_round],
            "game_usage": game_usage,
            "player_game_usage": player_game_usage,
            "score": score,
            "_partial": (score, len(player_game_usage)),
        }

    def _current_partial_score(self, state: dict, target_counts: dict[str, int]) -> int:
        """
        Score partiel de l'état tel qu'il est maintenant. Les lectures d'un
        joueur absent ajoutent un compteur vide au defaultdict, qui compte comme
        tous les jeux manquants : on en tient compte pour rester exact.
        """
        usage = state["player_game_usage"]
        cached = state.get("_partial")
        if cached is None:
            score = self._partial_score(state["game_usage"], usage, target_counts)
            state["_partial"] = (score, len(usage))
            return score
        score, known_entries = cached
        return score + (len(usage) - known_entries) * len(self.games) * 500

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

    def _players_in_match(self, match: Match) -> tuple[Player, ...]:
        return match.team1.players() + match.team2.players()
