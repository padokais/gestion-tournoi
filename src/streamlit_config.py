"""
Du formulaire au tournoi : transforme les champs saisis en configuration,
en YAML et en tournoi généré.
"""

from dataclasses import dataclass, field
import re
import unicodedata

import yaml

from badminton_continuous import CONTINUOUS_ROTATION, ROUND_ROTATION, create_continuous_tournament
from badminton_rounds import (
    MAXIMUM_PLAY_TIME,
    badminton_round_plan,
)
from config import game_match_counts_for
from game_catalog import game_metadata_for
from models import Player, Tournament
from strategies import get_strategy
from validation_config import ConfigurationError, validate_configuration


PLAYER_LEVELS: dict[str, int] = {
    "débutant": 1,
    "debutant": 1,
    "intermédiaire": 2,
    "intermediaire": 2,
    "confirmé": 3,
    "confirme": 3,
}
UNKNOWN_LEVEL = "inconnu"
PLAYER_GENDERS: dict[str, str] = {"h": "H", "homme": "H", "f": "F", "femme": "F"}


@dataclass(frozen=True)
class StreamlitTournamentConfig:
    mode: str
    name: str
    date: str
    round_count: int | None
    players: list[str]
    games: list[str]
    courts: int | None
    game_match_counts: dict[str, int]
    game_rules: dict[str, dict[str, str]]
    absences: list[dict]
    badminton_round_strategy: str | None = None
    badminton_matches_by_round: list[int] | None = None
    player_levels: dict[str, int] = field(default_factory=dict)
    seed_by_level: bool = False
    badminton_rotation: str = ROUND_ROTATION
    player_genders: dict[str, str] = field(default_factory=dict)


def build_streamlit_config(
    *,
    mode: str,
    name: str,
    tournament_date: str,
    rounds: str | int | None,
    players_text: str,
    games_text: str = "",
    selected_games: list[str] | None = None,
    custom_games: list[dict] | None = None,
    ordered_games: list[dict] | None = None,
    courts: int | None = None,
    absences: list[dict] | None = None,
    badminton_round_strategy: str | None = None,
    seed_by_level: bool = False,
    player_levels: dict[str, int] | None = None,
    badminton_rotation: str = ROUND_ROTATION,
    player_genders: dict[str, str] | None = None,
) -> StreamlitTournamentConfig:
    players, text_levels, text_genders = parse_players(players_text)
    # Ce qui est choisi à l'écran complète (et remplace) ce qui est écrit dans la liste.
    player_levels = {**text_levels, **(player_levels or {})}
    player_genders = {**text_genders, **(player_genders or {})}
    games, game_rules = _games_and_rules(
        mode=mode,
        games_text=games_text,
        selected_games=selected_games,
        custom_games=custom_games,
        ordered_games=ordered_games,
    )
    parsed_absences = _clean_absences(absences or [])
    round_count = _parse_round_count(rounds)
    strategy = None
    badminton_matches_by_round = None
    continuous = mode in ("badminton", "jeux_insolites") and badminton_rotation == CONTINUOUS_ROTATION
    if continuous:
        round_count = None
    elif mode == "badminton" and round_count is None:
        strategy = badminton_round_strategy or MAXIMUM_PLAY_TIME
        plan = badminton_round_plan(
            len(players),
            courts or 0,
            strategy,
        )
        round_count = plan.round_count
        badminton_matches_by_round = plan.matches_by_round
    elif mode == "badminton" and isinstance(round_count, int):
        badminton_matches_by_round = None
    # En rotation continue, chaque jeu est un atelier : pas de quotas par manche.
    game_match_counts = (
        game_match_counts_for(len(players), games, round_count)
        if mode == "jeux_insolites" and games and not continuous
        else {}
    )

    validate_configuration(
        players=players,
        games=games,
        game_match_counts=game_match_counts,
        tournament_name=name.strip(),
        tournament_date=tournament_date,
        tournament_mode=mode,
        tournament_courts=courts if mode == "badminton" else None,
        tournament_rounds=round_count,
        absences=parsed_absences,
        continuous=continuous,
    )

    return StreamlitTournamentConfig(
        mode=mode,
        name=name.strip(),
        date=tournament_date,
        round_count=round_count,
        players=players,
        games=games,
        courts=courts if mode == "badminton" else None,
        game_match_counts=game_match_counts,
        game_rules=game_rules,
        absences=parsed_absences,
        badminton_round_strategy=strategy,
        badminton_matches_by_round=badminton_matches_by_round,
        player_levels=player_levels,
        seed_by_level=seed_by_level and bool(player_levels),
        badminton_rotation=CONTINUOUS_ROTATION if continuous else ROUND_ROTATION,
        player_genders=player_genders,
    )


