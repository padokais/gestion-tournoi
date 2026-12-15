"""
Sauvegarde et reprise JSON de tous les types de tournoi. Chaque sauvegarde
est écrite de façon atomique : un plantage en pleine écriture ne l'abîme pas.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import unicodedata
from uuid import uuid4

from dynamic_tournament import TournamentState
from models import Match, Player, Round, Team, Tournament
from streamlit_config import StreamlitTournamentConfig
from app_paths import application_paths, is_frozen


STATE_SCHEMA_VERSION = 1
STATE_DIRECTORY = application_paths().states if is_frozen() else Path("state")


def write_json_atomically(path: str | Path, payload: dict) -> Path:
    """
    Écrit la sauvegarde sans jamais laisser un fichier à moitié écrit.

    Le JSON part d'abord dans un fichier temporaire voisin, forcé sur le disque,
    qui remplace ensuite l'ancien en une seule opération. Si le PC s'éteint en
    pleine écriture, la sauvegarde précédente reste intacte et lisible.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, target)
    return target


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
    payload = streamlit_state_to_dict(
        tournament=tournament,
        configuration=configuration,
        tournament_state=tournament_state,
        played_rounds=played_rounds,
        ranking=ranking,
        current_round=current_round,
        state_id=state_id,
    )
    return write_json_atomically(target_path, payload)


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
        player_genders={
            str(name): str(gender)
            for name, gender in (data.get("player_genders") or {}).items()
        },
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
        "final_phase_from": tournament.final_phase_from,
        "final_phase_first_match": tournament.final_phase_first_match,
        "closed": tournament.closed,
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
        target_matches=_optional_int(data.get("target_matches")),
        final_phase_from=_optional_int(data.get("final_phase_from")),
        final_phase_first_match=_optional_int(data.get("final_phase_first_match")),
        closed=bool(data.get("closed")),
    )
    return tournament


def _optional_int(value) -> int | None:
    return int(value) if value is not None else None


def player_to_dict(player: Player) -> dict:
    data = {"id": player.id, "name": player.name, "level": player.level}
    if player.gender is not None:
        data["gender"] = player.gender
    return data


def player_from_dict(data: dict) -> Player:
    level = data.get("level")
    return Player(
        id=int(data["id"]),
        name=str(data["name"]),
        level=int(level) if level is not None else None,
        gender=data.get("gender"),
    )


def team_to_dict(team: Team) -> dict:
    return {"players": list(team.ids())}


def team_from_dict(data: dict, players_by_id: dict[int, Player]) -> Team:
    return Team(*(_player_by_id(players_by_id, int(player_id)) for player_id in data["players"]))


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
        "started_at": rnd.started_at,
        "finished_at": rnd.finished_at,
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
        started_at=data.get("started_at"),
        finished_at=data.get("finished_at"),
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


# ---------------------------------------------------------------------------
# Sauvegarde / chargement du mode tournoi par poules
# ---------------------------------------------------------------------------

POOL_STATE_SCHEMA_VERSION = 1


def save_pool_tournament(tournament, path: str | Path | None = None) -> Path:
    """Sérialise un PoolTournament en JSON et retourne le chemin du fichier."""
    if path is None:
        name_slug = re.sub(r"[^A-Za-z0-9]+", "_", (tournament.name or "poules")).strip("_")
        path = STATE_DIRECTORY / f"{name_slug}_{tournament.date or 'sans_date'}_poules.json"
    return write_json_atomically(path, pool_tournament_to_dict(tournament))


def load_pool_tournament_bytes(content: bytes):
    data = json.loads(content.decode("utf-8"))
    return pool_tournament_from_dict(data)


def pool_tournament_to_dict(tournament) -> dict:
    return {
        "pool_schema_version": POOL_STATE_SCHEMA_VERSION,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "name": tournament.name,
        "date": tournament.date,
        "courts": tournament.courts,
        "finished": tournament.finished,
        "paused": tournament.paused,
        "score_config": {
            "target": tournament.score_config.target,
            "min_lead": tournament.score_config.min_lead,
            "max_score": tournament.score_config.max_score,
            "sport": tournament.score_config.sport,
        },
        "teams": [
            {
                "id": t.id,
                "name": t.name,
                "player1": {"id": t.player1.id, "name": t.player1.name},
                "player2": {"id": t.player2.id, "name": t.player2.name},
            }
            for t in tournament.teams
        ],
        "phases": [
            {
                "number": phase.number,
                "teams_advancing_per_pool": phase.teams_advancing_per_pool,
                "pools": [
                    {
                        "number": pool.number,
                        "name": pool.name,
                        "team_ids": [t.id for t in pool.teams],
                        "matches": [
                            {
                                "id": m.id,
                                "team1_id": m.team1.id,
                                "team2_id": m.team2.id,
                                "court": m.court,
                                "round_number": m.round_number,
                                "score1": m.score1,
                                "score2": m.score2,
                            }
                            for m in pool.matches
                        ],
                    }
                    for pool in phase.pools
                ],
            }
            for phase in tournament.phases
        ],
    }


