import pytest

from models import Player
from strategies import BadmintonStrategy, JeuxInsolitesStrategy, get_strategy


def test_jeux_insolites_mode_uses_current_generator(monkeypatch):
    players = [Player(id=index, name=f"Joueur {index + 1}") for index in range(8)]
    expected_tournament = object()
    received_arguments = {}

    class FakePlanningGenerator:
        def __init__(self, generated_players, round_count=None, absences=None):
            received_arguments.update(
                players=generated_players,
                round_count=round_count,
                absences=absences,
            )

        def generate_tournament(self):
            return expected_tournament

    monkeypatch.setattr(
        "strategies.jeux_insolites.PlanningGenerator",
        FakePlanningGenerator,
    )

    strategy = get_strategy("jeux_insolites")
    tournament = strategy.generate_tournament(
        players,
        round_count=5,
        absences=[{"joueur": "Joueur 1", "manches": [2]}],
    )

    assert isinstance(strategy, JeuxInsolitesStrategy)
    assert tournament is expected_tournament
    assert received_arguments == {
        "players": players,
        "round_count": 5,
        "absences": [{"joueur": "Joueur 1", "manches": [2]}],
    }


def test_unknown_mode_raises_explicit_error():
    with pytest.raises(ValueError, match='Le mode de tournoi "inconnu" est inconnu'):
        get_strategy("inconnu")


def test_badminton_mode_is_recognized_but_not_implemented():
    strategy = get_strategy("badminton")

    assert isinstance(strategy, BadmintonStrategy)
    with pytest.raises(
        NotImplementedError,
        match=(
            "La configuration badminton est reconnue, "
            "mais le générateur badminton arrivera dans une prochaine release"
        ),
    ):
        strategy.generate_tournament([])
