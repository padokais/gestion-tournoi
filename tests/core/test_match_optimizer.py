from collections import defaultdict

import pytest

from match_optimizer import MatchOptimizer
from models import Player, Team, Match, Round, Tournament


def make_players(count: int) -> list[Player]:
    return [Player(id=i, name=f"J{i}") for i in range(1, count + 1)]


def make_teams(players: list[Player]) -> list[Team]:
    return [Team(players[i], players[i + 1]) for i in range(0, len(players), 2)]


def make_tournament(teams_per_round: list[list[Team]]) -> Tournament:
    players = list({p for teams in teams_per_round for t in teams for p in t.players()})
    rounds = [Round(number=i + 1, teams=teams) for i, teams in enumerate(teams_per_round)]
    return Tournament(players=players, rounds=rounds)


def opponent_pairs(tournament: Tournament) -> list[tuple]:
    pairs = []
    for rnd in tournament.rounds:
        for match in rnd.matches:
            for pair in match.opponent_pairs():
                pairs.append(pair)
    return pairs


# --- _generate_matchings ---

def test_generate_matchings_two_teams():
    players = make_players(4)
    teams = make_teams(players)
    optimizer = MatchOptimizer()
    matchings = optimizer._generate_matchings(teams)
    assert len(matchings) == 1
    assert len(matchings[0]) == 1


def test_generate_matchings_four_teams():
    players = make_players(8)
    teams = make_teams(players)
    optimizer = MatchOptimizer()
    matchings = optimizer._generate_matchings(teams)
    # 4 teams: 3 possible pairings (C(4,2)/2 = 3)
    assert len(matchings) == 3
    for matching in matchings:
        assert len(matching) == 2


def test_generate_matchings_six_teams():
    players = make_players(12)
    teams = make_teams(players)
    optimizer = MatchOptimizer()
    matchings = optimizer._generate_matchings(teams)
    # 6 teams: 15 possible pairings
    assert len(matchings) == 15
    for matching in matchings:
        assert len(matching) == 3


# --- optimize: no repeated opponents ---

def test_exact_optimizer_avoids_repeated_opponents():
    players = make_players(8)
    teams = make_teams(players)
    # 3 rounds with the same 4 teams → optimizer should spread opponents
    tournament = make_tournament([teams[:], teams[:], teams[:]])
    optimizer = MatchOptimizer()
    result = optimizer.optimize(tournament)
    pairs = opponent_pairs(result)
    pair_counts = defaultdict(int)
    for pair in pairs:
        pair_counts[pair] += 1
    # With 4 teams over 3 rounds, some repetition is unavoidable,
    # but no pair should meet more than twice
    assert max(pair_counts.values()) <= 2


def test_exact_optimizer_assigns_matches_to_all_rounds():
    players = make_players(8)
    teams = make_teams(players)
    tournament = make_tournament([teams[:], teams[:]])
    optimizer = MatchOptimizer()
    result = optimizer.optimize(tournament)
    for rnd in result.rounds:
        assert len(rnd.matches) == 2


def test_adaptive_optimizer_assigns_matches_for_large_tournament():
    players = make_players(16)
    teams = make_teams(players)
    tournament = make_tournament([teams[:], teams[:], teams[:]])
    optimizer = MatchOptimizer()
    result = optimizer.optimize(tournament)
    for rnd in result.rounds:
        assert len(rnd.matches) == 4


def test_adaptive_optimizer_avoids_repeated_opponents():
    players = make_players(16)
    teams = make_teams(players)
    tournament = make_tournament([teams[:], teams[:], teams[:]])
    optimizer = MatchOptimizer()
    result = optimizer.optimize(tournament)
    pairs = opponent_pairs(result)
    pair_counts = defaultdict(int)
    for pair in pairs:
        pair_counts[pair] += 1
    assert max(pair_counts.values()) <= 2


# --- _score_matching ---

def test_score_first_encounter_is_zero():
    players = make_players(4)
    teams = make_teams(players)
    match = Match(teams[0], teams[1])
    optimizer = MatchOptimizer()
    score = optimizer._score_matching([match], defaultdict(int))
    assert score == 0


def test_score_second_encounter_has_penalty():
    players = make_players(4)
    teams = make_teams(players)
    match = Match(teams[0], teams[1])
    optimizer = MatchOptimizer()
    # Pre-fill opponent counts as if they already met once
    counts = defaultdict(int)
    for pair in match.opponent_pairs():
        counts[pair] = 1
    score = optimizer._score_matching([match], counts)
    assert score > 0


def test_score_increases_with_repetitions():
    players = make_players(4)
    teams = make_teams(players)
    match = Match(teams[0], teams[1])
    optimizer = MatchOptimizer()

    scores = []
    for repetition in range(4):
        counts = defaultdict(int)
        for pair in match.opponent_pairs():
            counts[pair] = repetition
        scores.append(optimizer._score_matching([match], counts))

    assert scores == sorted(scores), "Score should be non-decreasing with repetitions"
    assert scores[0] == 0
    assert scores[1] < scores[2] < scores[3]
