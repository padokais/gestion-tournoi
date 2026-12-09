"""
Vérification de la configuration avant génération : joueurs, jeux, terrains,
manches, dates et absences, avec des messages d'erreur en français.
"""

from collections import defaultdict
from datetime import datetime

from config import (
    DEFAULT_TOURNAMENT_MODE,
    MAX_BADMINTON_PLAYERS,
    MAX_PLAYERS,
    MIN_PLAYERS,
    game_match_counts_for,
    manches_par_tournoi,
)
from type_utils import is_int as _is_int


class ConfigurationError(ValueError):
    pass


def validate_configuration(
    *,
    players: list[str],
    games: list[str],
    game_match_counts: dict[str, int],
    tournament_name: str,
    tournament_date: str,
    tournament_mode: str = DEFAULT_TOURNAMENT_MODE,
    tournament_courts: int | None = None,
    tournament_rounds: int | None = None,
    absences: list[dict] | None = None,
    continuous: bool = False,
) -> None:
    """``continuous`` : rotation continue, sans planning de manches (limite haute du badminton)."""
    errors = []
    cleaned_players = [player.strip() for player in players]
    cleaned_games = [game.strip() for game in games]

    _validate_players(cleaned_players, tournament_mode, errors, continuous)
    _validate_tournament_mode(tournament_mode, errors)
    _validate_tournament_courts(tournament_mode, tournament_courts, errors)
    _validate_tournament_rounds(tournament_rounds, errors)
    if tournament_mode == "jeux_insolites" and continuous:
        _validate_game_names(cleaned_games, errors)
    elif tournament_mode == "jeux_insolites":
        _validate_games(
            cleaned_players,
            cleaned_games,
            game_match_counts,
            tournament_rounds,
            tournament_mode,
            tournament_courts,
            absences or [],
            errors,
        )
    _validate_absences(
        cleaned_players,
        tournament_rounds,
        absences or [],
        tournament_mode,
        tournament_courts,
        errors,
    )
    _validate_tournament_metadata(tournament_name, tournament_date, errors)

    if errors:
        raise ConfigurationError(
            "Configuration invalide :\n"
            + "\n".join(f"- {error}" for error in errors)
        )


def _validate_tournament_mode(tournament_mode: str, errors: list[str]) -> None:
    known_modes = {"jeux_insolites", "badminton"}
    if tournament_mode not in known_modes:
        errors.append(
            f'le mode de tournoi "{tournament_mode}" est inconnu. '
            f"Modes disponibles : {', '.join(sorted(known_modes))}."
        )


def _validate_tournament_courts(
    tournament_mode: str,
    tournament_courts: int | None,
    errors: list[str],
) -> None:
    if tournament_mode == "badminton" and tournament_courts is None:
        errors.append("le nombre de terrains est obligatoire en mode badminton.")
        return

    if tournament_courts is not None and (
        not _is_int(tournament_courts) or tournament_courts <= 0
    ):
        errors.append("le nombre de terrains doit être un entier strictement positif.")


def _validate_players(
    players: list[str],
    tournament_mode: str,
    errors: list[str],
    continuous: bool = False,
) -> None:
    if not players:
        errors.append("la liste PLAYERS ne doit pas être vide.")
        return

    empty_count = sum(1 for player in players if not player)
    if empty_count:
        errors.append("les noms des joueurs ne doivent pas être vides.")

    seen = set()
    duplicates = []
    for player in players:
        if not player:
            continue
        if player in seen and player not in duplicates:
            duplicates.append(player)
        seen.add(player)

    for player in duplicates:
        errors.append(f'le joueur "{player}" est présent plusieurs fois.')

    if len(players) < MIN_PLAYERS:
        errors.append(f"le tournoi doit contenir au moins {MIN_PLAYERS} joueurs.")

    max_players = (
        MAX_BADMINTON_PLAYERS
        if tournament_mode == "badminton" or continuous
        else MAX_PLAYERS
    )
    if len(players) > max_players:
        errors.append(f"le tournoi doit contenir au maximum {max_players} joueurs.")


def _validate_game_names(games: list[str], errors: list[str]) -> None:
    """Rotation continue : chaque jeu est un atelier, sans quota par manche."""
    if not games:
        errors.append("la liste GAMES ne doit pas être vide.")
        return
    if any(not game for game in games):
        errors.append("les noms des jeux ne doivent pas être vides.")
    for game in sorted({game for game in games if game and games.count(game) > 1}):
        errors.append(f'le jeu "{game}" est présent plusieurs fois.')


