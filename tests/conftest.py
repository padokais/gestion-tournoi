import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import pytest

from config import DEFAULT_GAMES, DEFAULT_PLAYERS, game_match_counts_for
from game_allocator import GameAllocator
from models import Player
from planning_generator import PlanningGenerator


@pytest.fixture(scope="session")
def tournament():
    players = [
        Player(id=i, name=name.strip())
        for i, name in enumerate(DEFAULT_PLAYERS)
    ]
    game_match_counts = game_match_counts_for(
        len(players),
        DEFAULT_GAMES,
    )
    return PlanningGenerator(
        players,
        game_allocator=GameAllocator(DEFAULT_GAMES, game_match_counts),
    ).generate_tournament()
