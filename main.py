from config import NB_PLAYERS
from models import Player
from planning_generator import PlanningGenerator
from validator import Validator


def create_players() -> list[Player]:
    return [
        Player(id=i, name=f"Joueur {i + 1}")
        for i in range(NB_PLAYERS)
    ]


def print_rounds(tournament) -> None:
    print("\n===== PLANNING DES BINÔMES =====")

    for rnd in tournament.rounds:
        print(f"\nManche {rnd.number}")

        for team in rnd.teams:
            print(f"  - {team}")


def main() -> None:
    players = create_players()

    generator = PlanningGenerator(players)
    tournament = generator.generate_rounds()

    validator = Validator()
    valid = validator.validate_rounds(tournament)

    if valid:
        print_rounds(tournament)


if __name__ == "__main__":
    main()