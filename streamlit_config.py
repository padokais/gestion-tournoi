from dataclasses import dataclass
import re
import unicodedata

import yaml

from config import game_match_counts_for
from models import Player, Tournament
from strategies import get_strategy
from validation_config import ConfigurationError, validate_configuration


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


def build_streamlit_config(
    *,
    mode: str,
    name: str,
    tournament_date: str,
    rounds: str | int | None,
    players_text: str,
    games_text: str = "",
    courts: int | None = None,
) -> StreamlitTournamentConfig:
    players = _lines_from_text(players_text)
    games = _lines_from_text(games_text) if mode == "jeux_insolites" else []
    round_count = _parse_round_count(rounds)
    game_match_counts = (
        game_match_counts_for(len(players), games, round_count)
        if mode == "jeux_insolites" and games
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
        absences=[],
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
    )


def generate_from_streamlit_config(
    configuration: StreamlitTournamentConfig,
) -> Tournament:
    players = [
        Player(id=index, name=name)
        for index, name in enumerate(configuration.players)
    ]
    tournament = get_strategy(configuration.mode).generate_tournament(
        players,
        round_count=configuration.round_count,
        absences=[],
        courts=configuration.courts,
        games=configuration.games,
        game_match_counts=configuration.game_match_counts,
    )
    tournament.name = configuration.name
    tournament.date = configuration.date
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

    data = {
        "tournoi": tournament,
        "joueurs": configuration.players,
    }
    if configuration.mode == "jeux_insolites":
        data["jeux"] = configuration.games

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
