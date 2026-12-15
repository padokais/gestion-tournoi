"""Rotation continue : chaque terrain libéré reçoit immédiatement un nouveau match.

Chaque match lancé est stocké comme une manche à un seul match ; une manche
sans vainqueur correspond donc à un match en cours sur son terrain.
"""

from collections import Counter
from dataclasses import replace
from itertools import combinations
from statistics import median
import time

from level_estimate import LEVEL_LABELS, estimate_levels
from models import Match, Player, Round, Team, Tournament
from strategies import get_strategy


ROUND_ROTATION = "manches"
CONTINUOUS_ROTATION = "continue"
PROPOSAL_POOL_SIZE = 10
DEFAULT_PLAYER_LEVEL = 2
MAX_BALANCED_STRENGTH_GAP = 2
MIN_MATCH_MINUTES = 1
# Badminton : sous ce nombre de joueurs, on attend la fin de tous les matchs ;
# au-delà, un terrain libéré attend d'avoir assez de joueurs prêts pour bien brasser.
SMALL_TOURNAMENT_PLAYERS = 20
FIRST_WAVE_DRAWS = 50
MIN_READY_PLAYERS = 10
# Phase finale : groupes de 8 voisins au classement (1er + 8e contre 2e + 7e,
# 3e + 6e contre 4e + 5e), pour départager en fin de tournoi.
FINAL_GROUP_SIZE = 8
MAX_FINAL_MATCHES = 5
FINAL_PHASE_WAIT = "phase finale : la manche suivante démarre quand tous les matchs sont terminés"


def is_continuous(tournament: Tournament | None) -> bool:
    return tournament is not None and tournament.rotation == CONTINUOUS_ROTATION


def create_continuous_tournament(
    players: list[Player],
    courts: int,
    seed_by_level: bool = False,
    games: list[str] | None = None,
) -> Tournament:
    """Rotation continue ; avec ``games``, chaque jeu est un atelier (jeux insolites)."""
    if games:
        courts = len(games)
    strategy = get_strategy("badminton")
    draw = lambda: strategy.generate_tournament(players, courts=courts, seed_by_level=seed_by_level)
    tournament = draw()
    if not games and any(player.gender for player in players):
        # Tirage aléatoire du 1er tour : on garde le plus mixte de quelques essais.
        mixed_score = lambda candidate: sum(
            _gender_penalty(match.team1, match.team2) for match in candidate.rounds[0].matches
        )
        for _ in range(FIRST_WAVE_DRAWS):
            if mixed_score(tournament) == 0:
                break
            candidate = draw()
            if mixed_score(candidate) < mixed_score(tournament):
                tournament = candidate
    tournament.rounds = [
        Round(number=number, teams=[match.team1, match.team2], matches=[match])
        for number, match in enumerate(tournament.rounds[0].matches, start=1)
    ]
    tournament.rotation = CONTINUOUS_ROTATION
    started = time.time()
    for rnd in tournament.rounds:
        rnd.started_at = started
    if games:
        tournament.mode = "jeux_insolites"
        tournament.game_order = list(games)
        for rnd in tournament.rounds:
            rnd.matches[0].game = court_game(tournament, rnd.matches[0].court)
    return tournament


def court_game(tournament: Tournament, court: int) -> str:
    """Jeu pratiqué sur un terrain : l'atelier correspondant en jeux insolites."""
    if tournament.mode == "jeux_insolites" and 0 < court <= len(tournament.game_order):
        return tournament.game_order[court - 1]
    return "Badminton"


def ongoing_matches(tournament: Tournament) -> dict[int, Round]:
    return {
        rnd.matches[0].court: rnd
        for rnd in tournament.rounds
        if rnd.matches[0].winner is None
    }


def free_courts(tournament: Tournament) -> list[int]:
    busy_courts = ongoing_matches(tournament)
    return [
        court
        for court in range(1, (tournament.courts or 0) + 1)
        if court not in busy_courts
    ]


