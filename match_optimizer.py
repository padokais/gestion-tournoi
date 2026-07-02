from collections import defaultdict
from copy import deepcopy
from itertools import combinations

from models import Team, Match, Round, Tournament


class MatchOptimizer:
    def __init__(self, beam_width: int = 500):
        self.beam_width = beam_width

    def optimize(self, tournament: Tournament) -> Tournament:
        """
        Transforme les 6 équipes de chaque manche en 3 matchs.
        Objectif : limiter les répétitions d'adversaires.
        """

        states = [
            {
                "round_matches": [],
                "opponent_counts": defaultdict(int),
                "score": 0,
            }
        ]

        for rnd in tournament.rounds:
            possible_matchings = self._generate_matchings(rnd.teams)
            new_states = []

            for state in states:
                for matching in possible_matchings:
                    opponent_counts = deepcopy(state["opponent_counts"])
                    added_score = self._score_matching(matching, opponent_counts)

                    for match in matching:
                        for pair in match.opponent_pairs():
                            opponent_counts[pair] += 1

                    new_states.append(
                        {
                            "round_matches": state["round_matches"] + [matching],
                            "opponent_counts": opponent_counts,
                            "score": state["score"] + added_score,
                        }
                    )

            new_states.sort(
                key=lambda s: (
                    self._max_opponent_count(s["opponent_counts"]),
                    s["score"],
                    self._spread_score(s["opponent_counts"]),
                )
            )

            states = new_states[: self.beam_width]

        best = states[0]

        for rnd, matches in zip(tournament.rounds, best["round_matches"]):
            rnd.matches = matches

        return tournament

    def _generate_matchings(self, teams: list[Team]) -> list[list[Match]]:
        """
        Génère les 15 façons d'apparier 6 équipes en 3 matchs.
        """

        if len(teams) == 0:
            return [[]]

        first = teams[0]
        matchings = []

        for i in range(1, len(teams)):
            second = teams[i]

            remaining = teams[1:i] + teams[i + 1 :]

            for sub_matching in self._generate_matchings(remaining):
                matchings.append(
                    [Match(first, second)] + sub_matching
                )

        return matchings

    def _score_matching(
        self,
        matching: list[Match],
        opponent_counts: dict[tuple[int, int], int],
    ) -> int:
        score = 0

        for match in matching:
            for pair in match.opponent_pairs():
                current = opponent_counts[pair]

                # Pénalité progressive :
                # 1ère rencontre = 0
                # 2ème = faible
                # 3ème = moyenne
                # 4ème+ = très forte
                if current == 0:
                    score += 0
                elif current == 1:
                    score += 1
                elif current == 2:
                    score += 10
                else:
                    score += 100 * current

        return score

    def _max_opponent_count(
        self,
        opponent_counts: dict[tuple[int, int], int],
    ) -> int:
        if not opponent_counts:
            return 0

        return max(opponent_counts.values())

    def _spread_score(
        self,
        opponent_counts: dict[tuple[int, int], int],
    ) -> int:
        return sum(v * v for v in opponent_counts.values())