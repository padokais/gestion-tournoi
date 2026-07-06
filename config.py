from pathlib import Path
import re
import unicodedata

import yaml

# ----------------------------
# Répertoires
# ----------------------------

ROOT = Path(__file__).parent

DATA = ROOT / "data"
OUTPUT = ROOT / "output"
CONFIG_FILE = ROOT / "config_tournoi.yaml"

# ----------------------------
# Format du tournoi
# ----------------------------

TEAM_SIZE = 2
PLAYERS_PER_MATCH = 4
MIN_PLAYERS = 8
MAX_PLAYERS = 28


def matchs_par_manche(nb_joueurs: int) -> int:
    return nb_joueurs // PLAYERS_PER_MATCH


def joueurs_actifs_par_manche(nb_joueurs: int) -> int:
    return matchs_par_manche(nb_joueurs) * PLAYERS_PER_MATCH


def joueurs_au_repos_par_manche(nb_joueurs: int) -> int:
    return nb_joueurs - joueurs_actifs_par_manche(nb_joueurs)


def manches_par_tournoi(nb_joueurs: int) -> int:
    if nb_joueurs % 2:
        return nb_joueurs
    return nb_joueurs - 1

# ----------------------------
# Configuration par défaut
# ----------------------------

DEFAULT_PLAYERS = [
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

DEFAULT_TOURNAMENT_NAME = "Tournoi jeux insolites"
DEFAULT_TOURNAMENT_DATE = "2026-07-04"

DEFAULT_GAMES = [
    "Cornhole",
    "Jeu de la grenouille",
    "Kubb",
    "Mölkky",
    "Palet Breton",
    "Fléchettes Danoises",
    "Bibock"
]

DEFAULT_GAME_MATCH_COUNTS = {
    "Cornhole": 5,
    "Jeu de la grenouille": 5,
    "Kubb": 4,
    "Mölkky": 5,
    "Palet Breton": 5,
    "Fléchettes Danoises": 4,
    "Bibock": 5,
}

# ----------------------------
# Tournoi
# ----------------------------


def load_tournament_config(config_path: Path = CONFIG_FILE) -> dict:
    if not config_path.exists():
        return _default_config()

    with config_path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}

    tournament = data.get("tournoi") or {}
    players = data.get("joueurs") or []
    games = data.get("jeux") or []

    parsed_games = [
        game
        if isinstance(game, dict)
        else {"nom": "", "matchs": None}
        for game in games
    ]

    return {
        "tournament_name": _as_string(tournament.get("nom", "")),
        "tournament_date": _as_string(tournament.get("date", "")),
        "players": [_as_string(player) for player in players],
        "games": [_as_string(game.get("nom", "")) for game in parsed_games],
        "game_match_counts": {
            _as_string(game.get("nom", "")): game.get("matchs")
            for game in parsed_games
        },
    }


def _default_config() -> dict:
    return {
        "tournament_name": DEFAULT_TOURNAMENT_NAME,
        "tournament_date": DEFAULT_TOURNAMENT_DATE,
        "players": DEFAULT_PLAYERS,
        "games": DEFAULT_GAMES,
        "game_match_counts": DEFAULT_GAME_MATCH_COUNTS,
    }


def _as_string(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


_TOURNAMENT_CONFIG = load_tournament_config()

PLAYERS = _TOURNAMENT_CONFIG["players"]
TOURNAMENT_NAME = _TOURNAMENT_CONFIG["tournament_name"]
TOURNAMENT_DATE = _TOURNAMENT_CONFIG["tournament_date"]
GAMES = _TOURNAMENT_CONFIG["games"]
GAME_MATCH_COUNTS = _TOURNAMENT_CONFIG["game_match_counts"]

NB_PLAYERS = len(PLAYERS)
NB_ROUNDS = manches_par_tournoi(NB_PLAYERS)
NB_MATCHES_PER_ROUND = matchs_par_manche(NB_PLAYERS)
NB_GAMES = len(GAMES)


def tournament_output_filename() -> str:
    normalized_name = unicodedata.normalize("NFKD", TOURNAMENT_NAME)
    ascii_name = normalized_name.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_")
    return f"{slug}_{TOURNAMENT_DATE}.xlsx"


TOURNAMENT_OUTPUT = OUTPUT / tournament_output_filename()
