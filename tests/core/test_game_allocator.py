from collections import Counter

import pytest

from game_allocator import GameAllocator
from models import Player, Team, Match, Round, Tournament


def make_players(count: int) -> list[Player]:
    return [Player(id=i, name=f"J{i}") for i in range(1, count + 1)]


def make_tournament(player_count: int, round_count: int, matches_per_round: int) -> Tournament:
    players = make_players(player_count)
    rounds = []
    for r in range(round_count):
        teams_pool = [
            Team(players[(r * matches_per_round * 2 + i * 2) % player_count],
                 players[(r * matches_per_round * 2 + i * 2 + 1) % player_count])
            for i in range(matches_per_round)
        ]
        matches = [Match(teams_pool[i], teams_pool[(i + 1) % matches_per_round]) for i in range(matches_per_round)]
        rounds.append(Round(number=r + 1, teams=teams_pool, matches=matches))
    return Tournament(players=players, rounds=rounds)


GAMES = ["Jeu A", "Jeu B", "Jeu C"]
GAME_COUNTS = {"Jeu A": 2, "Jeu B": 2, "Jeu C": 2}  # 6 matches total


# --- _target_game_counts ---

def test_target_game_counts_uses_configured_quotas():
    allocator = GameAllocator(games=GAMES, game_match_counts=GAME_COUNTS)
    tournament = make_tournament(8, 3, 2)
    targets = allocator._target_game_counts(tournament)
    assert targets == GAME_COUNTS


def test_target_game_counts_falls_back_to_balanced_when_quota_mismatch():
    # Total matches = 9, but quotas sum to 6 → falls back to balanced
    allocator = GameAllocator(games=GAMES, game_match_counts=GAME_COUNTS)
    tournament = make_tournament(8, 3, 3)
    targets = allocator._target_game_counts(tournament)
    assert sum(targets.values()) == 9
    assert max(targets.values()) - min(targets.values()) <= 1


def test_target_game_counts_raises_on_missing_game():
    incomplete_counts = {"Jeu A": 2, "Jeu B": 2}  # Jeu C missing
    allocator = GameAllocator(games=GAMES, game_match_counts=incomplete_counts)
    tournament = make_tournament(8, 2, 2)
    with pytest.raises(ValueError, match="Jeu C"):
        allocator._target_game_counts(tournament)


def test_target_game_counts_raises_on_unknown_game():
    extra_counts = {**GAME_COUNTS, "Jeu D": 1}
    allocator = GameAllocator(games=GAMES, game_match_counts=extra_counts)
    tournament = make_tournament(8, 3, 2)
    with pytest.raises(ValueError, match="Jeu D"):
        allocator._target_game_counts(tournament)


# --- assign_games: quota enforcement ---

def test_assign_games_respects_quotas():
    allocator = GameAllocator(games=GAMES, game_match_counts=GAME_COUNTS)
    tournament = make_tournament(8, 3, 2)
    result = allocator.assign_games(tournament)
    game_counts = Counter(
        match.game
        for rnd in result.rounds
        for match in rnd.matches
    )
    assert game_counts == Counter(GAME_COUNTS)


def test_assign_games_all_matches_have_a_game():
    allocator = GameAllocator(games=GAMES, game_match_counts=GAME_COUNTS)
    tournament = make_tournament(8, 3, 2)
    result = allocator.assign_games(tournament)
    for rnd in result.rounds:
        for match in rnd.matches:
            assert match.game in GAMES


def test_assign_games_balances_across_players():
    # With enough rounds, each player should play each game at least once
    games = ["Jeu A", "Jeu B"]
    game_counts = {"Jeu A": 3, "Jeu B": 3}
    players = make_players(4)
    # Build tournament where same 2 teams always play
    teams = [Team(players[0], players[1]), Team(players[2], players[3])]
    rounds = [
        Round(number=r + 1, teams=teams, matches=[Match(teams[0], teams[1])])
        for r in range(6)
    ]
    tournament = Tournament(players=players, rounds=rounds)
    allocator = GameAllocator(games=games, game_match_counts=game_counts)
    result = allocator.assign_games(tournament)
    # Each team plays each game exactly 3 times
    game_usage = Counter(match.game for rnd in result.rounds for match in rnd.matches)
    assert game_usage["Jeu A"] == 3
    assert game_usage["Jeu B"] == 3


# --- _balanced_target_counts ---

def test_balanced_target_counts_divides_evenly():
    allocator = GameAllocator(games=["A", "B", "C"])
    result = allocator._balanced_target_counts(9)
    assert result == {"A": 3, "B": 3, "C": 3}


def test_balanced_target_counts_handles_remainder():
    allocator = GameAllocator(games=["A", "B", "C"])
    result = allocator._balanced_target_counts(10)
    assert sum(result.values()) == 10
    assert max(result.values()) - min(result.values()) == 1


# --- _can_use_games ---

def test_can_use_games_allows_within_quota():
    allocator = GameAllocator(games=GAMES, game_match_counts=GAME_COUNTS)
    usage = Counter({"Jeu A": 1, "Jeu B": 0, "Jeu C": 0})
    assert allocator._can_use_games(("Jeu A",), usage, GAME_COUNTS) is True


def test_can_use_games_blocks_over_quota():
    allocator = GameAllocator(games=GAMES, game_match_counts=GAME_COUNTS)
    usage = Counter({"Jeu A": 2, "Jeu B": 0, "Jeu C": 0})
    assert allocator._can_use_games(("Jeu A",), usage, GAME_COUNTS) is False