def finished_rounds(tournament: Tournament) -> list[Round]:
    return [rnd for rnd in tournament.rounds if rnd.matches[0].winner in (1, 2)]


def finished_tournament(tournament: Tournament) -> Tournament:
    return replace(tournament, rounds=finished_rounds(tournament))


def started_match_counts(tournament: Tournament) -> Counter[int]:
    counts: Counter[int] = Counter()
    for rnd in tournament.rounds:
        for player in _round_players(rnd):
            counts[player.id] += 1
    return counts


def active_players(tournament: Tournament) -> list[Player]:
    paused_ids = set(tournament.paused_players)
    return [player for player in tournament.players if player.id not in paused_ids]


def launch_wait_reason(tournament: Tournament) -> str | None:
    """Pourquoi un terrain libre attend avant d'être relancé (badminton), sinon None.

    Relancer aussitôt regrouperait les joueurs qui sortent du même match. Sans
    aucun match en cours, on relance toujours.
    """
    if tournament.mode == "jeux_insolites" or not ongoing_matches(tournament):
        return None
    if in_final_phase(tournament):
        return FINAL_PHASE_WAIT
    if len(active_players(tournament)) < SMALL_TOURNAMENT_PLAYERS:
        return "en attente de la fin des autres matchs"
    ready = len(waiting_players(tournament))
    if ready < MIN_READY_PLAYERS:
        return f"en attente : {ready}/{MIN_READY_PLAYERS} joueurs prêts"
    return None


