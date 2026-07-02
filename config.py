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

# ----------------------------
# Répertoires
# ----------------------------

ROOT = Path(__file__).parent

DATA = ROOT / "data"
OUTPUT = ROOT / "output"