def _validate_games(
    players: list[str],
    games: list[str],
    game_match_counts: dict[str, int],
    tournament_rounds: int | None,
    tournament_mode: str,
    tournament_courts: int | None,
    absences: list[dict],
    errors: list[str],
) -> None:
    if not games:
        errors.append("la liste GAMES ne doit pas être vide.")
        return

    empty_count = sum(1 for game in games if not game)
    if empty_count:
        errors.append("les noms des jeux ne doivent pas être vides.")

    seen = set()
    duplicates = []
    for game in games:
        if not game:
            continue
        if game in seen and game not in duplicates:
            duplicates.append(game)
        seen.add(game)

    for game in duplicates:
        errors.append(f'le jeu "{game}" est présent plusieurs fois.')

    unknown_games = set(game_match_counts) - set(games)

    for game in sorted(unknown_games):
        errors.append(f'le quota "{game}" ne correspond à aucun jeu.')

    for game, quota in game_match_counts.items():
        if not _is_int(quota) or quota <= 0:
            errors.append(f'le quota du jeu "{game}" doit être un entier strictement positif.')

    max_players = (
        MAX_BADMINTON_PLAYERS
        if tournament_mode == "badminton"
        else MAX_PLAYERS
    )
    if players and MIN_PLAYERS <= len(players) <= max_players:
        round_count = (
            tournament_rounds
            if _is_int(tournament_rounds) and tournament_rounds > 0
            else manches_par_tournoi(len(players))
        )
        required_matches = _required_match_count(
            len(players),
            round_count,
            absences,
            tournament_mode,
            tournament_courts,
        )
        effective_game_match_counts = game_match_counts_for(
            len(players),
            games,
            round_count,
            {
                game: quota
                for game, quota in game_match_counts.items()
                if _is_int(quota)
            },
        )
        requested_matches = sum(
            quota
            for quota in effective_game_match_counts.values()
            if _is_int(quota)
        )
        if requested_matches != required_matches and not absences:
            errors.append(
                f"{requested_matches} matchs demandés mais {required_matches} nécessaires."
            )


def _required_match_count(
    player_count: int,
    round_count: int,
    absences: list[dict],
    tournament_mode: str,
    tournament_courts: int | None,
) -> int:
    absent_players_by_round = defaultdict(set)
    for absence in absences:
        player_name = str(absence.get("joueur", "")).strip()
        for round_number in absence.get("manches") or []:
            if _is_int(round_number):
                absent_players_by_round[round_number].add(player_name)

    total_matches = 0
    for round_number in range(1, round_count + 1):
        available_count = player_count - len(absent_players_by_round.get(round_number, set()))
        match_count = available_count // 4
        if (
            tournament_mode == "badminton"
            and _is_int(tournament_courts)
            and tournament_courts > 0
        ):
            match_count = min(tournament_courts, match_count)
        total_matches += max(0, match_count)

    return total_matches


def _validate_tournament_rounds(
    tournament_rounds: int | None,
    errors: list[str],
) -> None:
    if tournament_rounds is None:
        return

    if not _is_int(tournament_rounds):
        errors.append('le nombre de manches doit être "auto" ou un entier positif.')
        return

    if tournament_rounds < 1:
        errors.append("le nombre de manches doit être au moins 1.")


def _validate_absences(
    players: list[str],
    tournament_rounds: int | None,
    absences: list[dict],
    tournament_mode: str,
    tournament_courts: int | None,
    errors: list[str],
) -> None:
    if not absences:
        return

    player_names = set(players)
    round_count = (
        tournament_rounds
        if _is_int(tournament_rounds) and tournament_rounds > 0
        else manches_par_tournoi(len(players))
    )
    absent_players_by_round = defaultdict(set)
    absent_rounds_by_player = defaultdict(set)

    for absence in absences:
        player_name = str(absence.get("joueur", "")).strip()
        rounds = absence.get("manches") or []

        if player_name not in player_names:
            errors.append(f'le joueur absent "{player_name}" est inconnu.')
            continue

        for round_number in rounds:
            if not _is_int(round_number):
                errors.append(f'la manche "{round_number}" de {player_name} doit être un entier.')
                continue

            if round_number < 1 or round_number > round_count:
                errors.append(
                    f"la manche {round_number} indiquée pour {player_name} n'existe pas."
                )
                continue

            absent_players_by_round[round_number].add(player_name)
            absent_rounds_by_player[player_name].add(round_number)

    for round_number, absent_players in sorted(absent_players_by_round.items()):
        available_count = len(players) - len(absent_players)
        if available_count < 4:
            errors.append(
                f"La manche {round_number} ne peut pas être organisée : "
                f"seulement {available_count} joueurs sont disponibles."
            )

    for player_name, absent_rounds in sorted(absent_rounds_by_player.items()):
        if len(absent_rounds) >= round_count:
            errors.append(
                f"{player_name} est absent pendant tout le tournoi. "
                "Retirez-le plutôt de la liste des participants."
            )


def _validate_tournament_metadata(
    tournament_name: str,
    tournament_date: str,
    errors: list[str],
) -> None:
    if not tournament_name.strip():
        errors.append("TOURNAMENT_NAME ne doit pas être vide.")

    if not tournament_date.strip():
        errors.append("TOURNAMENT_DATE ne doit pas être vide.")
        return

    try:
        datetime.strptime(tournament_date, "%Y-%m-%d")
    except ValueError:
        errors.append("TOURNAMENT_DATE doit respecter le format YYYY-MM-DD.")
