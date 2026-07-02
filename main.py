from config import NB_PLAYERS
from models import Player
from planning_generator import PlanningGenerator
from validator import Validator


def create_players() -> list[Player]:
    return [
        Player(id=i, name=f"Joueur {i + 1}")
        for i in range(NB_PLAYERS)
    ]


def print_tournament(tournament) -> None:
    print("\n===== PLANNING DES MATCHS =====")

    for rnd in tournament.rounds:
        print(f"\nManche {rnd.number}")

        for i, match in enumerate(rnd.matches, start=1):
            print(f"  Match {i} [{match.game}] : {match}")


def main() -> None:
    players = create_players()

    generator = PlanningGenerator(players)
    tournament = generator.generate_tournament()

    validator = Validator()
    valid = validator.validate_tournament(tournament)

    if valid:
        print_tournament(tournament)


if __name__ == "__main__":
    main()