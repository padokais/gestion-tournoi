from pathlib import Path

# ----------------------------
# Tournoi
# ----------------------------

NB_PLAYERS = 12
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

# ----------------------------
# Répertoires
# ----------------------------

ROOT = Path(__file__).parent

DATA = ROOT / "data"
OUTPUT = ROOT / "output"
