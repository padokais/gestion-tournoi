from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GameRule:
    id: str
    name: str
    icon: str
    short_rule: str
    distance: str
    victory_condition: str
    default_priority: int

    def to_yaml_dict(self) -> dict[str, str]:
        return {
            "nom": self.name,
            "icone": self.icon,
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
        id="cornhole",
        name="Cornhole",
        icon="🟦",
        short_rule=(
            "Lancer 4 sacs à tour de rôle. Les sacs restent sur la planche "
            "jusqu'à la fin de la manche. Un sac touchant le sol avant la "
            "planche vaut 0 point. Les sacs peuvent être éjectés. "
            "Trou : 3 points ; planche : 1 point. "
            "Le score de la manche est calculé par différence."
        ),
        distance="8 m",
        victory_condition="Atteindre ou dépasser 21 points.",
        default_priority=1,
    ),
    GameRule(
        id="molkky",
        name="Mölkky",
        icon="🎳",
        short_rule=(
            "Faire tomber les quilles pour marquer soit la valeur d'une "
            "quille tombée seule, soit le nombre de quilles tombées. "
            "Si un joueur ou une équipe ne touche aucune quille pendant "
            "3 lancers consécutifs, la partie est perdue."
        ),
        distance="4 m",
        victory_condition=(
            "Atteindre exactement 50 points. "
            "En cas de dépassement, le score revient à 25 points."
        ),
        default_priority=2,
    ),
    GameRule(
        id="palet-breton",
        name="Palet breton",
        icon="🟤",
        short_rule=(
            "Lancer les palets au plus près du maître sur la planche. "
            "Chaque équipe dispose de 3 tentatives pour poser le maître ; "
            "en cas d'échec, l'adversaire essaie à son tour. "
            "Une fois le maître posé, l'équipe commence avec 2 palets. "
            "Un palet touchant le sol avant la planche ne compte pas. "
            "La manche est rejouée si le maître tombe de la planche."
        ),
        distance="5 m",
        victory_condition="Atteindre ou dépasser 13 points.",
        default_priority=3,
    ),
    GameRule(
        id="bibock",
        name="Bibock",
        icon="🪵",
        short_rule=(
            "Lancer les bocks au plus près du maître. "
            "Sur le maître : 5 points ; sous le maître : 1 point ; "
            "sur un autre bock : capture du bock. "
            "Pour un bock ou un groupe de bocks, la pointe la plus proche "
            "du maître est prise en compte. "
            "L'équipe qui possède le plus de bocks commence la manche "
            "suivante ; à défaut, celle qui a marqué le plus de points. "
            "Un bock vertical est neutre et reste en place jusqu'à ce qu'il tombe. "
            "Le maître n'est pas replacé pendant la partie."
        ),
        distance="3,5 m",
        victory_condition=(
            "Atteindre ou dépasser 16 points, "
            "ou capturer tous les bocks adverses."
        ),
        default_priority=4,
    ),
    GameRule(
        id="jeu-grenouille",
        name="Jeu de la grenouille",
        icon="🐸",
        short_rule=(
            "Lancer les palets dans les différentes ouvertures de la table "
            "et compter les points selon le barème indiqué sur le jeu."
        ),
        distance="2,5 m",
        victory_condition=(
            "Obtenir le meilleur score après "
            "5 séries de 10 palets par joueur."
        ),
        default_priority=5,
    ),
    GameRule(
        id="flechettes-danoises",
        name="Fléchettes danoises",
        icon="🎯",
        short_rule=(
            "Chaque joueur effectue 10 volées de 3 fléchettes. "
            "Une fléchette ne compte que si elle reste plantée. "
            "Un bonus est accordé lorsque les 3 fléchettes d'une même "
            "volée sont plantées dans la même zone."
        ),
        distance="15 m",
        victory_condition="Obtenir le meilleur score total.",
        default_priority=6,
    ),
    GameRule(
        id="kubb",
        name="Kubb",
        icon="👑",
        short_rule="Détruire les kubbs adverses au lancer par-dessous, puis renverser le Roi.",
        distance="Terrain 5 x 8 m",
        victory_condition="Première équipe à renverser tous les kubbs adverses puis le Roi.",
        default_priority=7,
    ),
    GameRule(
        id="petanque",
        name="Pétanque",
        icon="⚪",
        short_rule="Lancer les boules au plus près du cochonnet selon le matériel disponible.",
        distance="Distance à adapter selon le terrain et le public.",
        victory_condition="Obtenir le meilleur score selon le format choisi par l'organisateur.",
        default_priority=8,
    ),
    GameRule(
        id="flechettes-classiques",
        name="Fléchettes classiques",
        icon="🎯",
        short_rule="Lancer les fléchettes sur une cible classique en respectant le format retenu.",
        distance="Distance à adapter à la cible et au matériel.",
        victory_condition="Obtenir le meilleur score ou atteindre l'objectif fixé.",
        default_priority=9,
    ),
    GameRule(
        id="tournoi-chevalier",
        name="Tournoi de chevalier",
        icon="🛡️",
        short_rule="Réaliser une épreuve d'adresse inspirée d'un tournoi de chevalier.",
        distance="Dépend du matériel utilisé.",
        victory_condition="Réussir le plus grand nombre d'objectifs ou obtenir le meilleur score.",
        default_priority=10,
    ),
    GameRule(
        id="chamboule-tout",
        name="Chamboule-tout",
        icon="🥫",
        short_rule="Lancer des projectiles pour faire tomber le plus d'éléments possible.",
        distance="Dépend de la taille de la cible et du matériel.",
        victory_condition="Faire tomber le plus d'éléments ou atteindre l'objectif fixé.",
        default_priority=11,
    ),
    GameRule(
        id="anneaux",
        name="Anneaux",
        icon="⭕",
        short_rule="Lancer des anneaux vers une cible en respectant le barème prévu.",
        distance="Dépend de la cible et du matériel.",
        victory_condition="Obtenir le meilleur score.",
        default_priority=12,
    ),
    GameRule(
        id="tir-corde",
        name="Tir à la corde",
        icon="🪢",
        short_rule="Deux équipes tirent sur une corde jusqu'à faire franchir la marque adverse.",
        distance="Zone à adapter selon l'espace disponible.",
        victory_condition="Faire franchir la marque à l'équipe adverse selon le format choisi.",
        default_priority=13,
    ),
    GameRule(
        id="course-sac",
        name="Course en sac",
        icon="🏁",
        short_rule="Avancer dans un sac jusqu'à la ligne d'arrivée.",
        distance="Parcours à adapter selon l'espace et les participants.",
        victory_condition="Terminer le parcours le plus rapidement.",
        default_priority=14,
    ),
    GameRule(
        id="lancer-precision",
        name="Lancer de précision",
        icon="🎯",
        short_rule="Lancer un objet vers une cible en privilégiant la précision.",
        distance="Dépend de l'objet lancé et de la cible.",
        victory_condition="Obtenir le meilleur score selon le barème de précision.",
        default_priority=15,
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


def game_display_label(game_name: str) -> str:
    metadata = game_metadata_for(game_name)
    icon = metadata.get("icon", "")
    return f"{icon} {game_name}".strip()


def formatted_game_rule(game_name: str, metadata: dict[str, str] | None = None) -> str:
    data = metadata or game_metadata_for(game_name)
    icon = data.get("icon", "")
    label = f"{icon} {game_name}".strip()
    objective = data.get("objective") or data.get("short_rule") or "Objectif à compléter."
    flow = data.get("flow") or data.get("short_rule") or "Déroulement à compléter."
    distance = data.get("distance") or "Distance à préciser."
    victory = data.get("victory_condition") or "Condition de victoire à préciser."
    return (
        f"{label}\n"
        f"Objectif : {objective}\n"
        f"Déroulement : {flow}\n"
        f"Distance : {distance}\n"
        f"Victoire : {victory}"
    )
