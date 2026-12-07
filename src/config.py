from pathlib import Path
import re
import unicodedata

import yaml

from game_catalog import game_metadata_for
from app_paths import application_paths, is_frozen
from team_formats import yaml_settings as team_yaml_settings

# ----------------------------
# Répertoires
# ----------------------------

ROOT = Path(__file__).parent
PROJECT_ROOT = ROOT.parent
APP_PATHS = application_paths() if is_frozen() else None

DATA = ROOT / "data"
OUTPUT = APP_PATHS.exports if APP_PATHS else ROOT / "output"
CONFIG_FILE = APP_PATHS.config if APP_PATHS else PROJECT_ROOT / "config_tournoi.yaml"

# ----------------------------
# Format du tournoi
# ----------------------------

TEAM_SIZE = 2
PLAYERS_PER_MATCH = 4
MIN_PLAYERS = 8
MAX_PLAYERS = 28
MAX_BADMINTON_PLAYERS = 60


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

DEFAULT_TOURNAMENT_NAME = "Tournoi"
DEFAULT_TOURNAMENT_DATE = "2026-07-04"
DEFAULT_TOURNAMENT_ROUNDS = None
DEFAULT_TOURNAMENT_MODE = "jeux_insolites"
DEFAULT_TOURNAMENT_COURTS = None
DEFAULT_ABSENCES = []

DEFAULT_GAMES = [
    "Cornhole",
    "Jeu de la grenouille",
    "Kubb",
    "Mölkky",
    "Palet Breton",
    "Fléchettes Danoises",
    "Bibock"
]

DEFAULT_GAME_MATCH_COUNTS = {}

# ----------------------------
# Tournoi
# ----------------------------


def load_tournament_config(config_path: Path = CONFIG_FILE) -> dict:
    if not config_path.exists():
        return _default_config()

    with config_path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file) or {}

    tournament = data.get("tournoi") or {}
    constraints = data.get("contraintes") or {}
    players = data.get("joueurs") or []
    games = data.get("jeux") or []
    teams_raw = data.get("equipes") or []

    parsed_games = _parse_games(games)
    parsed_players = [_as_string(player) for player in players]
    parsed_game_names = [_as_string(game.get("nom", "")) for game in parsed_games]
    parsed_game_rules = _game_rules_from_parsed_games(parsed_games)
    explicit_game_match_counts = {
        _as_string(game.get("nom", "")): game.get("matchs")
        for game in parsed_games
        if game.get("matchs") is not None
    }

    parsed_teams = [
        {
            "player1": _as_string(t.get("joueur1", "")),
            "player2": _as_string(t.get("joueur2", "")),
            "name": _as_string(t["nom"]) if t.get("nom") else None,
        }
        for t in teams_raw
        if isinstance(t, dict)
    ]

    return {
        "tournament_mode": _as_string(
            tournament.get("mode", DEFAULT_TOURNAMENT_MODE)
        ).strip(),
        "tournament_courts": tournament.get("terrains"),
        "tournament_name": _as_string(tournament.get("nom", "")),
        "tournament_date": _as_string(tournament.get("date", "")),
        "tournament_rounds": _parse_tournament_rounds(tournament.get("manches", "auto")),
        "tournament_rotation": _as_string(tournament.get("rotation", "manches")).strip(),
        "absences": _parse_absences(constraints.get("absences") or []),
        "players": parsed_players,
        "games": parsed_game_names,
        "game_rules": parsed_game_rules,
        "game_match_counts": game_match_counts_for(
            len(parsed_players),
            parsed_game_names,
            _parse_tournament_rounds(tournament.get("manches", "auto")),
            explicit_game_match_counts,
        ),
        # Champs spécifiques au mode poules
        "pool_teams": parsed_teams,
        "pool_count": tournament.get("poules"),
        "pool_teams_advancing": tournament.get("equipes_qualifiees", 2),
        "pool_score_target": tournament.get("score_cible", 15),
        "pool_score_min_lead": tournament.get("ecart_min", 2),
        "pool_score_max": tournament.get("score_max", 21),
        # Champs des tournois à équipes (mêlée, suisse, championnat, élimination)
        "team_format": team_yaml_settings(data),
    }


def _default_config() -> dict:
    return {
        "tournament_mode": DEFAULT_TOURNAMENT_MODE,
        "tournament_courts": DEFAULT_TOURNAMENT_COURTS,
        "tournament_name": DEFAULT_TOURNAMENT_NAME,
        "tournament_date": DEFAULT_TOURNAMENT_DATE,
        "tournament_rounds": DEFAULT_TOURNAMENT_ROUNDS,
        "tournament_rotation": "manches",
        "absences": DEFAULT_ABSENCES,
        "players": DEFAULT_PLAYERS,
        "games": DEFAULT_GAMES,
        "game_rules": {
            game: game_metadata_for(game)
            for game in DEFAULT_GAMES
            if game_metadata_for(game)
        },
        "game_match_counts": game_match_counts_for(
            len(DEFAULT_PLAYERS),
            DEFAULT_GAMES,
            DEFAULT_TOURNAMENT_ROUNDS,
        ),
    }


