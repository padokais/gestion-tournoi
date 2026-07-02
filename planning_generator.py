from models import Player, Team, Round, Tournament


class PlanningGenerator:
    def __init__(self, players: list[Player]):
        if len(players) % 2 != 0:
            raise ValueError("Le nombre de joueurs doit être pair.")
        self.players = players

    def generate_rounds(self) -> Tournament:
        """
        Génère les 11 manches de 6 binômes.

        Méthode : round-robin / circle method.
        Résultat :
        - chaque binôme existe une seule fois ;
        - chaque joueur joue exactement une fois par manche ;
        - 66 binômes au total pour 12 joueurs.
        """

        players = self.players[:]
        nb_players = len(players)
        rounds: list[Round] = []

        for round_index in range(nb_players - 1):
            teams: list[Team] = []

            for i in range(nb_players // 2):
                p1 = players[i]
                p2 = players[nb_players - 1 - i]
                teams.append(Team(p1, p2))

            rounds.append(
                Round(
                    number=round_index + 1,
                    teams=teams,
                )
            )

            # Rotation en gardant le premier joueur fixe
            players = (
                [players[0]]
                + [players[-1]]
                + players[1:-1]
            )

        return Tournament(
            players=self.players,
            rounds=rounds,
        )