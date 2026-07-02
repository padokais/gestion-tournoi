import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from config import NB_PLAYERS
from models import Player
from planning_generator import PlanningGenerator


@pytest.fixture(scope="session")
def tournament():
    players = [
        Player(id=i, name=f"Joueur {i + 1}")
        for i in range(NB_PLAYERS)
    ]
    return PlanningGenerator(players).generate_tournament()