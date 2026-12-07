from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field

from config import GAMES, GAME_MATCH_COUNTS
from game_allocator import GameAllocator
from match_optimizer import MatchOptimizer
from models import Match, Round, Team, Tournament
from planning_generator import PlanningGenerator


PairKey = tuple[int, int]
MatchKey = tuple[int, int]


@dataclass
class TournamentState:
    played_rounds: list[Round] = field(default_factory=list)
    known_results: dict[MatchKey, int] = field(default_factory=dict)
    partner_counts: Counter[PairKey] = field(default_factory=Counter)
    opponent_counts: Counter[PairKey] = field(default_factory=Counter)
    rest_counts: Counter[int] = field(default_factory=Counter)
    absence_counts: Counter[int] = field(default_factory=Counter)
    player_game_counts: dict[int, Counter[str]] = field(default_factory=dict)

    @classmethod
    def from_tournament(cls, tournament: Tournament) -> "TournamentState":
        return state_from_tournament(tournament)

    @classmethod
    def from_excel(cls, path) -> "TournamentState":
        from excel_import import state_from_excel

        return state_from_excel(path)


def state_from_tournament(tournament: Tournament) -> TournamentState:
    return TournamentState(
        played_rounds=list(tournament.rounds),
        known_results=count_known_results(tournament),
        partner_counts=count_partners(tournament),
        opponent_counts=count_adversaries(tournament),
        rest_counts=count_rests(tournament),
        absence_counts=count_absences(tournament),
        player_game_counts=count_games(tournament),
    )


def generate_remaining_rounds(
    tournament: Tournament,
    state: TournamentState,
    players=None,
    absences: list[dict] | None = None,
    games: list[str] | None = None,
    game_match_counts: dict[str, int] | None = None,
    replan: bool = False,
) -> list[Round]:
    played_round_count = len(state.played_rounds)
    remaining_round_count = max(0, len(tournament.rounds) - played_round_count)

    if remaining_round_count == 0:
        return []

    selected_players = players or tournament.players
    selected_games = list(games) if games is not None else list(GAMES)
    if not selected_games:
        selected_games = list(
            dict.fromkeys(
                match.game
                for rnd in tournament.rounds
                for match in rnd.matches
                if match.game
            )
        )

    selected_game_match_counts = (
        dict(game_match_counts)
        if game_match_counts is not None
        else dict(GAME_MATCH_COUNTS)
    )
    if not selected_game_match_counts:
        selected_game_match_counts = dict(
            Counter(
                match.game
                for rnd in tournament.rounds
                for match in rnd.matches
                if match.game
            )
        )

    rounds = _remaining_round_shells(
        tournament,
        state,
        selected_players,
        absences or [],
        remaining_round_count,
        replan=replan,
    )
    remaining_tournament = Tournament(players=list(selected_players), rounds=rounds)

    _optimize_matches_with_state(remaining_tournament, state)
    _assign_games_with_state(
        remaining_tournament,
        state,
        selected_games,
        selected_game_match_counts,
    )

    return remaining_tournament.rounds


def count_partners(tournament: Tournament) -> Counter[PairKey]:
    counts: Counter[PairKey] = Counter()
    for rnd in tournament.rounds:
        for team in rnd.teams:
            counts[team.ids()] += 1
    return counts


def count_adversaries(tournament: Tournament) -> Counter[PairKey]:
    counts: Counter[PairKey] = Counter()
    for rnd in tournament.rounds:
        for match in rnd.matches:
            for pair in match.opponent_pairs():
                counts[pair] += 1
    return counts


def count_rests(tournament: Tournament) -> Counter[int]:
    counts: Counter[int] = Counter()
    for rnd in tournament.rounds:
        for player in rnd.resting_players:
            counts[player.id] += 1
    return counts


def count_absences(tournament: Tournament) -> Counter[int]:
    counts: Counter[int] = Counter()
    for rnd in tournament.rounds:
        for player in rnd.absent_players:
            counts[player.id] += 1
    return counts


def count_games(tournament: Tournament) -> dict[int, Counter[str]]:
    counts: dict[int, Counter[str]] = {
        player.id: Counter() for player in tournament.players
    }
    for rnd in tournament.rounds:
        for match in rnd.matches:
            if not match.game:
                continue
            for player_id in _match_player_ids(match):
                counts.setdefault(player_id, Counter())[match.game] += 1
    return counts


def count_known_results(tournament: Tournament) -> dict[MatchKey, int]:
    results: dict[MatchKey, int] = {}
    for rnd in tournament.rounds:
        for match_index, match in enumerate(rnd.matches, start=1):
            if match.winner is not None:
                results[(rnd.number, match_index)] = match.winner
    return results


