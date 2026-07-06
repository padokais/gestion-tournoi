import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from config import PLAYERS, TOURNAMENT_ROUNDS
from models import Player
from planning_generator import PlanningGenerator


@pytest.fixture(scope="session")
def tournament():
    players = [
        Player(id=i, name=name.strip())
        for i, name in enumerate(PLAYERS)
    ]
    return PlanningGenerator(players, round_count=TOURNAMENT_ROUNDS).generate_tournament()
