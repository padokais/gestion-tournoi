from itertools import combinations

from models import (
    Player,
    Team
)


class PlanningGenerator:

    def __init__(self, players):

        self.players = players

    def generate_all_pairs(self):

        pairs = []

        for p1, p2 in combinations(self.players, 2):

            pairs.append(
                Team(
                    p1,
                    p2
                )
            )

        return pairs