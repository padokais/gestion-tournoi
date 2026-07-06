from datetime import datetime

from config import MAX_PLAYERS, MIN_PLAYERS, game_match_counts_for, manches_par_tournoi, matchs_par_manche


class ConfigurationError(ValueError):
    pass


def validate_configuration(
    *,
    players: list[str],
    games: list[str],
    game_match_counts: dict[str, int],
    tournament_name: str,
    tournament_date: str,
    tournament_rounds: int | None = None,
) -> None:
    errors = []
    cleaned_players = [player.strip() for player in players]
    cleaned_games = [game.strip() for game in games]

    _validate_players(cleaned_players, errors)
    _validate_tournament_rounds(tournament_rounds, errors)
    _validate_games(cleaned_players, cleaned_games, game_match_counts, tournament_rounds, errors)
    _validate_tournament_metadata(tournament_name, tournament_date, errors)

    if errors:
        raise ConfigurationError(
            "Configuration invalide :\n"
            + "\n".join(f"- {error}" for error in errors)
        )


def _validate_players(players: list[str], errors: list[str]) -> None:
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

    if len(players) > MAX_PLAYERS:
        errors.append(f"le tournoi doit contenir au maximum {MAX_PLAYERS} joueurs.")


def _validate_games(
    players: list[str],
    games: list[str],
    game_match_counts: dict[str, int],
    tournament_rounds: int | None,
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
        if not isinstance(quota, int) or quota <= 0:
            errors.append(f'le quota du jeu "{game}" doit être un entier strictement positif.')

    if players and MIN_PLAYERS <= len(players) <= MAX_PLAYERS:
        round_count = (
            tournament_rounds
            if isinstance(tournament_rounds, int) and tournament_rounds > 0
            else manches_par_tournoi(len(players))
        )
        required_matches = round_count * matchs_par_manche(len(players))
        effective_game_match_counts = game_match_counts_for(
            len(players),
            games,
            round_count,
            {
                game: quota
                for game, quota in game_match_counts.items()
                if isinstance(quota, int)
            },
        )
        requested_matches = sum(
            quota
            for quota in effective_game_match_counts.values()
            if isinstance(quota, int)
        )
        if requested_matches != required_matches:
            errors.append(
                f"{requested_matches} matchs demandés mais {required_matches} nécessaires."
            )


def _validate_tournament_rounds(
    tournament_rounds: int | None,
    errors: list[str],
) -> None:
    if tournament_rounds is None:
        return

    if not isinstance(tournament_rounds, int):
        errors.append('le nombre de manches doit être "auto" ou un entier positif.')
        return

    if tournament_rounds < 1:
        errors.append("le nombre de manches doit être au moins 1.")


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
