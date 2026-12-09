"""
Génération complète d'un tournoi de jeux insolites depuis le fichier YAML
(utilisée par la ligne de commande).
"""

from pathlib import Path

from config import (
    ABSENCES,
    GAME_MATCH_COUNTS,
    GAME_RULES,
    GAMES,
    PLAYERS,
    TOURNAMENT_COURTS,
    TOURNAMENT_DATE,
    TOURNAMENT_MODE,
    TOURNAMENT_NAME,
    TOURNAMENT_ROUNDS,
)
from excel_export import ExcelExporter
from models import Player
from strategies import get_strategy
from validation_config import ConfigurationError, validate_configuration
from validator import Validator


def create_players() -> list[Player]:
    return [
        Player(id=i, name=name.strip())
        for i, name in enumerate(PLAYERS)
    ]


def print_tournament(tournament) -> None:
    print("\n===== PLANNING =====")

    for rnd in tournament.rounds:
        print(f"\nManche {rnd.number}")

        for index, match in enumerate(rnd.matches, start=1):
            print(f"  Match {index} [{match.game}] : {match}")


def main() -> Path | None:
    try:
        validate_configuration(
            players=PLAYERS,
            games=GAMES,
            game_match_counts=GAME_MATCH_COUNTS,
            tournament_name=TOURNAMENT_NAME,
            tournament_date=TOURNAMENT_DATE,
            tournament_mode=TOURNAMENT_MODE,
            tournament_courts=TOURNAMENT_COURTS,
            tournament_rounds=TOURNAMENT_ROUNDS,
            absences=ABSENCES,
        )
    except ConfigurationError as error:
        print(error)
        return

    players = create_players()

    try:
        strategy = get_strategy(TOURNAMENT_MODE)
        tournament = strategy.generate_tournament(
            players,
            round_count=TOURNAMENT_ROUNDS,
            absences=ABSENCES,
            courts=TOURNAMENT_COURTS,
            games=GAMES if TOURNAMENT_MODE == "jeux_insolites" else None,
            game_match_counts=(
                GAME_MATCH_COUNTS if TOURNAMENT_MODE == "jeux_insolites" else None
            ),
        )
        tournament.name = TOURNAMENT_NAME
        tournament.date = TOURNAMENT_DATE
        tournament.game_rules = GAME_RULES
        tournament.absences = ABSENCES
    except (ValueError, NotImplementedError) as error:
        print(f"Configuration invalide :\n- {error}")
        return

    valid = (
        Validator().validate_tournament(tournament)
        if TOURNAMENT_MODE == "jeux_insolites"
        else True
    )

    if valid:
        try:
            output_path = ExcelExporter().export(tournament)
        except RuntimeError as error:
            print(error)
            return

        print_tournament(tournament)
        return output_path

    return None


if __name__ == "__main__":
    main()
