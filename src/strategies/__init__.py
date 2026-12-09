"""
Stratégies de génération : choisit celle du mode demandé (badminton ou jeux insolites).
"""

from strategies.badminton import BadmintonStrategy
from strategies.base import TournamentStrategy
from strategies.jeux_insolites import JeuxInsolitesStrategy


def get_strategy(mode: str) -> TournamentStrategy:
    strategies = {
        "jeux_insolites": JeuxInsolitesStrategy,
        "badminton": BadmintonStrategy,
    }

    try:
        strategy_class = strategies[mode]
    except KeyError as exc:
        raise ValueError(f'Le mode de tournoi "{mode}" est inconnu.') from exc

    return strategy_class()


__all__ = [
    "BadmintonStrategy",
    "JeuxInsolitesStrategy",
    "TournamentStrategy",
    "get_strategy",
]
