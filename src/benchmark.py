"""
Mesure de performance du générateur de jeux insolites (de 8 à 28 joueurs) :
temps de chaque étape et qualité du planning obtenu.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from time import perf_counter

from config import manches_par_tournoi, matchs_par_manche
from game_allocator import GameAllocator
from match_optimizer import MatchOptimizer
from models import Player, Tournament
from planning_generator import PlanningGenerator


PLAYER_COUNTS = [8, 10, 11, 12, 14, 16, 20, 24, 28]
BENCHMARK_GAMES = [
    "Jeu 1",
    "Jeu 2",
    "Jeu 3",
    "Jeu 4",
    "Jeu 5",
    "Jeu 6",
    "Jeu 7",
]


@dataclass(frozen=True)
class BenchmarkResult:
    player_count: int
    total_time: float
    rounds_time: float
    match_optimizer_time: float
    game_allocator_time: float
    duplicated_pairs: int
    max_opponent_repetition: int
    rest_distribution: str
    game_distribution: str


def run_benchmark(player_counts: list[int] | None = None) -> list[BenchmarkResult]:
    return [
        benchmark_player_count(player_count)
        for player_count in (player_counts or PLAYER_COUNTS)
    ]


def benchmark_player_count(player_count: int) -> BenchmarkResult:
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(player_count)
    ]
    games = BENCHMARK_GAMES[:]
    game_match_counts = _balanced_game_match_counts(player_count, games)
    generator = PlanningGenerator(
        players,
        match_optimizer=MatchOptimizer(),
        game_allocator=GameAllocator(games=games, game_match_counts=game_match_counts),
    )

    total_start = perf_counter()

    start = perf_counter()
    tournament = generator.generate_rounds()
    rounds_time = perf_counter() - start

    start = perf_counter()
    tournament = generator.match_optimizer.optimize(tournament)
    match_optimizer_time = perf_counter() - start

    start = perf_counter()
    tournament = generator.game_allocator.assign_games(tournament)
    game_allocator_time = perf_counter() - start

    total_time = perf_counter() - total_start

    return BenchmarkResult(
        player_count=player_count,
        total_time=total_time,
        rounds_time=rounds_time,
        match_optimizer_time=match_optimizer_time,
        game_allocator_time=game_allocator_time,
        duplicated_pairs=_duplicated_pair_count(tournament),
        max_opponent_repetition=_max_opponent_repetition(tournament),
        rest_distribution=_rest_distribution(tournament),
        game_distribution=_game_distribution(tournament),
    )


def print_report(results: list[BenchmarkResult]) -> None:
    headers = [
        "Joueurs",
        "Total",
        "Rondes",
        "MatchOpt",
        "GameAlloc",
        "Binômes rép.",
        "Max adv.",
        "Repos",
        "Jeux",
    ]
    rows = [
        [
            str(result.player_count),
            f"{result.total_time:.2f}s",
            f"{result.rounds_time:.2f}s",
            f"{result.match_optimizer_time:.2f}s",
            f"{result.game_allocator_time:.2f}s",
            str(result.duplicated_pairs),
            str(result.max_opponent_repetition),
            result.rest_distribution,
            result.game_distribution,
        ]
        for result in results
    ]
    widths = [
        max(len(row[index]) for row in [headers, *rows])
        for index in range(len(headers))
    ]

    print(" | ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("-+-".join("-" * width for width in widths))

    for row in rows:
        print(" | ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def _balanced_game_match_counts(player_count: int, games: list[str]) -> dict[str, int]:
    total_matches = manches_par_tournoi(player_count) * matchs_par_manche(player_count)
    base_count = total_matches // len(games)
    extra_matches = total_matches % len(games)

    return {
        game: base_count + (1 if index < extra_matches else 0)
        for index, game in enumerate(games)
    }


def _duplicated_pair_count(tournament: Tournament) -> int:
    pair_counter = Counter(
        team.ids()
        for rnd in tournament.rounds
        for team in rnd.teams
    )
    return sum(count - 1 for count in pair_counter.values() if count > 1)


def _max_opponent_repetition(tournament: Tournament) -> int:
    opponent_counter = Counter(
        pair
        for rnd in tournament.rounds
        for match in rnd.matches
        for pair in match.opponent_pairs()
    )
    return max(opponent_counter.values(), default=0)


def _rest_distribution(tournament: Tournament) -> str:
    rest_counter = Counter(
        player.id
        for rnd in tournament.rounds
        for player in rnd.resting_players
    )
    counts = [rest_counter[player.id] for player in tournament.players]
    return f"{min(counts)}-{max(counts)}"


def _game_distribution(tournament: Tournament) -> str:
    game_counter = Counter(
        match.game
        for rnd in tournament.rounds
        for match in rnd.matches
    )
    counts = game_counter.values()
    return f"{min(counts)}-{max(counts)}"


if __name__ == "__main__":
    print_report(run_benchmark())
