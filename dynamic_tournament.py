from collections import Counter
from dataclasses import dataclass, field

from models import Match, Round, Tournament


PairKey = tuple[int, int]
MatchKey = tuple[int, int]


@dataclass
class TournamentState:
    played_rounds: list[Round] = field(default_factory=list)
    known_results: dict[MatchKey, int] = field(default_factory=dict)
    partner_counts: Counter[PairKey] = field(default_factory=Counter)
    opponent_counts: Counter[PairKey] = field(default_factory=Counter)
    rest_counts: Counter[int] = field(default_factory=Counter)
    player_game_counts: dict[int, Counter[str]] = field(default_factory=dict)


def state_from_tournament(tournament: Tournament) -> TournamentState:
    return TournamentState(
        played_rounds=list(tournament.rounds),
        known_results=count_known_results(tournament),
        partner_counts=count_partners(tournament),
        opponent_counts=count_adversaries(tournament),
        rest_counts=count_rests(tournament),
        player_game_counts=count_games(tournament),
    )


def count_partners(tournament: Tournament) -> Counter[PairKey]:
    counts: Counter[PairKey] = Counter()
    for rnd in tournament.rounds:
        for team in rnd.teams:
            counts[team.ids()] += 1
    return counts


def count_adversaries(tournament: Tournament) -> Counter[PairKey]:
    counts: Counter[PairKey] = Counter()
    for rnd in tournament.rounds:
        for match in rnd.matches:
            for pair in match.opponent_pairs():
                counts[pair] += 1
    return counts


def count_rests(tournament: Tournament) -> Counter[int]:
    counts: Counter[int] = Counter()
    for rnd in tournament.rounds:
        for player in rnd.resting_players:
            counts[player.id] += 1
    return counts


def count_games(tournament: Tournament) -> dict[int, Counter[str]]:
    counts: dict[int, Counter[str]] = {
        player.id: Counter() for player in tournament.players
    }
    for rnd in tournament.rounds:
        for match in rnd.matches:
            if not match.game:
                continue
            for player_id in _match_player_ids(match):
                counts.setdefault(player_id, Counter())[match.game] += 1
    return counts


def count_known_results(tournament: Tournament) -> dict[MatchKey, int]:
    results: dict[MatchKey, int] = {}
    for rnd in tournament.rounds:
        for match_index, match in enumerate(rnd.matches, start=1):
            if match.winner is not None:
                results[(rnd.number, match_index)] = match.winner
    return results


def _match_player_ids(match: Match) -> tuple[int, int, int, int]:
    return (
        match.team1.player1.id,
        match.team1.player2.id,
        match.team2.player1.id,
        match.team2.player2.id,
    )