def target_options(tournament: Tournament, count: int = 3) -> list[dict[str, int]]:
    """Objectifs de fin les plus proches, du plus court au plus long.

    Seuls les objectifs donnant une égalité parfaite sont retenus. Si aucun ne le
    permet (joueurs en pause), les plus proches sont proposés avec le nombre de
    joueurs qui devront jouer un match de plus.
    """
    counts = started_match_counts(tournament)
    minimum = max(
        [counts[player.id] for player in active_players(tournament)] + [1]
    )
    options = []
    for target in range(minimum, minimum + 4 * count):
        deficit, extras = _target_slots(tournament, target, counts)
        if extras == 0:
            options.append({"target": target, "remaining_matches": deficit // 4, "extra_players": 0})
        if len(options) == count:
            return options
    return [
        {
            "target": target,
            "remaining_matches": sum(_target_slots(tournament, target, counts)) // 4,
            "extra_players": _target_slots(tournament, target, counts)[1],
        }
        for target in range(minimum, minimum + count)
    ]


def set_target(tournament: Tournament, target: int | None) -> None:
    if target is not None:
        if target < 1:
            raise ValueError("L'objectif doit être d'au moins 1 match par joueur.")
        counts = started_match_counts(tournament)
        already_above = [
            player.name
            for player in active_players(tournament)
            if counts[player.id] > target
        ]
        if already_above:
            raise ValueError(
                "Ces joueurs ont déjà dépassé l'objectif : " + ", ".join(already_above) + "."
            )
    tournament.target_matches = target


def remaining_matches_to_target(tournament: Tournament) -> int:
    if tournament.target_matches is None:
        return 0
    deficit, extras = _target_slots(
        tournament,
        tournament.target_matches,
        started_match_counts(tournament),
    )
    return (deficit + extras) // 4


def extra_match_player_count(tournament: Tournament) -> int:
    """Joueurs qui finiront avec un match de plus pour compléter le dernier match."""
    if tournament.target_matches is None:
        return 0
    counts = started_match_counts(tournament)
    target = tournament.target_matches
    already_extra = sum(
        1 for player in active_players(tournament) if counts[player.id] > target
    )
    return already_extra + _target_slots(tournament, target, counts)[1]


def target_reached(tournament: Tournament) -> bool:
    if tournament.target_matches is None or ongoing_matches(tournament):
        return False
    counts = started_match_counts(tournament)
    return _target_slots(tournament, tournament.target_matches, counts)[0] == 0


def _target_slots(tournament: Tournament, target: int, counts: Counter[int]) -> tuple[int, int]:
    """Places manquantes pour atteindre ``target`` et places supplémentaires.

    Un match occupe 4 places : si le total manquant n'est pas un multiple de 4,
    1 à 3 joueurs devront jouer un match de plus pour compléter le dernier.
    """
    deficit = sum(
        max(0, target - counts[player.id]) for player in active_players(tournament)
    )
    return deficit, -deficit % 4


def finished_match_counts(tournament: Tournament) -> Counter[int]:
    counts: Counter[int] = Counter()
    for rnd in finished_rounds(tournament):
        for player in _round_players(rnd):
            counts[player.id] += 1
    return counts


def waiting_players(tournament: Tournament) -> list[Player]:
    """Joueurs disponibles, du plus prioritaire au moins prioritaire.

    Avec un objectif de fin, les joueurs qui l'ont atteint ne restent proposables
    que pour compléter le dernier match.
    """
    busy_ids = {
        player.id
        for rnd in ongoing_matches(tournament).values()
        for player in _round_players(rnd)
    }
    paused_ids = set(tournament.paused_players)
    counts = started_match_counts(tournament)
    target = tournament.target_matches
    last_match_numbers: dict[int, int] = {}
    for rnd in tournament.rounds:
        for player in _round_players(rnd):
            last_match_numbers[player.id] = rnd.number

    return sorted(
        (
            player
            for player in tournament.players
            if player.id not in busy_ids
            and player.id not in paused_ids
            and (target is None or counts[player.id] <= target)
        ),
        key=lambda player: (
            counts[player.id],
            last_match_numbers.get(player.id, 0),
            player.id,
        ),
    )


def propose_match(
    tournament: Tournament,
    court: int,
    excluded_ids: set[int] | None = None,
    skip: int = 0,
) -> Match | None:
    """Propose un match pour ``court`` parmi les joueurs qui attendent le plus.

    Le premier joueur de la file joue toujours ; ses trois compagnons sont
    choisis parmi les suivants pour limiter les partenaires et adversaires
    répétés, puis pour équilibrer les équipes. ``skip`` donne l'option suivante.
    """
    if in_final_phase(tournament):
        return next((match for match in final_round_plan(tournament) if match.court == court), None)
    queue = [
        player
        for player in waiting_players(tournament)
        if player.id not in (excluded_ids or set())
    ]
    if len(queue) < 4:
        return None

    game = court_game(tournament, court)
    options = _ranked_match_options(tournament, queue, queue[:PROPOSAL_POOL_SIZE], game)
    if tournament.target_matches is not None:
        options = _options_keeping_target_reachable(tournament, options)
        if not options:
            options = _options_keeping_target_reachable(
                tournament,
                _ranked_match_options(tournament, queue, queue, game),
            )
    if not options:
        return None
    team1, team2 = options[skip % len(options)]
    return Match(team1, team2, game=game, court=court)


def start_match(tournament: Tournament, match: Match) -> Round:
    if match.court not in free_courts(tournament):
        raise ValueError(f"Le terrain {match.court} n'est pas libre.")
    player_ids = [player.id for player in match.team1.players() + match.team2.players()]
    if len(set(player_ids)) != len(player_ids) or len(player_ids) not in (3, 4):
        raise ValueError("Un joueur ne peut pas apparaître deux fois dans le même match.")
    available_ids = {player.id for player in waiting_players(tournament)}
    unavailable = [
        player.name
        for player in match.team1.players() + match.team2.players()
        if player.id not in available_ids
    ]
    if unavailable:
        raise ValueError(
            "Joueur(s) déjà sur un terrain ou en pause : " + ", ".join(unavailable) + "."
        )

    new_round = Round(
        number=max((rnd.number for rnd in tournament.rounds), default=0) + 1,
        teams=[match.team1, match.team2],
        matches=[match],
        started_at=time.time(),
    )
    tournament.rounds.append(new_round)
    return new_round


def record_result(tournament: Tournament, match_number: int, winner: int) -> None:
    if winner not in (1, 2):
        raise ValueError("Le gagnant doit être Équipe A ou Équipe B.")
    rnd = _round_by_number(tournament, match_number)
    rnd.matches[0].winner = winner
    if rnd.finished_at is None:  # une correction ultérieure ne change pas la durée
        rnd.finished_at = time.time()
    if in_final_phase(tournament) and target_reached(tournament):
        tournament.closed = True  # la phase finale termine le tournoi


def average_match_minutes(tournament: Tournament) -> float | None:
    """
    Durée médiane d'un match terminé (en minutes), si elle est connue. Les
    durées de moins d'une minute (résultats saisis en retard, d'un coup) ne
    correspondent pas à un vrai match et sont ignorées.
    """
    durations = [
        (rnd.finished_at - rnd.started_at) / 60
        for rnd in tournament.rounds
        if rnd.started_at is not None and rnd.finished_at is not None
    ]
    durations = [minutes for minutes in durations if minutes >= MIN_MATCH_MINUTES]
    return median(durations) if durations else None


def estimated_minutes(tournament: Tournament, match_count: int) -> int | None:
    """Temps estimé pour jouer ``match_count`` matchs sur tous les terrains."""
    average = average_match_minutes(tournament)
    if average is None or not tournament.courts:
        return None
    waves = -(-match_count // tournament.courts)
    return round(waves * average)


def cancel_match(tournament: Tournament, match_number: int) -> None:
    rnd = _round_by_number(tournament, match_number)
    if rnd.matches[0].winner is not None:
        raise ValueError("Un match terminé ne peut pas être annulé.")
    tournament.rounds.remove(rnd)


def in_final_phase(tournament: Tournament) -> bool:
    return tournament.final_phase_from is not None and tournament.target_matches is not None


def final_phase_options(tournament: Tournament) -> list[dict[str, int]]:
    """Nombres de matchs de phase finale proposés (1 à 5), avec égalité parfaite si possible."""
    counts = started_match_counts(tournament)
    base = max([counts[player.id] for player in active_players(tournament)] + [0])
    options = []
    for matches in range(1, MAX_FINAL_MATCHES + 1):
        deficit, extras = _target_slots(tournament, base + matches, counts)
        options.append({"matches": matches, "remaining_matches": (deficit + extras) // 4, "extra_players": extras})
    perfect = [option for option in options if option["extra_players"] == 0]
    return perfect or options


def start_final_phase(tournament: Tournament, matches: int) -> list[Round]:
    """Passe en phase finale pour ``matches`` matchs de plus chacun, et lance la 1re manche."""
    if ongoing_matches(tournament):
        raise ValueError("La phase finale démarre quand tous les matchs sont terminés.")
    counts = started_match_counts(tournament)
    base = max(counts[player.id] for player in active_players(tournament))
    set_target(tournament, base + matches)
    tournament.final_phase_from = base
    tournament.final_phase_first_match = max((rnd.number for rnd in tournament.rounds), default=0) + 1
    tournament.closed = False
    return start_final_round(tournament)


def leave_final_phase(tournament: Tournament) -> None:
    """Retour à la rotation classique, sans objectif de fin."""
    tournament.final_phase_from = None
    tournament.final_phase_first_match = None
    tournament.closed = False
    set_target(tournament, None)


def final_round_plan(tournament: Tournament) -> list[Match]:
    """Matchs de la prochaine manche finale, terrain par terrain.

    Jouent ceux qui ont le moins de matchs (puis qui attendent le plus) ; ils sont
    rangés selon le classement du moment puis groupés par 8 voisins : 1er + 8e
    contre 2e + 7e, 3e + 6e contre 4e + 5e. Un reste de 4 joue 1er + 4e contre 2e + 3e.
    """
    if ongoing_matches(tournament) or not in_final_phase(tournament):
        return []
    queue = waiting_players(tournament)
    match_count = min(tournament.courts or 0, len(queue) // 4, remaining_matches_to_target(tournament))
    playing = {player.id: player for player in queue[: 4 * match_count]}
    rank = {name: index for index, name in enumerate(_ranking_names(tournament))}
    ranked = sorted(playing.values(), key=lambda player: rank.get(player.name, len(rank)))
    matches = []
    for start in range(0, len(ranked), FINAL_GROUP_SIZE):
        group = ranked[start:start + FINAL_GROUP_SIZE]
        size = len(group)
        for index in range(0, size // 2, 2):
            team1 = Team(group[index], group[size - 1 - index])
            team2 = Team(group[index + 1], group[size - 2 - index])
            matches.append(Match(team1, team2, game="Badminton", court=len(matches) + 1))
    return matches


def start_final_round(tournament: Tournament) -> list[Round]:
    """Lance toute la manche finale d'un coup : chaque groupe dépend du classement."""
    return [start_match(tournament, match) for match in final_round_plan(tournament)]


def final_phase_progress(tournament: Tournament) -> tuple[int, int] | None:
    """(manche en cours ou dernière lancée, nombre total de manches) en phase finale."""
    if not in_final_phase(tournament):
        return None
    started = sum(1 for rnd in tournament.rounds if rnd.number >= (tournament.final_phase_first_match or 0))
    per_round = max(1, min(tournament.courts or 1, len(active_players(tournament)) // 4))
    total = -(-(started + remaining_matches_to_target(tournament)) // per_round)
    return -(-started // per_round), total


def _ranking_names(tournament: Tournament) -> list[str]:
    from badminton_ranking import badminton_ranking_rows

    return [str(row["Joueur"]) for row in badminton_ranking_rows(finished_tournament(tournament))]


def _options_keeping_target_reachable(
    tournament: Tournament,
    options: list[tuple[Team, Team]],
) -> list[tuple[Team, Team]]:
    """Garde les matchs après lesquels l'objectif reste atteignable.

    Un joueur déjà à l'objectif ne joue que pour compléter le dernier match,
    dans la limite des places supplémentaires nécessaires. Les places restantes
    doivent pouvoir se répartir en matchs de 4 joueurs distincts : c'est
    possible tant qu'aucun joueur ne manque plus de matchs qu'il n'en reste.
    """
    counts = started_match_counts(tournament)
    missing = {
        player.id: tournament.target_matches - counts[player.id]
        for player in active_players(tournament)
    }
    extras = _target_slots(tournament, tournament.target_matches, counts)[1]
    reachable = []
    for team1, team2 in options:
        player_ids = team1.ids() + team2.ids()
        used_extras = sum(1 for player_id in player_ids if missing[player_id] == 0)
        if used_extras > extras or any(missing[player_id] < 0 for player_id in player_ids):
            continue
        after = dict(missing)
        for player_id in player_ids:
            after[player_id] -= 1
        eligible = sorted(value for value in after.values() if value >= 0)
        remaining_extras = extras - used_extras
        if len(eligible) < remaining_extras:
            continue
        for index in range(remaining_extras):
            eligible[index] += 1
        demands = [value for value in eligible if value > 0]
        if max(demands, default=0) <= sum(demands) // 4:
            reachable.append((team1, team2))
    return reachable


def _ranked_match_options(
    tournament: Tournament,
    queue: list[Player],
    pool: list[Player],
    game: str | None = None,
) -> list[tuple[Team, Team]]:
    positions = {player.id: index for index, player in enumerate(queue)}
    partner_counts, opponent_counts = _pair_counts(tournament)
    strengths = _player_strengths(tournament)
    # Jeux insolites : éviter de renvoyer un joueur sur un atelier déjà fait.
    # Jeux insolites : d'abord envoyer sur l'atelier ceux qui l'ont le moins pratiqué.
    game_counts = _player_game_counts(tournament, game) if tournament.mode == "jeux_insolites" else Counter()
    # Badminton : chaque équipe associe si possible un gagnant et un perdant de leur dernier match.
    last_outcomes = _last_outcomes(tournament) if tournament.mode != "jeux_insolites" else {}
    # Brassage : ne pas regrouper des joueurs qui sortent du même match.
    last_mates = _last_match_mates(tournament)
    levels = player_levels(tournament)

    scored = []
    for companions in combinations(pool[1:], 3):
        group = (pool[0], *companions)
        position_sum = sum(positions[player.id] for player in group)
        reunions = sum(
            1 for first, second in combinations(group, 2) if second.id in last_mates.get(first.id, ())
        )
        # Brassage sur la journée : rencontres déjà faites entre ces 4 joueurs.
        meetings = sum(
            partner_counts[_pair_key(first, second)] + opponent_counts[_pair_key(first, second)]
            for first, second in combinations(group, 2)
        )
        for team1, team2 in _team_splits(group):
            partner_repeats = (
                partner_counts[_pair_key(*team1.players())]
                + partner_counts[_pair_key(*team2.players())]
            )
            opponent_repeats = [
                opponent_counts[_pair_key(first, second)]
                for first in team1.players()
                for second in team2.players()
            ]
            strength_gap = abs(
                sum(strengths[player.id] for player in team1.players())
                - sum(strengths[player.id] for player in team2.players())
            )
            # Deux gagnants (ou deux perdants) ensemble ; un joueur sans match terminé est neutre.
            outcome_penalty = sum(
                1
                for team in (team1, team2)
                if not team.is_solo
                and last_outcomes.get(team.player1.id, 0) * last_outcomes.get(team.player2.id, 0) == 1
            )
            # Au 13/12, un seul niveau d'écart faisait gagner l'équipe la mieux notée 83 % du temps.
            level_gap = abs(_team_level(team1, levels) - _team_level(team2, levels))
            score = (
                sum(game_counts[player.id] for player in group),
                outcome_penalty,
                level_gap,
                reunions,
                _gender_penalty(team1, team2),
                partner_repeats,
                meetings,
                strength_gap > MAX_BALANCED_STRENGTH_GAP,
                max(opponent_repeats),
                position_sum,
                strength_gap,
                sum(opponent_repeats),
                team1.ids() + team2.ids(),
            )
            scored.append((score, team1, team2))

    scored.sort(key=lambda item: item[0])
    return [(team1, team2) for _score, team1, team2 in scored]


def _last_match_mates(tournament: Tournament) -> dict[int, set[int]]:
    """Joueurs croisés (partenaire ou adversaires) lors du dernier match de chacun."""
    mates: dict[int, set[int]] = {}
    for rnd in sorted(tournament.rounds, key=lambda rnd: rnd.number):
        ids = [player.id for player in _round_players(rnd)]
        for player_id in ids:
            mates[player_id] = set(ids) - {player_id}
    return mates


def _last_outcomes(tournament: Tournament) -> dict[int, int]:
    """Résultat du dernier match terminé de chaque joueur : 1 gagné, -1 perdu."""
    outcomes: dict[int, int] = {}
    for rnd in sorted(finished_rounds(tournament), key=lambda rnd: rnd.number):
        match = rnd.matches[0]
        for side, team in ((1, match.team1), (2, match.team2)):
            for player in team.players():
                outcomes[player.id] = 1 if match.winner == side else -1
    return outcomes


def _player_game_counts(tournament: Tournament, game: str | None) -> Counter:
    counts: Counter = Counter()
    for rnd in tournament.rounds:
        match = rnd.matches[0]
        if match.game == game:
            for player in match.team1.players() + match.team2.players():
                counts[player.id] += 1
    return counts


def _team_splits(group: tuple[Player, Player, Player, Player]) -> list[tuple[Team, Team]]:
    first, second, third, fourth = group
    return [
        (Team(first, second), Team(third, fourth)),
        (Team(first, third), Team(second, fourth)),
        (Team(first, fourth), Team(second, third)),
    ]


def _pair_counts(tournament: Tournament) -> tuple[Counter, Counter]:
    partner_counts: Counter = Counter()
    opponent_counts: Counter = Counter()
    for rnd in tournament.rounds:
        for match in rnd.matches:
            for team in (match.team1, match.team2):
                if not team.is_solo:
                    partner_counts[_pair_key(*team.players())] += 1
            for pair in match.opponent_pairs():
                opponent_counts[pair] += 1
    return partner_counts, opponent_counts


def _player_strengths(tournament: Tournament) -> dict[int, int]:
    """Niveau déclaré (pondéré) corrigé par le bilan victoires - défaites."""
    strengths = {
        player.id: 2 * (player.level or DEFAULT_PLAYER_LEVEL)
        for player in tournament.players
    }
    for rnd in finished_rounds(tournament):
        match = rnd.matches[0]
        winning_team = match.team1 if match.winner == 1 else match.team2
        losing_team = match.team2 if match.winner == 1 else match.team1
        for player in winning_team.players():
            strengths[player.id] += 1
        for player in losing_team.players():
            strengths[player.id] -= 1
    return strengths


_estimate_cache: dict[tuple, dict[int, int]] = {}


def player_levels(tournament: Tournament) -> dict[int, int]:
    """Niveau saisi des joueurs connus ; niveau estimé d'après les résultats pour les inconnus."""
    levels = {player.id: player.level or DEFAULT_PLAYER_LEVEL for player in tournament.players}
    unknown = frozenset(player.id for player in tournament.players if not player.level)
    if not unknown or tournament.mode == "jeux_insolites":
        return levels
    # Matchs à 2 contre 1 exclus : le total des niveaux n'y compare pas des équipes semblables.
    matches = tuple(
        (rnd.matches[0].team1.ids(), rnd.matches[0].team2.ids(), rnd.matches[0].winner)
        for rnd in finished_rounds(tournament)
        if not (rnd.matches[0].team1.is_solo or rnd.matches[0].team2.is_solo)
    )
    key = (tuple(sorted(levels.items())), unknown, matches)
    if key not in _estimate_cache:
        _estimate_cache.clear()
        _estimate_cache[key] = estimate_levels(levels, set(unknown), list(matches))
    return dict(_estimate_cache[key])


def estimated_levels(tournament: Tournament) -> list[tuple[Player, int]]:
    """Joueurs inconnus (sans niveau saisi) et leur niveau estimé, par ordre alphabétique."""
    if tournament.mode == "jeux_insolites":
        return []
    levels = player_levels(tournament)
    unknown = [player for player in tournament.players if not player.level]
    return [(player, levels[player.id]) for player in sorted(unknown, key=lambda p: p.name.casefold())]


def estimated_level_text(level: int) -> str:
    """« ↑ confirmé » : la flèche dit si l'inconnu est monté ou descendu depuis intermédiaire."""
    arrow = "↑ " if level > DEFAULT_PLAYER_LEVEL else "↓ " if level < DEFAULT_PLAYER_LEVEL else ""
    return arrow + LEVEL_LABELS[level]


def _team_level(team: Team, levels: dict[int, int]) -> int:
    return sum(levels[player.id] for player in team.players())


def _gender_penalty(team1: Team, team2: Team) -> int:
    """0 : mixte contre mixte ; 1 : même composition ; 2 : un homme de plus ; 3 : 2 hommes contre 2 femmes."""
    players = team1.players() + team2.players()
    if team1.is_solo or team2.is_solo or any(player.gender not in ("H", "F") for player in players):
        return 0
    men1 = sum(player.gender == "H" for player in team1.players())
    men2 = sum(player.gender == "H" for player in team2.players())
    if men1 == men2:
        return 0 if men1 == 1 else 1
    return 2 if abs(men1 - men2) == 1 else 3


def _pair_key(first: Player, second: Player) -> tuple[int, int]:
    return tuple(sorted((first.id, second.id)))


def _round_players(rnd: Round) -> list[Player]:
    return [
        player
        for match in rnd.matches
        for player in match.team1.players() + match.team2.players()
    ]


def _round_by_number(tournament: Tournament, match_number: int) -> Round:
    for rnd in tournament.rounds:
        if rnd.number == match_number:
            return rnd
    raise ValueError(f"Match {match_number} introuvable.")
