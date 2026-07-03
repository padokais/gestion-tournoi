from config import PLAYERS
from excel_export import ExcelExporter
from models import Player
from planning_generator import PlanningGenerator
from validator import Validator


def create_players() -> list[Player]:
    return [
        Player(id=i, name=name)
        for i, name in enumerate(PLAYERS)
    ]


def print_tournament(tournament) -> None:
    print("\n===== PLANNING =====")

    for rnd in tournament.rounds:
        print(f"\nManche {rnd.number}")

        for index, match in enumerate(rnd.matches, start=1):
            print(f"  Match {index} [{match.game}] : {match}")


def main() -> None:
    players = create_players()

    tournament = PlanningGenerator(players).generate_tournament()

    validator = Validator()
    valid = validator.validate_tournament(tournament)

    if valid:
        ExcelExporter().export(tournament)
        print_tournament(tournament)


if __name__ == "__main__":
    main()