def generate_from_streamlit_config(
    configuration: StreamlitTournamentConfig,
) -> Tournament:
    players = [
        Player(
            id=index,
            name=name,
            level=configuration.player_levels.get(name),
            gender=configuration.player_genders.get(name),
        )
        for index, name in enumerate(configuration.players)
    ]
    if configuration.badminton_rotation == CONTINUOUS_ROTATION:
        workshops = configuration.games if configuration.mode == "jeux_insolites" else None
        tournament = create_continuous_tournament(
            players,
            configuration.courts,
            seed_by_level=configuration.seed_by_level,
            games=workshops,
        )
        tournament.name = configuration.name
        tournament.date = configuration.date
        if workshops:
            tournament.game_rules = configuration.game_rules
        return tournament

    extra_kwargs = {}
    if configuration.mode == "badminton":
        extra_kwargs["seed_by_level"] = configuration.seed_by_level
    tournament = get_strategy(configuration.mode).generate_tournament(
        players,
        round_count=configuration.round_count,
        absences=configuration.absences,
        courts=configuration.courts,
        games=configuration.games,
        game_match_counts=configuration.game_match_counts,
        match_count=(
            configuration.badminton_matches_by_round[0]
            if configuration.badminton_matches_by_round
            else None
        ),
        **extra_kwargs,
    )
    tournament.name = configuration.name
    tournament.date = configuration.date
    tournament.match_counts_by_round = configuration.badminton_matches_by_round
    tournament.game_order = list(configuration.games)
    tournament.game_rules = configuration.game_rules
    tournament.absences = configuration.absences
    return tournament


def configuration_to_yaml(configuration: StreamlitTournamentConfig) -> str:
    tournament = {
        "mode": configuration.mode,
        "nom": configuration.name,
        "date": configuration.date,
        "manches": configuration.round_count or "auto",
    }
    if configuration.mode == "badminton":
        tournament["terrains"] = configuration.courts
    if configuration.badminton_rotation == CONTINUOUS_ROTATION:
        tournament["rotation"] = CONTINUOUS_ROTATION

    _level_label = {1: "débutant", 2: "intermédiaire", 3: "confirmé"}
    players_yaml = [
        ";".join(
            [name]
            + ([_level_label[configuration.player_levels[name]]] if name in configuration.player_levels else [])
            + ([configuration.player_genders[name]] if name in configuration.player_genders else [])
        )
        for name in configuration.players
    ]
    data = {
        "tournoi": tournament,
        "joueurs": players_yaml,
    }
    if configuration.mode == "jeux_insolites":
        data["jeux"] = [
            _game_yaml_entry(game, configuration.game_rules.get(game, {}))
            for game in configuration.games
        ]
    if configuration.absences:
        data["contraintes"] = {
            "absences": configuration.absences,
        }

    return yaml.safe_dump(
        data,
        allow_unicode=True,
        sort_keys=False,
    )


def streamlit_output_filename(configuration: StreamlitTournamentConfig) -> str:
    normalized_name = unicodedata.normalize("NFKD", configuration.name)
    ascii_name = normalized_name.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_")
    return (
        f"{slug}_{len(configuration.players)}_joueurs_"
        f"{configuration.date}.xlsx"
    )


def _lines_from_text(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines()]


def _parse_players_with_levels(
    players_text: str,
) -> tuple[list[str], dict[str, int]]:
    names, levels, _genders = parse_players(players_text)
    return names, levels


