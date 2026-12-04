from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import unicodedata
from uuid import uuid4

from dynamic_tournament import TournamentState
from models import Match, Player, Round, Team, Tournament
from streamlit_config import StreamlitTournamentConfig
from app_paths import application_paths, is_frozen


STATE_SCHEMA_VERSION = 1
STATE_DIRECTORY = application_paths().states if is_frozen() else Path("state")


class StatePersistenceError(ValueError):
    pass


class UnknownStateSchemaError(StatePersistenceError):
    pass


def save_streamlit_state(
    *,
    tournament: Tournament,
    configuration: StreamlitTournamentConfig,
    tournament_state: TournamentState,
    played_rounds: list[Round],
    ranking: list[dict],
    current_round: int,
    state_id: str | None = None,
    path: str | Path | None = None,
    state_directory: str | Path = STATE_DIRECTORY,
) -> Path:
    target_path = (
        Path(path)
        if path is not None
        else unique_state_path(configuration, state_directory)
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    payload = streamlit_state_to_dict(
        tournament=tournament,
        configuration=configuration,
        tournament_state=tournament_state,
        played_rounds=played_rounds,
        ranking=ranking,
        current_round=current_round,
        state_id=state_id,
    )
    target_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target_path


def load_streamlit_state(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise StatePersistenceError("Le fichier JSON est invalide.") from error
    except OSError as error:
        raise StatePersistenceError("Impossible de lire la sauvegarde JSON.") from error

    return streamlit_state_from_dict(data)


def load_streamlit_state_bytes(content: bytes) -> dict:
    try:
        data = json.loads(content.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise StatePersistenceError("La sauvegarde JSON doit être encodée en UTF-8.") from error
    except json.JSONDecodeError as error:
        raise StatePersistenceError("Le fichier JSON est invalide.") from error

    return streamlit_state_from_dict(data)


def streamlit_state_to_dict(
    *,
    tournament: Tournament,
    configuration: StreamlitTournamentConfig,
    tournament_state: TournamentState,
    played_rounds: list[Round],
    ranking: list[dict],
    current_round: int,
    state_id: str | None = None,
) -> dict:
    saved_at = datetime.now(timezone.utc).isoformat()
    return {
        "schema_version": STATE_SCHEMA_VERSION,
        "state_id": state_id or uuid4().hex,
        "saved_at": saved_at,
        "random_seed": None,
        "configuration": configuration_to_dict(configuration),
        "tournament": tournament_to_dict(tournament),
        "session": {
            "played_round_count": len(played_rounds),
            "played_rounds": [round_to_dict(rnd) for rnd in played_rounds],
            "results": _match_key_dict(tournament_state.known_results),
            "ranking": list(ranking),
            "current_round": current_round,
        },
        "state": tournament_state_to_dict(tournament_state),
    }


def streamlit_state_from_dict(data: dict) -> dict:
    if not isinstance(data, dict):
        raise StatePersistenceError("La sauvegarde JSON est incomplète.")
    schema_version = data.get("schema_version")
    if schema_version != STATE_SCHEMA_VERSION:
        raise UnknownStateSchemaError(
            f"Version de sauvegarde inconnue : {schema_version}."
        )

    try:
        configuration = configuration_from_dict(data["configuration"])
        tournament = tournament_from_dict(data["tournament"])
        session = data["session"]
        state = tournament_state_from_dict(data["state"], tournament.players)
    except KeyError as error:
        raise StatePersistenceError(
            f"Sauvegarde incomplète : champ manquant {error.args[0]}."
        ) from error
    except TypeError as error:
        raise StatePersistenceError("Sauvegarde incompatible ou incohérente.") from error

    _validate_loaded_state(configuration, tournament, session)
    played_round_count = int(session.get("played_round_count", 0))
    return {
        "state_id": str(data.get("state_id") or uuid4().hex),
        "saved_at": str(data.get("saved_at", "")),
        "configuration": configuration,
        "tournament": tournament,
        "tournament_state": state,
        "played_rounds": list(tournament.rounds[:played_round_count]),
        "ranking": list(session.get("ranking") or []),
        "current_round": int(session.get("current_round", played_round_count)),
    }


def state_summary_from_path(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as error:
        raise StatePersistenceError("Impossible de lire le résumé de la sauvegarde.") from error
    return state_summary_from_dict(data)


def state_summary_from_dict(data: dict) -> dict:
    if not isinstance(data, dict):
        raise StatePersistenceError("La sauvegarde JSON est incomplète.")
    if data.get("schema_version") != STATE_SCHEMA_VERSION:
        raise UnknownStateSchemaError(
            f"Version de sauvegarde inconnue : {data.get('schema_version')}."
        )

    configuration = data.get("configuration") or {}
    tournament = data.get("tournament") or {}
    session = data.get("session") or {}
    players = tournament.get("players") or configuration.get("players") or []
    return {
        "name": configuration.get("name") or tournament.get("name") or "Tournoi",
        "mode": configuration.get("mode") or tournament.get("mode") or "",
        "player_count": len(players),
        "completed_rounds": int(session.get("played_round_count") or 0),
        "current_round": int(session.get("current_round") or 0),
        "saved_at": data.get("saved_at") or "",
    }


def available_state_files(state_directory: str | Path = STATE_DIRECTORY) -> list[Path]:
    directory = Path(state_directory)
    if not directory.exists():
        return []
    return sorted(directory.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)


def unique_state_path(
    configuration: StreamlitTournamentConfig,
    state_directory: str | Path = STATE_DIRECTORY,
) -> Path:
    directory = Path(state_directory)
    directory.mkdir(parents=True, exist_ok=True)
    stem = _state_filename_stem(configuration)
    candidate = directory / f"{stem}.json"
    if not candidate.exists():
        return candidate

    suffix = 2
    while True:
        candidate = directory / f"{stem}_{suffix}.json"
        if not candidate.exists():
            return candidate
        suffix += 1


def configuration_to_dict(configuration: StreamlitTournamentConfig) -> dict:
    return asdict(configuration)


def configuration_from_dict(data: dict) -> StreamlitTournamentConfig:
    return StreamlitTournamentConfig(
        mode=str(data["mode"]),
        name=str(data["name"]),
        date=str(data["date"]),
        round_count=data.get("round_count"),
        players=[str(player) for player in data.get("players") or []],
        games=[str(game) for game in data.get("games") or []],
        courts=data.get("courts"),
        game_match_counts={
            str(game): int(count)
            for game, count in (data.get("game_match_counts") or {}).items()
        },
        game_rules=dict(data.get("game_rules") or {}),
        absences=list(data.get("absences") or []),
        badminton_round_strategy=data.get("badminton_round_strategy"),
        badminton_matches_by_round=data.get("badminton_matches_by_round"),
        player_levels={
            str(name): int(level)
            for name, level in (data.get("player_levels") or {}).items()
        },
        seed_by_level=bool(data.get("seed_by_level", False)),
        badminton_rotation=str(data.get("badminton_rotation") or "manches"),
    )


def tournament_to_dict(tournament: Tournament) -> dict:
    return {
        "mode": tournament.mode,
        "name": tournament.name,
        "date": tournament.date,
        "courts": tournament.courts,
        "players": [player_to_dict(player) for player in tournament.players],
        "rounds": [round_to_dict(rnd) for rnd in tournament.rounds],
        "match_counts_by_round": tournament.match_counts_by_round,
        "game_order": list(tournament.game_order),
        "game_rules": dict(tournament.game_rules),
        "absences": list(tournament.absences),
        "rotation": tournament.rotation,
        "paused_players": list(tournament.paused_players),
        "target_matches": tournament.target_matches,
    }


def tournament_from_dict(data: dict) -> Tournament:
    players = [player_from_dict(player) for player in data.get("players") or []]
    players_by_id = {player.id: player for player in players}
    if len(players_by_id) != len(players):
        raise StatePersistenceError("Sauvegarde incompatible : identifiants joueurs dupliqués.")

    tournament = Tournament(
        players=players,
        rounds=[
            round_from_dict(rnd, players_by_id)
            for rnd in data.get("rounds") or []
        ],
        mode=str(data.get("mode") or "jeux_insolites"),
        courts=data.get("courts"),
        name=data.get("name"),
        date=data.get("date"),
        match_counts_by_round=data.get("match_counts_by_round"),
        game_order=[str(game) for game in data.get("game_order") or []],
        game_rules=dict(data.get("game_rules") or {}),
        absences=list(data.get("absences") or []),
        rotation=str(data.get("rotation") or "manches"),
        paused_players=[int(player_id) for player_id in data.get("paused_players") or []],
        target_matches=(
            int(data["target_matches"]) if data.get("target_matches") is not None else None
        ),
    )
    return tournament


def player_to_dict(player: Player) -> dict:
    return {"id": player.id, "name": player.name, "level": player.level}


def player_from_dict(data: dict) -> Player:
    level = data.get("level")
    return Player(
        id=int(data["id"]),
        name=str(data["name"]),
        level=int(level) if level is not None else None,
    )


def team_to_dict(team: Team) -> dict:
    return {"players": [team.player1.id, team.player2.id]}


def team_from_dict(data: dict, players_by_id: dict[int, Player]) -> Team:
    player_ids = data["players"]
    return Team(
        _player_by_id(players_by_id, int(player_ids[0])),
        _player_by_id(players_by_id, int(player_ids[1])),
    )


def match_to_dict(match: Match) -> dict:
    return {
        "team1": team_to_dict(match.team1),
        "team2": team_to_dict(match.team2),
        "game": match.game,
        "winner": match.winner,
        "court": match.court,
    }


def match_from_dict(data: dict, players_by_id: dict[int, Player]) -> Match:
    return Match(
        team1=team_from_dict(data["team1"], players_by_id),
        team2=team_from_dict(data["team2"], players_by_id),
        game=data.get("game"),
        winner=data.get("winner"),
        court=data.get("court"),
    )


def round_to_dict(rnd: Round) -> dict:
    return {
        "number": rnd.number,
        "teams": [team_to_dict(team) for team in rnd.teams],
        "matches": [match_to_dict(match) for match in rnd.matches],
        "resting_players": [player.id for player in rnd.resting_players],
        "absent_players": [player.id for player in rnd.absent_players],
    }


def round_from_dict(data: dict, players_by_id: dict[int, Player]) -> Round:
    return Round(
        number=int(data["number"]),
        teams=[team_from_dict(team, players_by_id) for team in data.get("teams") or []],
        matches=[match_from_dict(match, players_by_id) for match in data.get("matches") or []],
        resting_players=[
            _player_by_id(players_by_id, int(player_id))
            for player_id in data.get("resting_players") or []
        ],
        absent_players=[
            _player_by_id(players_by_id, int(player_id))
            for player_id in data.get("absent_players") or []
        ],
    )


def tournament_state_to_dict(state: TournamentState) -> dict:
    return {
        "played_rounds": [round_to_dict(rnd) for rnd in state.played_rounds],
        "known_results": _match_key_dict(state.known_results),
        "partner_counts": _pair_counter_dict(state.partner_counts),
        "opponent_counts": _pair_counter_dict(state.opponent_counts),
        "rest_counts": _int_counter_dict(state.rest_counts),
        "absence_counts": _int_counter_dict(state.absence_counts),
        "player_game_counts": {
            str(player_id): dict(counter)
            for player_id, counter in state.player_game_counts.items()
        },
    }


def tournament_state_from_dict(data: dict, players: list[Player]) -> TournamentState:
    players_by_id = {player.id: player for player in players}
    return TournamentState(
        played_rounds=[
            round_from_dict(rnd, players_by_id)
            for rnd in data.get("played_rounds") or []
        ],
        known_results={
            _parse_match_key(key): int(value)
            for key, value in (data.get("known_results") or {}).items()
        },
        partner_counts=_pair_counter(data.get("partner_counts") or {}),
        opponent_counts=_pair_counter(data.get("opponent_counts") or {}),
        rest_counts=_int_counter(data.get("rest_counts") or {}),
        absence_counts=_int_counter(data.get("absence_counts") or {}),
        player_game_counts={
            int(player_id): Counter({str(game): int(count) for game, count in counts.items()})
            for player_id, counts in (data.get("player_game_counts") or {}).items()
        },
    )


def _validate_loaded_state(
    configuration: StreamlitTournamentConfig,
    tournament: Tournament,
    session: dict,
) -> None:
    if configuration.mode != tournament.mode:
        raise StatePersistenceError("Sauvegarde incohérente : le mode ne correspond pas.")
    if [player.name for player in tournament.players] != configuration.players:
        raise StatePersistenceError("Sauvegarde incohérente : joueur manquant ou modifié.")
    played_round_count = int(session.get("played_round_count", 0))
    if played_round_count < 0 or played_round_count > len(tournament.rounds):
        raise StatePersistenceError("Sauvegarde incohérente : nombre de manches invalides.")


def _player_by_id(players_by_id: dict[int, Player], player_id: int) -> Player:
    if player_id not in players_by_id:
        raise StatePersistenceError(f"Sauvegarde incohérente : joueur manquant {player_id}.")
    return players_by_id[player_id]


def _state_filename_stem(configuration: StreamlitTournamentConfig) -> str:
    normalized_name = unicodedata.normalize("NFKD", configuration.name)
    ascii_name = normalized_name.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_") or "Tournoi"
    return f"{slug}_{len(configuration.players)}_joueurs_{configuration.date}"


def _match_key_dict(values: dict[tuple[int, int], int]) -> dict[str, int]:
    return {
        f"{round_number}:{match_index}": int(value)
        for (round_number, match_index), value in values.items()
    }


def _pair_counter_dict(counter: Counter[tuple[int, int]]) -> dict[str, int]:
    return {
        f"{first}:{second}": int(value)
        for (first, second), value in counter.items()
    }


def _int_counter_dict(counter: Counter[int]) -> dict[str, int]:
    return {str(key): int(value) for key, value in counter.items()}


def _parse_match_key(value: str) -> tuple[int, int]:
    first, second = value.split(":", 1)
    return int(first), int(second)


def _parse_pair_key(value: str) -> tuple[int, int]:
    first, second = value.split(":", 1)
    return int(first), int(second)


def _pair_counter(values: dict[str, int]) -> Counter[tuple[int, int]]:
    return Counter({
        _parse_pair_key(key): int(value)
        for key, value in values.items()
    })


def _int_counter(values: dict[str, int]) -> Counter[int]:
    return Counter({int(key): int(value) for key, value in values.items()})
