from config import ABSENCES, GAME_MATCH_COUNTS, GAMES, PLAYERS, TOURNAMENT_DATE, TOURNAMENT_NAME, TOURNAMENT_ROUNDS
from excel_export import ExcelExporter
from models import Player
from planning_generator import PlanningGenerator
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


def main() -> None:
    try:
        validate_configuration(
            players=PLAYERS,
            games=GAMES,
            game_match_counts=GAME_MATCH_COUNTS,
            tournament_name=TOURNAMENT_NAME,
            tournament_date=TOURNAMENT_DATE,
            tournament_rounds=TOURNAMENT_ROUNDS,
            absences=ABSENCES,
        )
    except ConfigurationError as error:
        print(error)
        return

    players = create_players()

    try:
        tournament = PlanningGenerator(
            players,
            round_count=TOURNAMENT_ROUNDS,
            absences=ABSENCES,
        ).generate_tournament()
    except ValueError as error:
        print(f"Configuration invalide :\n- {error}")
        return

    validator = Validator()
    valid = validator.validate_tournament(tournament)

    if valid:
        try:
            ExcelExporter().export(tournament)
        except RuntimeError as error:
            print(error)
            return

        print_tournament(tournament)


if __name__ == "__main__":
    main()