def parse_players(players_text: str) -> tuple[list[str], dict[str, int], dict[str, str]]:
    """« Nom;niveau;H » : niveau et genre facultatifs, dans n'importe quel ordre."""
    names: list[str] = []
    levels: dict[str, int] = {}
    genders: dict[str, str] = {}
    for raw in players_text.splitlines():
        line = raw.strip()
        if ";" not in line:
            names.append(line)
            continue
        name, *fields = (part.strip() for part in line.split(";"))
        level = gender = None
        recognized = bool(name)
        for value in fields:
            key = value.lower()
            key_ascii = unicodedata.normalize("NFKD", key).encode("ascii", "ignore").decode("ascii")
            if level is None and (PLAYER_LEVELS.get(key) or PLAYER_LEVELS.get(key_ascii)):
                level = PLAYER_LEVELS.get(key) or PLAYER_LEVELS.get(key_ascii)
            elif key == UNKNOWN_LEVEL:
                continue  # niveau laissé à estimer d'après les résultats
            elif gender is None and key in PLAYER_GENDERS:
                gender = PLAYER_GENDERS[key]
            else:
                recognized = False
        if not recognized:
            names.append(line)
            continue
        names.append(name)
        if level is not None:
            levels[name] = level
        if gender is not None:
            genders[name] = gender
    return names, levels, genders


def _games_and_rules(
    *,
    mode: str,
    games_text: str,
    selected_games: list[str] | None,
    custom_games: list[dict] | None,
    ordered_games: list[dict] | None,
) -> tuple[list[str], dict[str, dict[str, str]]]:
    if mode != "jeux_insolites":
        return [], {}

    if ordered_games is not None:
        return _ordered_games_and_rules(ordered_games)

    games = (
        [game.strip() for game in selected_games or [] if game.strip()]
        if selected_games is not None
        else _lines_from_text(games_text)
    )
    rules = {
        game: game_metadata_for(game)
        for game in games
        if game_metadata_for(game)
    }

    for custom_game in custom_games or []:
        name = str(custom_game.get("nom", "")).strip()
        if not name:
            games.append("")
            continue
        games.append(name)
        rules[name] = {
            "name": name,
            "icon": str(custom_game.get("icone", custom_game.get("icon", ""))).strip(),
            "short_rule": str(custom_game.get("regle", "")).strip(),
            "flow": str(custom_game.get("deroulement", custom_game.get("flow", ""))).strip(),
            "distance": str(custom_game.get("distance", "")).strip(),
            "victory_condition": str(custom_game.get("condition_victoire", "")).strip(),
        }

    return games, rules


def _ordered_games_and_rules(
    ordered_games: list[dict],
) -> tuple[list[str], dict[str, dict[str, str]]]:
    games = []
    rules = {}

    for game in ordered_games:
        name = str(game.get("nom", "")).strip()
        if not name:
            games.append("")
            continue

        games.append(name)
        metadata = game_metadata_for(name).copy()
        if game.get("type") == "custom" or any(
            str(game.get(field, "")).strip()
            for field in ("icone", "icon", "regle", "deroulement", "flow", "distance", "condition_victoire")
        ):
            metadata.update(
                {
                    "name": name,
                    "icon": str(game.get("icone", game.get("icon", ""))).strip(),
                    "short_rule": str(game.get("regle", "")).strip(),
                    "flow": str(game.get("deroulement", game.get("flow", ""))).strip(),
                    "distance": str(game.get("distance", "")).strip(),
                    "victory_condition": str(game.get("condition_victoire", "")).strip(),
                }
            )

        if metadata:
            rules[name] = metadata

    return games, rules


def _game_yaml_entry(game: str, metadata: dict[str, str]) -> str | dict[str, str]:
    if not metadata:
        return game
    entry = {
        "nom": game,
        "regle": metadata.get("short_rule", ""),
        "distance": metadata.get("distance", ""),
        "condition_victoire": metadata.get("victory_condition", ""),
    }
    if metadata.get("icon"):
        entry["icone"] = metadata["icon"]
    if metadata.get("flow"):
        entry["deroulement"] = metadata["flow"]
    return entry


def _clean_absences(absences: list[dict]) -> list[dict]:
    cleaned_absences = []
    for absence in absences:
        player = str(absence.get("joueur", "")).strip()
        rounds = [
            round_number
            for round_number in absence.get("manches", [])
            if isinstance(round_number, int)
        ]
        if player or rounds:
            cleaned_absences.append({"joueur": player, "manches": rounds})
    return cleaned_absences


def _parse_round_count(value: str | int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped_value = value.strip()
        if not stripped_value or stripped_value.lower() == "auto":
            return None
        if stripped_value.isdigit():
            return int(stripped_value)
        raise ConfigurationError(
            'Configuration invalide :\n- le nombre de manches doit être "auto" '
            "ou un entier positif."
        )
    return value
