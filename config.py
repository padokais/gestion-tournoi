from pathlib import Path
import re
import unicodedata

# ----------------------------
# Tournoi
# ----------------------------

PLAYERS = [
    "Joueur 1",
    "Joueur 2",
    "Joueur 3",
    "Joueur 4",
    "Joueur 5",
    "Joueur 6",
    "Joueur 7",
    "Joueur 8",
    "Joueur 9",
    "Joueur 10",
    "Joueur 11",
    "Joueur 12",
]

TOURNAMENT_NAME = "Tournoi jeux insolites"
TOURNAMENT_DATE = "2026-07-04"

NB_PLAYERS = len(PLAYERS)
NB_ROUNDS = 11
NB_MATCHES_PER_ROUND = 3
NB_GAMES = 7

GAMES = [
    "Cornhole",
    "Jeu de la grenouille",
    "Kubb",
    "Mölkky",
    "Palet Breton",
    "Fléchettes Danoises",
    "Bibock"
]

GAME_MATCH_COUNTS = {
    "Cornhole": 5,
    "Jeu de la grenouille": 5,
    "Kubb": 4,
    "Mölkky": 5,
    "Palet Breton": 5,
    "Fléchettes Danoises": 4,
    "Bibock": 5,
}

if len(set(PLAYERS)) != len(PLAYERS):
    raise ValueError("Les noms des joueurs doivent être uniques.")

if set(GAMES) != set(GAME_MATCH_COUNTS):
    raise ValueError("Les jeux et les quotas GAME_MATCH_COUNTS doivent correspondre.")

# ----------------------------
# Répertoires
# ----------------------------

ROOT = Path(__file__).parent

DATA = ROOT / "data"
OUTPUT = ROOT / "output"


def tournament_output_filename() -> str:
    normalized_name = unicodedata.normalize("NFKD", TOURNAMENT_NAME)
    ascii_name = normalized_name.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_")
    return f"{slug}_{TOURNAMENT_DATE}.xlsx"


TOURNAMENT_OUTPUT = OUTPUT / tournament_output_filename()
