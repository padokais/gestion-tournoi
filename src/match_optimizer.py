"""
Choix des adversaires de chaque manche : associe les équipes en limitant
les rencontres répétées (recherche exacte si possible, sinon approchée).
"""

from collections import defaultdict

from models import Team, Match, Tournament


class MatchOptimizer:
    EXACT_TEAM_LIMIT = 6

    def __init__(
        self,
        beam_width: int = 500,
        adaptive_beam_width: int = 40,
        adaptive_candidate_limit: int = 40,
        adaptive_branch_width: int = 2,
    ):
        self.beam_width = beam_width
        self.adaptive_beam_width = adaptive_beam_width
        self.adaptive_candidate_limit = adaptive_candidate_limit
        self.adaptive_branch_width = adaptive_branch_width

    def optimize(self, tournament: Tournament) -> Tournament:
        # En dessous du seuil, l'exploration exhaustive reste faisable (≤720 appariements/manche).
        # Au-delà, on bascule sur une recherche heuristique pour rester sous la seconde.
        max_team_count = max((len(rnd.teams) for rnd in tournament.rounds), default=0)
        if max_team_count <= self.EXACT_TEAM_LIMIT:
            return self._optimize_exact(tournament)

        return self._optimize_adaptive(tournament)

    def _optimize_exact(self, tournament: Tournament) -> Tournament:
        # Beam search exhaustif : conserve les `beam_width` meilleurs états globaux
        # après chaque manche, en évaluant toutes les façons d'apparier les équipes.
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
                    opponent_counts = defaultdict(int, state["opponent_counts"])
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

    def _optimize_adaptive(self, tournament: Tournament) -> Tournament:
        # Version heuristique : génère seulement les `adaptive_candidate_limit` meilleurs
        # appariements locaux par état, puis garde les `adaptive_beam_width` meilleurs états.
        states = [
            {
                "round_matches": [],
                "opponent_counts": defaultdict(int),
                "score": 0,
                "max_count": 0,
                "spread": 0,
            }
        ]

        for rnd in tournament.rounds:
            new_states = []

            for state in states:
                possible_matchings = self._generate_limited_matchings(
                    rnd.teams,
                    state["opponent_counts"],
                    self.adaptive_candidate_limit,
                )

                for matching in possible_matchings:
                    opponent_counts = defaultdict(int, state["opponent_counts"])
                    added_score = self._score_matching(matching, opponent_counts)
                    # Maximum et somme des carrés tenus à jour par incrément
                    # (mêmes valeurs que _max_opponent_count / _spread_score).
                    max_count = state["max_count"]
                    spread = state["spread"]

                    for match in matching:
                        for pair in match.opponent_pairs():
                            count = opponent_counts[pair] + 1
                            opponent_counts[pair] = count
                            spread += 2 * count - 1
                            if count > max_count:
                                max_count = count

                    new_states.append(
                        {
                            "round_matches": state["round_matches"] + [matching],
                            "opponent_counts": opponent_counts,
                            "score": state["score"] + added_score,
                            "max_count": max_count,
                            "spread": spread,
                        }
                    )

            new_states.sort(key=lambda s: (s["max_count"], s["score"], s["spread"]))
            states = new_states[: self.adaptive_beam_width]

        best = states[0]

        for rnd, matches in zip(tournament.rounds, best["round_matches"]):
            rnd.matches = matches

        return tournament

    def _generate_matchings(self, teams: list[Team]) -> list[list[Match]]:
        """
        Génère toutes les façons d'apparier les équipes en matchs.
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

    def _generate_limited_matchings(
        self,
        teams: list[Team],
        opponent_counts: dict[tuple[int, int], int],
        limit: int,
    ) -> list[list[Match]]:
        matchings = []

        def search(remaining_teams: list[Team], current_matching: list[Match]) -> None:
            if len(matchings) >= limit:
                return

            if not remaining_teams:
                matchings.append(current_matching[:])
                return

            first = remaining_teams[0]
            candidates = []

            for index in range(1, len(remaining_teams)):
                second = remaining_teams[index]
                match = Match(first, second)
                candidates.append(
                    (
                        self._score_matching([match], opponent_counts),
                        match,
                        remaining_teams[1:index] + remaining_teams[index + 1 :],
                    )
                )

            candidates.sort(key=lambda candidate: (candidate[0], candidate[1].team2.ids()))

            for _score, match, next_remaining_teams in candidates[: self.adaptive_branch_width]:
                current_matching.append(match)
                search(next_remaining_teams, current_matching)
                current_matching.pop()

        search(teams, [])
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