def _parse_games(games: list) -> list[dict]:
    parsed_games = []

    for game in games:
        if isinstance(game, dict):
            parsed_games.append(game)
        else:
            parsed_games.append({"nom": game})

    return parsed_games


def _parse_absences(absences: list) -> list[dict]:
    parsed_absences = []

    for absence in absences:
        if not isinstance(absence, dict):
            parsed_absences.append({"joueur": "", "manches": []})
            continue

        parsed_absences.append(
            {
                "joueur": _as_string(absence.get("joueur", "")),
                "manches": absence.get("manches") or [],
            }
        )

    return parsed_absences


def _game_rules_from_parsed_games(games: list[dict]) -> dict[str, dict[str, str]]:
    rules = {}

    for game in games:
        name = _as_string(game.get("nom", "")).strip()
        if not name:
            continue

        metadata = game_metadata_for(name).copy()
        icon = game.get("icone", game.get("icon", ""))
        short_rule = game.get("regle", game.get("règle", game.get("short_rule", "")))
        flow = game.get("deroulement", game.get("déroulement", game.get("flow", "")))
        distance = game.get("distance", "")
        victory_condition = game.get(
            "condition_victoire",
            game.get("victoire", game.get("victory_condition", "")),
        )
        if icon:
            metadata["icon"] = _as_string(icon).strip()
        if short_rule:
            metadata["short_rule"] = _as_string(short_rule).strip()
        if flow:
            metadata["flow"] = _as_string(flow).strip()
        if distance:
            metadata["distance"] = _as_string(distance).strip()
        if victory_condition:
            metadata["victory_condition"] = _as_string(victory_condition).strip()

        if metadata:
            metadata.setdefault("name", name)
            rules[name] = metadata

    return rules


def game_match_counts_for(
    player_count: int,
    games: list[str],
    tournament_rounds: int | None = None,
    explicit_counts: dict[str, int] | None = None,
) -> dict[str, int]:
    if not games:
        return {}

    round_count = tournament_rounds or manches_par_tournoi(player_count)
    total_matches = round_count * matchs_par_manche(player_count)
    base_count = total_matches // len(games)
    extra_matches = total_matches % len(games)
    generated_counts = {
        game: base_count + (1 if index < extra_matches else 0)
        for index, game in enumerate(games)
    }

    if explicit_counts:
        generated_counts.update(explicit_counts)

    return generated_counts


DEFAULT_GAME_MATCH_COUNTS = game_match_counts_for(
    len(DEFAULT_PLAYERS),
    DEFAULT_GAMES,
    DEFAULT_TOURNAMENT_ROUNDS,
)


def _parse_tournament_rounds(value) -> int | None:
    if value is None:
        return None

    if isinstance(value, str):
        stripped_value = value.strip()
        if not stripped_value or stripped_value.lower() == "auto":
            return None
        if stripped_value.isdigit():
            return int(stripped_value)
        return stripped_value

    return value


def _as_string(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


_TOURNAMENT_CONFIG = load_tournament_config()

PLAYERS = _TOURNAMENT_CONFIG["players"]
TOURNAMENT_MODE = _TOURNAMENT_CONFIG["tournament_mode"]
TOURNAMENT_COURTS = _TOURNAMENT_CONFIG["tournament_courts"]
TOURNAMENT_NAME = _TOURNAMENT_CONFIG["tournament_name"]
TOURNAMENT_DATE = _TOURNAMENT_CONFIG["tournament_date"]
TOURNAMENT_ROUNDS = _TOURNAMENT_CONFIG["tournament_rounds"]
ABSENCES = _TOURNAMENT_CONFIG["absences"]
GAMES = _TOURNAMENT_CONFIG["games"]
GAME_RULES = _TOURNAMENT_CONFIG["game_rules"]
GAME_MATCH_COUNTS = _TOURNAMENT_CONFIG["game_match_counts"]

NB_PLAYERS = len(PLAYERS)
NB_ROUNDS = TOURNAMENT_ROUNDS or manches_par_tournoi(NB_PLAYERS)
NB_MATCHES_PER_ROUND = matchs_par_manche(NB_PLAYERS)
NB_GAMES = len(GAMES)


def tournament_output_filename() -> str:
    normalized_name = unicodedata.normalize("NFKD", TOURNAMENT_NAME)
    ascii_name = normalized_name.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_")
    return f"{slug}_{NB_PLAYERS}_joueurs_{TOURNAMENT_DATE}.xlsx"


TOURNAMENT_OUTPUT = OUTPUT / tournament_output_filename()