def _remaining_round_shells(
    tournament: Tournament,
    state: TournamentState,
    players,
    absences: list[dict],
    remaining_round_count: int,
    replan: bool = False,
) -> list[Round]:
    played_round_count = len(state.played_rounds)
    future_rounds = tournament.rounds[played_round_count:]
    same_players = [player.id for player in players] == [player.id for player in tournament.players]

    if same_players and not absences and not replan and len(future_rounds) == remaining_round_count:
        return [_copy_round_shell(rnd) for rnd in future_rounds]

    # Un recalcul forcé repart de la liste des présents, même sans absence restante.
    if absences or replan:
        return _generate_round_shells_with_absences(
            list(players),
            state,
            absences,
            played_round_count,
            remaining_round_count,
        )

    relative_absences = _relative_absences(absences, played_round_count)
    generated = PlanningGenerator(
        list(players),
        round_count=remaining_round_count,
        absences=relative_absences,
    ).generate_rounds()

    for index, rnd in enumerate(generated.rounds, start=played_round_count + 1):
        rnd.number = index

    return generated.rounds


def _generate_round_shells_with_absences(
    players,
    state: TournamentState,
    absences: list[dict],
    played_round_count: int,
    remaining_round_count: int,
) -> list[Round]:
    absent_ids_by_round = _absent_ids_by_round(players, absences)
    future_rest_counts: Counter[int] = Counter()
    future_partner_counts: Counter[PairKey] = Counter()
    rounds = []

    for offset in range(1, remaining_round_count + 1):
        round_number = played_round_count + offset
        absent_ids = absent_ids_by_round.get(round_number, set())
        absent_players = [player for player in players if player.id in absent_ids]
        available_players = [player for player in players if player.id not in absent_ids]
        if len(available_players) < 4:
            raise ValueError(
                f"La manche {round_number} ne peut pas être organisée : "
                f"seulement {len(available_players)} joueurs sont disponibles."
            )
        active_count = (len(available_players) // 4) * 4
        additional_rest_count = len(available_players) - active_count
        additional_resting_players = sorted(
            available_players,
            key=lambda player: (
                state.rest_counts[player.id] + future_rest_counts[player.id],
                player.id,
            ),
        )[:additional_rest_count]
        resting_ids = {player.id for player in additional_resting_players}
        active_players = [player for player in players if player.id not in resting_ids]
        active_players = [player for player in active_players if player.id not in absent_ids]
        teams = _build_balanced_teams(
            active_players,
            state.partner_counts,
            future_partner_counts,
        )
        resting_players = sorted(additional_resting_players, key=lambda player: player.id)

        for player in resting_players:
            future_rest_counts[player.id] += 1
        for team in teams:
            future_partner_counts[team.ids()] += 1

        rounds.append(
            Round(
                number=round_number,
                teams=teams,
                resting_players=resting_players,
                absent_players=sorted(absent_players, key=lambda player: player.id),
            )
        )

    return rounds


def _absent_ids_by_round(players, absences: list[dict]) -> dict[int, set[int]]:
    player_ids_by_name = {player.name: player.id for player in players}
    absent_ids_by_round: dict[int, set[int]] = {}

    for absence in absences:
        player_id = player_ids_by_name.get(str(absence.get("joueur", "")).strip())
        if player_id is None:
            continue

        for round_number in absence.get("manches") or []:
            if isinstance(round_number, int):
                absent_ids_by_round.setdefault(round_number, set()).add(player_id)

    return absent_ids_by_round


def _build_balanced_teams(
    players,
    partner_counts: Counter[PairKey],
    future_partner_counts: Counter[PairKey],
) -> list[Team]:
    remaining_players = sorted(players, key=lambda player: player.id)
    teams = []

    while remaining_players:
        player = remaining_players.pop(0)
        partner = min(
            remaining_players,
            key=lambda candidate: (
                partner_counts[_pair_key(player.id, candidate.id)]
                + future_partner_counts[_pair_key(player.id, candidate.id)],
                candidate.id,
            ),
        )
        remaining_players.remove(partner)
        teams.append(Team(player, partner))

    return teams


def _pair_key(player_id_1: int, player_id_2: int) -> PairKey:
    return tuple(sorted((player_id_1, player_id_2)))


def _copy_round_shell(rnd: Round) -> Round:
    return Round(
        number=rnd.number,
        teams=list(rnd.teams),
        resting_players=list(rnd.resting_players),
        absent_players=list(rnd.absent_players),
    )


def _relative_absences(absences: list[dict], played_round_count: int) -> list[dict]:
    relative_absences = []

    for absence in absences:
        relative_rounds = [
            round_number - played_round_count
            for round_number in absence.get("manches", [])
            if isinstance(round_number, int) and round_number > played_round_count
        ]

        if relative_rounds:
            relative_absences.append(
                {
                    "joueur": absence.get("joueur", ""),
                    "manches": relative_rounds,
                }
            )

    return relative_absences


def _optimize_matches_with_state(
    tournament: Tournament,
    state: TournamentState,
    optimizer: MatchOptimizer | None = None,
) -> None:
    optimizer = optimizer or MatchOptimizer()
    max_team_count = max((len(rnd.teams) for rnd in tournament.rounds), default=0)
    use_exact = max_team_count <= optimizer.EXACT_TEAM_LIMIT
    states = [
        {
            "round_matches": [],
            "opponent_counts": defaultdict(int, state.opponent_counts),
            "score": 0,
        }
    ]

    for rnd in tournament.rounds:
        new_states = []

        for current_state in states:
            if use_exact:
                possible_matchings = optimizer._generate_matchings(rnd.teams)
            else:
                possible_matchings = optimizer._generate_limited_matchings(
                    rnd.teams,
                    current_state["opponent_counts"],
                    optimizer.adaptive_candidate_limit,
                )

            for matching in possible_matchings:
                opponent_counts = defaultdict(int, current_state["opponent_counts"])
                added_score = optimizer._score_matching(matching, opponent_counts)

                for match in matching:
                    for pair in match.opponent_pairs():
                        opponent_counts[pair] += 1

                new_states.append(
                    {
                        "round_matches": current_state["round_matches"] + [matching],
                        "opponent_counts": opponent_counts,
                        "score": current_state["score"] + added_score,
                    }
                )

        new_states.sort(
            key=lambda item: (
                optimizer._max_opponent_count(item["opponent_counts"]),
                item["score"],
                optimizer._spread_score(item["opponent_counts"]),
            )
        )
        states = new_states[: optimizer.beam_width if use_exact else optimizer.adaptive_beam_width]

    best = states[0]
    for rnd, matches in zip(tournament.rounds, best["round_matches"]):
        rnd.matches = matches


def _assign_games_with_state(
    tournament: Tournament,
    state: TournamentState,
    games: list[str],
    game_match_counts: dict[str, int],
    allocator: GameAllocator | None = None,
) -> None:
    allocator = allocator or GameAllocator(games=games, game_match_counts=game_match_counts)
    remaining_targets = _remaining_game_targets(
        tournament,
        state,
        games,
        game_match_counts,
    )
    max_match_count = max((len(rnd.matches) for rnd in tournament.rounds), default=0)
    use_exact_search = (
        max_match_count <= allocator.EXACT_MATCH_LIMIT
        and len(tournament.rounds) <= 11
    )
    beam_width = allocator.beam_width if use_exact_search else allocator.adaptive_beam_width
    candidate_limit = None if use_exact_search else allocator.adaptive_candidate_limit

    states = [
        {
            "assignments": [],
            "game_usage": Counter(),
            "player_game_usage": defaultdict(Counter, deepcopy(state.player_game_counts)),
            "score": 0,
        }
    ]

    for rnd in tournament.rounds:
        new_states = []

        for current_state in states:
            for games_for_round in allocator._round_game_candidates(
                rnd,
                current_state,
                remaining_targets,
                candidate_limit,
            ):
                if not allocator._can_use_games(
                    games_for_round,
                    current_state["game_usage"],
                    remaining_targets,
                ):
                    continue

                new_states.append(
                    allocator._apply_round_assignment(
                        current_state,
                        rnd,
                        games_for_round,
                        remaining_targets,
                    )
                )

        if not new_states:
            raise RuntimeError("Impossible d'affecter les jeux avec l'état dynamique actuel.")

        new_states.sort(key=lambda item: item["score"])
        states = new_states[:beam_width]

    best = min(states, key=lambda item: allocator._final_score(item, tournament))
    for rnd, games_for_round in zip(tournament.rounds, best["assignments"]):
        for match, game in zip(rnd.matches, games_for_round):
            match.game = game


def _remaining_game_targets(
    tournament: Tournament,
    state: TournamentState,
    games: list[str],
    game_match_counts: dict[str, int],
) -> dict[str, int]:
    played_game_counts = Counter()
    for rnd in state.played_rounds:
        for match in rnd.matches:
            if match.game:
                played_game_counts[match.game] += 1

    remaining_targets = {
        game: max(0, game_match_counts.get(game, 0) - played_game_counts[game])
        for game in games
    }
    remaining_match_count = sum(len(rnd.matches) for rnd in tournament.rounds)

    if sum(remaining_targets.values()) == remaining_match_count:
        return remaining_targets

    return _balanced_game_targets(games, remaining_match_count)


def _balanced_game_targets(games: list[str], match_count: int) -> dict[str, int]:
    base_count = match_count // len(games)
    extra_count = match_count % len(games)
    return {
        game: base_count + (1 if index < extra_count else 0)
        for index, game in enumerate(games)
    }


def _match_player_ids(match: Match) -> tuple[int, int, int, int]:
    return (
        match.team1.player1.id,
        match.team1.player2.id,
        match.team2.player1.id,
        match.team2.player2.id,
    )