def pool_tournament_from_dict(data: dict):
    from pool_models import (
        FixedTeam, Pool, PoolMatch, PoolPhase, PoolPlayer, PoolTournament, ScoreConfig,
    )

    if data.get("pool_schema_version") != POOL_STATE_SCHEMA_VERSION:
        raise StatePersistenceError(
            f"Version de sauvegarde poules inconnue : {data.get('pool_schema_version')}."
        )

    players_by_id: dict[int, PoolPlayer] = {}
    teams_by_id: dict[int, FixedTeam] = {}
    for td in data["teams"]:
        p1_data, p2_data = td["player1"], td["player2"]
        p1 = players_by_id.setdefault(p1_data["id"], PoolPlayer(id=p1_data["id"], name=p1_data["name"]))
        p2 = players_by_id.setdefault(p2_data["id"], PoolPlayer(id=p2_data["id"], name=p2_data["name"]))
        teams_by_id[td["id"]] = FixedTeam(id=td["id"], player1=p1, player2=p2, name=td.get("name"))

    phases = []
    for pd in data["phases"]:
        pools = []
        for pool_data in pd["pools"]:
            pool_teams = [teams_by_id[tid] for tid in pool_data["team_ids"]]
            pool = Pool(number=pool_data["number"], name=pool_data["name"], teams=pool_teams)
            pool.matches = [
                PoolMatch(
                    id=md["id"],
                    team1=teams_by_id[md["team1_id"]],
                    team2=teams_by_id[md["team2_id"]],
                    court=md.get("court"),
                    round_number=md.get("round_number"),
                    score1=md.get("score1"),
                    score2=md.get("score2"),
                )
                for md in pool_data["matches"]
            ]
            pools.append(pool)
        phases.append(PoolPhase(
            number=pd["number"],
            pools=pools,
            teams_advancing_per_pool=pd.get("teams_advancing_per_pool", 0),
        ))

    sc = data.get("score_config") or {}
    return PoolTournament(
        teams=list(teams_by_id.values()),
        phases=phases,
        courts=int(data["courts"]),
        score_config=ScoreConfig(
            target=int(sc.get("target", 15)),
            min_lead=int(sc.get("min_lead", 2)),
            max_score=int(sc.get("max_score", 21)),
            sport=str(sc.get("sport", "badminton")),
        ),
        name=data.get("name"),
        date=data.get("date"),
        finished=bool(data.get("finished", False)),
        paused=bool(data.get("paused", False)),
    )


# ---------------------------------------------------------------------------
# Sauvegarde du tableau éliminatoire (knockout)
# ---------------------------------------------------------------------------

KNOCKOUT_VERSION = 1


def knockout_bracket_to_dict(bracket) -> dict:
    return {
        "knockout_version": KNOCKOUT_VERSION,
        "name": bracket.name,
        "date": bracket.date,
        "courts": bracket.courts,
        "finished": bracket.finished,
        "paused": bracket.paused,
        "score_config": {
            "target": bracket.score_config.target,
            "min_lead": bracket.score_config.min_lead,
            "max_score": bracket.score_config.max_score,
        },
        "teams": [{"id": t.id, "label": t.label} for t in bracket.teams],
        "rounds": [
            {
                "number": r.number,
                "name": r.name,
                "matches": [
                    {
                        "id": m.id,
                        "round_number": m.round_number,
                        "position": m.position,
                        "team1_id": m.team1.id if m.team1 else None,
                        "team2_id": m.team2.id if m.team2 else None,
                        "score1": m.score1,
                        "score2": m.score2,
                        "is_bye": m.is_bye,
                    }
                    for m in r.matches
                ],
            }
            for r in bracket.rounds
        ],
    }


def knockout_bracket_from_dict(data: dict):
    from knockout_models import KnockoutBracket, KnockoutMatch, KnockoutRound, KnockoutTeam
    from pool_models import ScoreConfig

    teams_by_id = {t["id"]: KnockoutTeam(id=t["id"], label=t["label"]) for t in data["teams"]}
    sc = data.get("score_config") or {}
    rounds = []
    for rd in data["rounds"]:
        matches = [
            KnockoutMatch(
                id=m["id"],
                round_number=m["round_number"],
                position=m["position"],
                team1=teams_by_id.get(m["team1_id"]) if m.get("team1_id") is not None else None,
                team2=teams_by_id.get(m["team2_id"]) if m.get("team2_id") is not None else None,
                score1=m.get("score1"),
                score2=m.get("score2"),
                is_bye=bool(m.get("is_bye", False)),
            )
            for m in rd["matches"]
        ]
        rounds.append(KnockoutRound(number=rd["number"], name=rd["name"], matches=matches))
    return KnockoutBracket(
        teams=list(teams_by_id.values()),
        rounds=rounds,
        courts=int(data["courts"]),
        score_config=ScoreConfig(
            target=int(sc.get("target", 15)),
            min_lead=int(sc.get("min_lead", 2)),
            max_score=int(sc.get("max_score", 21)),
        ),
        name=data.get("name"),
        date=data.get("date"),
        finished=bool(data.get("finished", False)),
        paused=bool(data.get("paused", False)),
    )


def save_knockout_bracket(bracket, path: str | Path | None = None) -> Path:
    """Sérialise un tableau éliminatoire en JSON et retourne le chemin du fichier."""
    if path is None:
        name_slug = (bracket.name or "knockout").replace(" ", "_").lower()
        path = STATE_DIRECTORY / f"{name_slug}_{bracket.date or 'sans_date'}_knockout.json"
    return write_json_atomically(path, knockout_bracket_to_dict(bracket))
