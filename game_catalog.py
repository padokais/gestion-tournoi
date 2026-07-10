from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GameRule:
    name: str
    short_rule: str
    distance: str
    victory_condition: str
    default_priority: int

    def to_yaml_dict(self) -> dict[str, str]:
        return {
            "nom": self.name,
            "regle": self.short_rule,
            "distance": self.distance,
            "condition_victoire": self.victory_condition,
        }

    def to_metadata(self) -> dict[str, str]:
        data = asdict(self)
        data.pop("default_priority")
        return data


GAME_CATALOG = [
    GameRule(
        name="Cornhole",
        short_rule="Lancer les sacs sur la planche ou dans le trou, avec comptage par différence entre les équipes.",
        distance="8 m",
        victory_condition="Première équipe à 21 points.",
        default_priority=1,
    ),
    GameRule(
        name="Mölkky",
        short_rule="Faire tomber les quilles pour marquer soit la valeur d'une quille seule, soit le nombre de quilles tombées.",
        distance="4 m",
        victory_condition="Atteindre exactement 50 points, dépassement = retour à 25.",
        default_priority=2,
    ),
    GameRule(
        name="Palet breton",
        short_rule="Lancer les palets au plus près du maître sur une planche.",
        distance="5 m",
        victory_condition="Deux manches gagnantes de 13 points.",
        default_priority=3,
    ),
    GameRule(
        name="Bibock",
        short_rule="Lancer les pièces dans la cible en respectant le barème de score.",
        distance="3,5 m",
        victory_condition="Deux manches gagnantes de 16 points.",
        default_priority=4,
    ),
    GameRule(
        name="Jeu de la grenouille",
        short_rule="Lancer les palets dans les ouvertures de la table et compter selon le barème.",
        distance="2,5 m",
        victory_condition="Meilleur score après 5 séries de 10 palets par joueur.",
        default_priority=5,
    ),
    GameRule(
        name="Fléchettes danoises",
        short_rule="Lancer 10 volées de 3 fléchettes par joueur, fléchette comptée seulement si elle est plantée.",
        distance="Environ 15 m",
        victory_condition="Meilleur score, avec bonus si 3 fléchettes sont dans la même zone.",
        default_priority=6,
    ),
    GameRule(
        name="Kubb",
        short_rule="Détruire les kubbs adverses au lancer par-dessous, puis renverser le Roi.",
        distance="Terrain 5 x 8 m",
        victory_condition="Première équipe à renverser tous les kubbs adverses puis le Roi.",
        default_priority=7,
    ),
]


CATALOG_BY_NAME = {
    game.name: game
    for game in sorted(GAME_CATALOG, key=lambda item: item.default_priority)
}


def catalog_game_names() -> list[str]:
    return list(CATALOG_BY_NAME)


def game_metadata_for(game_name: str) -> dict[str, str]:
    game = CATALOG_BY_NAME.get(game_name)
    return game.to_metadata() if game else {}
