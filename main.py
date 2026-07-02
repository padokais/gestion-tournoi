from config import NB_PLAYERS

from models import Player

from planning_generator import PlanningGenerator

from validator import Validator


def create_players():

    players = []

    for i in range(NB_PLAYERS):

        players.append(

            Player(

                id=i,

                name=f"Joueur {i+1}"
            )

        )

    return players


def main():

    players = create_players()

    generator = PlanningGenerator(players)

    pairs = generator.generate_all_pairs()

    validator = Validator()

    validator.validate_pairs(pairs)

    print()

    print("Premier binôme :")

    print(pairs[0])

    print()

    print("Dernier binôme :")

    print(pairs[-1])


if __name__ == "__main__":

    main()