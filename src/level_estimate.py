"""
Niveau estimé des joueurs inconnus (sans niveau saisi) en rotation continue.

Les joueurs dont l'organisateur a donné le niveau servent de repères et ne
bougent jamais. Un inconnu part intermédiaire, puis monte ou descend selon ses
victoires et défaites, en tenant compte du niveau de ses partenaires et de ses
adversaires : gagner avec un débutant contre deux confirmés en dit beaucoup,
gagner avec un confirmé contre deux débutants presque rien.

Modèle : l'équipe 1 gagne avec la probabilité sigmoïde(K × (total 1 − total 2)),
K étant calé sur le tournoi du 13/12 (un niveau d'écart : 83 % de victoires).
Le niveau d'un inconnu ne change qu'une fois l'écart net (plus d'un demi-niveau).
"""

from __future__ import annotations

import math

LEVEL_WIN_RATE = 0.83
K = math.log(LEVEL_WIN_RATE / (1 - LEVEL_WIN_RATE))
# Écart type a priori d'un inconnu autour d'intermédiaire, en niveaux.
PRIOR_SPREAD = 1.0
MIN_LEVEL, MAX_LEVEL = 1, 3
LEVEL_LABELS = {1: "débutant", 2: "intermédiaire", 3: "confirmé"}
_ITERATIONS = 40

Match = tuple[tuple[int, ...], tuple[int, ...], int]  # (équipe 1, équipe 2, vainqueur 1 ou 2)


def estimate_levels(levels: dict[int, int], unknown: set[int], matches: list[Match]) -> dict[int, int]:
    """Niveau de chaque joueur : celui saisi pour les connus, estimé pour les ``unknown``."""
    shift = _level_shifts(levels, unknown, matches)
    return {
        player_id: min(MAX_LEVEL, max(MIN_LEVEL, level + round(shift.get(player_id, 0.0))))
        for player_id, level in levels.items()
    }


def _level_shifts(levels: dict[int, int], unknown: set[int], matches: list[Match]) -> dict[int, float]:
    """Écart au niveau de départ le plus probable, pour chaque inconnu (Newton diagonal)."""
    shift = {player_id: 0.0 for player_id in unknown}
    useful = [match for match in matches if any(player_id in shift for player_id in match[0] + match[1])]
    if not useful:
        return shift
    precision = 1 / PRIOR_SPREAD ** 2
    for _ in range(_ITERATIONS):
        gradient = {player_id: -value * precision for player_id, value in shift.items()}
        curvature = dict.fromkeys(shift, precision)
        for team1, team2, winner in useful:
            gap = sum(levels[p] + shift.get(p, 0.0) for p in team1) - sum(levels[p] + shift.get(p, 0.0) for p in team2)
            expected = 1 / (1 + math.exp(-K * gap))
            surprise = K * ((1.0 if winner == 1 else 0.0) - expected)
            weight = K * K * expected * (1 - expected)
            for sign, team in ((1, team1), (-1, team2)):
                for player_id in team:
                    if player_id in shift:
                        gradient[player_id] += sign * surprise
                        curvature[player_id] += weight
        for player_id in shift:
            shift[player_id] += gradient[player_id] / curvature[player_id]
    return shift
