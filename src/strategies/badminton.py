"""
Stratégie badminton : manches générées une à une selon les résultats
(partenaires variés, niveaux équilibrés, adversaires peu répétés).
"""

import random
from collections import Counter

from models import Match, Player, Round, Team, Tournament
from strategies.base import TournamentStrategy
from type_utils import is_int


class BadmintonStrategy(TournamentStrategy):
    def generate_tournament(
        self,
        players: list[Player],
        *,
        round_count: int | None = None,
        absences: list[dict] | None = None,
        courts: int | None = None,
        games: list[str] | None = None,
        game_match_counts: dict[str, int] | None = None,
        match_count: int | None = None,
        seed_by_level: bool = False,
    ) -> Tournament:
        if not is_int(courts) or courts <= 0:
            raise ValueError(
                "Le nombre de terrains doit être un entier strictement positif."
            )

        absent_names = {
            str(absence.get("joueur", "")).strip()
            for absence in (absences or [])
            if 1 in (absence.get("manches") or [])
        }
        absent_players = [
            player for player in players if player.name in absent_names
        ]
        available_players = [
            player for player in players if player.name not in absent_names
        ]
        if len(available_players) < 4:
            raise ValueError(
                "La manche 1 ne peut pas être organisée : "
                f"seulement {len(available_players)} joueurs sont disponibles."
            )
        selected_match_count = self._selected_match_count(
            courts,
            len(available_players),
            match_count,
        )
        active_player_count = selected_match_count * 4
        arranged = self._arrange_for_first_round(available_players, seed_by_level)
        active_players = arranged[:active_player_count]
        active_player_ids = {player.id for player in active_players}
        resting_players = [
            player for player in available_players if player.id not in active_player_ids
        ]

        teams = [
            Team(active_players[index], active_players[index + 1])
            for index in range(0, active_player_count, 2)
        ]
        matches = [
            Match(
                teams[index],
                teams[index + 1],
                game="Badminton",
                court=index // 2 + 1,
            )
            for index in range(0, len(teams), 2)
        ]
        first_round = Round(
            number=1,
            teams=teams,
            matches=matches,
            resting_players=resting_players,
            absent_players=absent_players,
        )

        return Tournament(
            players=players,
            rounds=[first_round],
            mode="badminton",
            courts=courts,
            absences=absences or [],
        )

    def generate_next_round(
        self,
        tournament: Tournament,
        state,
        *,
        courts: int | None = None,
        match_count: int | None = None,
    ) -> Round:
        selected_courts = tournament.courts if courts is None else courts
        if not is_int(selected_courts) or selected_courts <= 0:
            raise ValueError(
                "Le nombre de terrains doit être un entier strictement positif."
            )

        round_number = len(state.played_rounds) + 1
        absent_names = self._absent_names_for_round(tournament.absences, round_number)
        available_players = [
            player for player in tournament.players if player.name not in absent_names
        ]
        absent_players = [
            player for player in tournament.players if player.name in absent_names
        ]
        if len(available_players) < 4:
            raise ValueError(
                f"La manche {round_number} ne peut pas être organisée : "
                f"seulement {len(available_players)} joueurs sont disponibles."
            )
        selected_match_count = self._selected_match_count(
            selected_courts,
            len(available_players),
            match_count,
        )
        active_player_count = selected_match_count * 4
        played_counts = self._player_match_counts(state.played_rounds)
        last_resting_ids = {
            player.id
            for player in (state.played_rounds[-1].resting_players if state.played_rounds else [])
        }
        ordered_players = sorted(
            available_players,
            key=lambda player: (
                0 if player.id in last_resting_ids else 1,
                played_counts[player.id],
                -state.rest_counts[player.id],
                player.id,
            ),
        )
        active_players = ordered_players[:active_player_count]
        active_ids = {player.id for player in active_players}
        resting_players = [
            player for player in available_players if player.id not in active_ids
        ]
        levels = self._player_levels(state.played_rounds)
        previous_outcomes = self._previous_round_outcomes(
            state.played_rounds,
            tournament.players,
        )
        teams = self._build_teams(
            active_players,
            state.partner_counts,
            levels,
            previous_outcomes,
        )
        matches = self._build_matches(
            teams,
            state.opponent_counts,
            levels,
        )

        for court, match in enumerate(matches, start=1):
            match.court = court

        return Round(
            number=round_number,
            teams=teams,
            matches=matches,
            resting_players=resting_players,
            absent_players=absent_players,
        )

    @staticmethod
    def _arrange_for_first_round(
        players: list[Player],
        seed_by_level: bool,
    ) -> list[Player]:
        if seed_by_level and any(p.level is not None for p in players):
            by_level: dict[int, list[Player]] = {}
            for p in players:
                lvl = p.level if p.level is not None else 2
                by_level.setdefault(lvl, []).append(p)
            ordered: list[Player] = []
            for lvl in sorted(by_level.keys()):
                group = by_level[lvl]
                random.shuffle(group)
                ordered.extend(group)
            # Serpentine interleave: pair weakest with strongest
            result: list[Player] = []
            lo, hi = 0, len(ordered) - 1
            while lo <= hi:
                result.append(ordered[lo])
                if lo != hi:
                    result.append(ordered[hi])
                lo += 1
                hi -= 1
            return result
        shuffled = list(players)
        random.shuffle(shuffled)
        return shuffled

    def _player_levels(self, rounds: list[Round]) -> Counter[int]:
        levels: Counter[int] = Counter()
        for rnd in rounds:
            for match in rnd.matches:
                if match.winner not in (1, 2):
                    continue
                winning_team = match.team1 if match.winner == 1 else match.team2
                losing_team = match.team2 if match.winner == 1 else match.team1
                for player in winning_team.players():
                    levels[player.id] += 1
                for player in losing_team.players():
                    levels[player.id] -= 1
        return levels

    def _previous_round_outcomes(
        self,
        rounds: list[Round],
        players: list[Player],
    ) -> dict[int, int]:
        outcomes = {player.id: 0 for player in players}
        if not rounds:
            return outcomes

        for match in rounds[-1].matches:
            if match.winner not in (1, 2):
                continue
            winning_team = match.team1 if match.winner == 1 else match.team2
            losing_team = match.team2 if match.winner == 1 else match.team1
            for player in winning_team.players():
                outcomes[player.id] = 1
            for player in losing_team.players():
                outcomes[player.id] = -1
        return outcomes

    def _build_teams(
        self,
        players: list[Player],
        partner_counts,
        levels: Counter[int],
        previous_outcomes: dict[int, int],
    ) -> list[Team]:
        remaining = list(players)
        teams = []

        while remaining:
            player = min(
                remaining,
                key=lambda candidate: (
                    previous_outcomes[candidate.id] == 0,
                    candidate.id,
                ),
            )
            remaining.remove(player)
            partner = min(
                remaining,
                key=lambda candidate: (
                    self._outcome_pair_penalty(
                        previous_outcomes[player.id],
                        previous_outcomes[candidate.id],
                    ),
                    partner_counts[tuple(sorted((player.id, candidate.id)))],
                    abs(levels[player.id] - levels[candidate.id]),
                    candidate.id,
                ),
            )
            remaining.remove(partner)
            teams.append(Team(player, partner))

        return teams

    def _build_matches(
        self,
        teams: list[Team],
        opponent_counts,
        levels: Counter[int],
    ) -> list[Match]:
        remaining = list(teams)
        matches = []

        while remaining:
            team = remaining.pop(0)
            opponent = min(
                remaining,
                key=lambda candidate: (
                    self._opponent_repetition_score(
                        team,
                        candidate,
                        opponent_counts,
                    ),
                    abs(
                        self._team_level(team, levels)
                        - self._team_level(candidate, levels)
                    ),
                    candidate.ids(),
                ),
            )
            remaining.remove(opponent)
            matches.append(Match(team, opponent, game="Badminton"))

        return matches

    @staticmethod
    def _outcome_pair_penalty(first_outcome: int, second_outcome: int) -> int:
        if first_outcome * second_outcome == -1:
            return 0
        if first_outcome == 0 or second_outcome == 0:
            return 1
        return 2

    @staticmethod
    def _opponent_repetition_score(team1, team2, opponent_counts) -> tuple[int, int]:
        repetitions = [
            opponent_counts[tuple(sorted((player1.id, player2.id)))]
            for player1 in team1.players()
            for player2 in team2.players()
        ]
        return max(repetitions, default=0), sum(repetitions)

    @staticmethod
    def _team_level(team: Team, levels: Counter[int]) -> int:
        return sum(levels[player.id] for player in team.players())

    @staticmethod
    def _selected_match_count(
        courts: int,
        available_player_count: int,
        match_count: int | None,
    ) -> int:
        maximum_match_count = min(courts, available_player_count // 4)
        if match_count is None:
            return maximum_match_count
        if not is_int(match_count) or match_count < 1:
            raise ValueError("Le nombre de matchs doit être un entier strictement positif.")
        if match_count > maximum_match_count:
            raise ValueError(
                f"{match_count} match(s) demandé(s), mais seulement "
                f"{maximum_match_count} possible(s)."
            )
        return match_count

    @staticmethod
    def _absent_names_for_round(absences: list[dict], round_number: int) -> set[str]:
        return {
            str(absence.get("joueur", "")).strip()
            for absence in absences or []
            if round_number in (absence.get("manches") or [])
        }

    @staticmethod
    def _player_match_counts(rounds: list[Round]) -> Counter[int]:
        counts: Counter[int] = Counter()
        for rnd in rounds:
            for match in rnd.matches:
                for player in match.team1.players() + match.team2.players():
                    counts[player.id] += 1
        return counts
