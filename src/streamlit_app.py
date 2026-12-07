from contextlib import redirect_stdout
from collections import Counter
from dataclasses import replace
from datetime import date
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import os
from uuid import uuid4

from badminton_continuous import (
    court_game,
    CONTINUOUS_ROTATION,
    ROUND_ROTATION,
    active_players,
    cancel_match,
    finished_match_counts,
    extra_match_player_count,
    remaining_matches_to_target,
    set_target,
    target_options,
    target_reached,
    finished_rounds,
    finished_tournament,
    is_continuous,
    ongoing_matches,
    propose_match,
    record_result,
    start_match,
    started_match_counts,
    waiting_players,
)
from badminton_rounds import (
    MAXIMUM_PLAY_TIME,
    MINIMAL_DURATION,
    RESTS_PER_PLAYER,
    badminton_round_plan,
    balanced_rests_step,
    manual_badminton_round_plan,
    rests_per_player_plan,
)
from badminton_workflow import (
    continuous_ranking_rows,
    export_continuous_tournament,
    export_played_tournament,
    generate_next_round,
    ranking_rows,
    validate_current_round,
)
from config import (
    ABSENCES,
    GAMES,
    PLAYERS,
    TOURNAMENT_COURTS,
    TOURNAMENT_DATE,
    TOURNAMENT_MODE,
    TOURNAMENT_NAME,
    TOURNAMENT_ROUNDS,
    manches_par_tournoi,
)
from dynamic_tournament import TournamentState
from models import Match, Player, Team
from main import main as generate_tournament
from tournament import command_continue
from game_catalog import catalog_game_names, formatted_game_rule, game_metadata_for
from excel_import import full_tournament_from_excel, tournament_from_excel
from streamlit_config import (
    build_streamlit_config,
    configuration_to_yaml,
    generate_from_streamlit_config,
    streamlit_output_filename,
)
from state_persistence import (
    StatePersistenceError,
    UnknownStateSchemaError,
    available_state_files,
    load_pool_tournament,
    load_pool_tournament_bytes,
    load_streamlit_state,
    load_streamlit_state_bytes,
    save_pool_tournament,
    save_streamlit_state,
    state_summary_from_path,
)
from unusual_games_workflow import (
    export_tournament_with_results as export_unusual_games_tournament,
    paused_players as unusual_paused_players,
    replan_with_paused_players as replan_unusual_games,
    ranking_rows as unusual_games_ranking_rows,
    tournament_state as unusual_games_tournament_state,
    validate_current_round as validate_unusual_games_round,
)
from table_rendering import render_ranking_table, table_backend
from app_paths import application_paths, is_frozen
from pool_models import ScoreConfig
from pool_workflow import (
    advance_to_next_phase,
    can_advance,
    create_pool_tournament,
    next_pending_matches,
    pool_phase2_options,
    reset_match_score,
    submit_match_score,
)
from pool_ranking import final_rankings, rank_pool
from team_formats import FORMAT_LABELS as TEAM_FORMAT_LABELS
from team_formats import TEAM_FORMATS, is_team_tournament_data, load_tournament_bytes
from team_formats_ui import (
    SESSION_KEY as TEAM_TOURNAMENT_KEY,
    prefill_form_from_yaml as prefill_team_form,
    render_team_format_form,
    render_team_tournament,
    start_tournament as start_team_tournament,
)


SORTABLE_GAME_SEPARATOR = "\x1f"

CONTINUOUS_MAX_COURTS_PER_ROW = 6

# Registre des modes disponibles. Ajouter une entrée ici pour qu'un nouveau mode
# apparaisse dans le sélecteur de création.
USER_MODE_LABELS = {
    "jeux_insolites": "Jeux insolites",
    "badminton": "Badminton",
    "poules": "Tournoi par poules",
    **TEAM_FORMAT_LABELS,
}

CONFIGURATION_STEPS = [
    "1. Choisir le type de tournoi",
    "2. Renseigner les informations générales",
    "3. Ajouter les joueurs",
    "4. Choisir les jeux ou les terrains",
    "5. Indiquer les absences",
    "6. Vérifier le résumé",
    "7. Lancer le tournoi",
]


def generate_tournament_file() -> Path:
    output = StringIO()
    with redirect_stdout(output):
        output_path = generate_tournament()

    if output_path is None:
        raise RuntimeError(_error_message(output.getvalue(), "La génération a échoué."))

    return Path(output_path)


def continue_tournament_file(source_path: str | Path) -> Path:
    source_path = Path(source_path)
    output = StringIO()
    with redirect_stdout(output):
        exit_code = command_continue(SimpleNamespace(file=source_path))

    if exit_code != 0:
        raise RuntimeError(_error_message(output.getvalue(), "La reprise a échoué."))

    return source_path.with_name(f"{source_path.stem}_continue{source_path.suffix}")


def save_uploaded_excel(filename: str, content: bytes) -> Path:
    safe_name = Path(filename).name
    upload_directory = Path(tempfile.mkdtemp(prefix="tournoi-upload-"))
    upload_path = upload_directory / safe_name
    upload_path.write_bytes(content)
    return upload_path


def _state_error_message(error: Exception) -> str:
    if isinstance(error, UnknownStateSchemaError):
        return (
            "Sauvegarde incompatible avec cette version de l'application : "
            f"{error}"
        )
    if isinstance(error, StatePersistenceError):
        return str(error)
    return "Impossible de charger la sauvegarde JSON."


def _render_state_resume_section(st) -> None:
    state_files = available_state_files()
    selected_file = None
    if state_files:
        selected_file = st.selectbox(
            "Sauvegarde locale",
            options=state_files,
            format_func=lambda path: path.name,
            key="state_file_selector",
        )
        team_content = _team_tournament_content(selected_file)
        if team_content is not None:
            _render_team_tournament_resume(st, team_content, "resume_local_team_state")
        else:
            _render_state_summary(st, selected_file)
        if team_content is None and st.button(
            "Reprendre cette sauvegarde",
            key="resume_local_state",
            use_container_width=True,
        ):
            try:
                loaded_state = load_streamlit_state(selected_file)
                _restore_streamlit_state(st, loaded_state, selected_file)
                st.rerun()
            except Exception as error:
                st.error(_state_error_message(error))
    else:
        st.caption("Aucune sauvegarde locale disponible.")

    st.divider()
    uploaded_file = st.file_uploader(
        "Importer une sauvegarde JSON",
        type=["json"],
        key="state_upload_file",
    )
    if uploaded_file is not None:
        content = uploaded_file.getvalue()
        # Détecte si c'est une sauvegarde de tournoi par poules
        import json as _json
        try:
            _raw = _json.loads(content.decode("utf-8"))
        except Exception:
            _raw = {}
        if is_team_tournament_data(_raw):
            _render_team_tournament_resume(st, content, "resume_uploaded_team_state")
        elif "pool_schema_version" in _raw:
            try:
                pool_t = load_pool_tournament_bytes(content)
                st.info(f"Tournoi par poules : {pool_t.name or '(sans nom)'} · {len(pool_t.teams)} équipes")
                if st.button("Reprendre ce tournoi par poules", key="resume_pool_state", use_container_width=True):
                    st.session_state.pool_tournament = pool_t
                    st.rerun()
            except Exception as error:
                st.error(_state_error_message(error))
        else:
            try:
                loaded_state = load_streamlit_state_bytes(content)
                _render_loaded_state_summary(st, loaded_state)
                if st.button(
                    "Reprendre le fichier importé",
                    key="resume_uploaded_state",
                    use_container_width=True,
                ):
                    _restore_streamlit_state(st, loaded_state, None)
                    _auto_save_streamlit_state(st)
                    st.rerun()
            except Exception as error:
                st.error(_state_error_message(error))


def _team_tournament_content(state_file: Path) -> bytes | None:
    import json

    try:
        content = Path(state_file).read_bytes()
        return content if is_team_tournament_data(json.loads(content.decode("utf-8"))) else None
    except (OSError, ValueError):
        return None


def _render_team_tournament_resume(st, content: bytes, key: str) -> None:
    try:
        tournament = load_tournament_bytes(content)
    except (ValueError, KeyError, TypeError) as error:
        st.error(_state_error_message(error))
        return
    st.info(
        f"{TEAM_FORMAT_LABELS[tournament.format]} : {tournament.name or '(sans nom)'} · "
        f"{len(tournament.entrants)} équipes"
    )
    if st.button("Reprendre ce tournoi", key=key, use_container_width=True):
        start_team_tournament(st, tournament)
        st.rerun()


def _render_state_summary(st, state_file: Path) -> None:
    try:
        summary = state_summary_from_path(state_file)
    except Exception as error:
        st.warning(_state_error_message(error))
        return
    _write_state_summary(st, summary)


def _render_loaded_state_summary(st, loaded_state: dict) -> None:
    _write_state_summary(
        st,
        {
            "name": loaded_state["configuration"].name,
            "mode": loaded_state["configuration"].mode,
            "player_count": len(loaded_state["configuration"].players),
            "completed_rounds": len(loaded_state["played_rounds"]),
            "current_round": loaded_state["current_round"],
            "saved_at": loaded_state.get("saved_at", ""),
        },
    )


def _write_state_summary(st, summary: dict) -> None:
    st.caption(
        " | ".join(
            [
                f"Tournoi : {summary['name']}",
                f"Mode : {summary['mode']}",
                f"Joueurs : {summary['player_count']}",
                f"Manches terminées : {summary['completed_rounds']}",
                f"Manche courante : {summary['current_round']}",
                f"Dernière sauvegarde : {summary['saved_at'] or 'inconnue'}",
            ]
        )
    )


def _restore_streamlit_state(st, loaded_state: dict, state_file: Path | None) -> None:
    st.session_state.tournament = loaded_state["tournament"]
    st.session_state.app_configuration = loaded_state["configuration"]
    st.session_state.tournament_state = loaded_state["tournament_state"]
    st.session_state.played_rounds = loaded_state["played_rounds"]
    st.session_state.results = dict(loaded_state["tournament_state"].known_results)
    st.session_state.ranking = loaded_state["ranking"]
    st.session_state.current_unusual_round = loaded_state["current_round"]
    st.session_state.state_id = loaded_state["state_id"]
    if state_file is None:
        st.session_state.pop("state_file_path", None)
    else:
        st.session_state.state_file_path = str(state_file)
    st.session_state.pop("interactive_export", None)
    st.session_state.pop("generated_tournament", None)
    _clear_continuous_widgets(st.session_state)


def render_app() -> None:
    import streamlit as st

    _initialize_configuration_session(st.session_state)
    _initialize_badminton_session(st.session_state)
    st.set_page_config(
        page_title="Gestionnaire de tournois",
        layout="wide",
    )
    _apply_global_style(st)
    st.title("Gestionnaire de tournois")
    shutdown_file = os.environ.get("TOURNOI_SHUTDOWN_FILE")
    if shutdown_file and st.sidebar.button("Quitter l’application", key="quit_application"):
        Path(shutdown_file).touch()
        st.info("Fermeture de l’application en cours…")
        st.stop()
    # Mode poules : stocké dans pool_tournament (structure différente de Tournament)
    if st.session_state.get("pool_tournament") is not None:
        _render_pool_app(st, st.session_state.pool_tournament)
        return
    if st.session_state.get(TEAM_TOURNAMENT_KEY) is not None:
        render_team_tournament(st, st.session_state[TEAM_TOURNAMENT_KEY])
        return

    tournament = st.session_state.tournament
    configuration = st.session_state.app_configuration

    if tournament is None or configuration is None:
        st.write("Créez, suivez et sauvegardez un tournoi convivial sans perdre le fil.")
        _render_yaml_selector(st)
        tab_create, tab_resume = st.tabs(["Créer un tournoi", "Reprendre un tournoi"])
        with tab_create:
            _render_configuration_form(st)
        with tab_resume:
            _render_state_resume_section(st)
        return

    # Dispatch par mode — ajouter un elif pour chaque nouveau mode.
    if is_continuous(tournament):
        _render_continuous_badminton_app(st, tournament, configuration)
    elif tournament.mode == "badminton":
        _render_badminton_app(st, tournament, configuration)
    else:
        _render_unusual_games_app(st, tournament)


def _render_round_count_inputs(st, rounds_mode: str):
    custom_rounds = st.number_input(
        "Nombre de manches",
        min_value=1,
        step=1,
        disabled=rounds_mode != "personnalise",
        key="config_rounds",
    )
    _rests_player_count = len([
        l for l in st.session_state.get("config_players", "").splitlines() if l.strip()
    ])
    _rests_courts = int(st.session_state.get("config_courts", 5) or 5)
    try:
        _rests_step = balanced_rests_step(_rests_player_count, _rests_courts) if _rests_player_count >= 4 else 1
    except Exception:
        _rests_step = 1
    _cur = int(st.session_state.get("config_target_rests", _rests_step))
    if _cur < _rests_step or (_rests_step > 1 and _cur % _rests_step != 0):
        st.session_state["config_target_rests"] = _rests_step
    target_rests = st.number_input(
        "Repos par joueur",
        min_value=_rests_step,
        step=_rests_step,
        disabled=rounds_mode != RESTS_PER_PLAYER,
        key="config_target_rests",
    )
    return custom_rounds, target_rests


def _render_schedule_config(st, mode: str):
    """Rotation et nombre de manches. Retourne (rotation, continuous, rounds_mode, custom_rounds, target_rests)."""
    rotation = ROUND_ROTATION
    if mode in ("badminton", "jeux_insolites"):
        rotation = st.radio(
            "Organisation des matchs",
            options=[ROUND_ROTATION, CONTINUOUS_ROTATION],
            format_func=_badminton_rotation_label,
            help=_badminton_rotation_help(),
            horizontal=True,
            key="config_badminton_rotation",
        )
    continuous = rotation == CONTINUOUS_ROTATION
    if continuous:
        place = "atelier (un par jeu)" if mode == "jeux_insolites" else "terrain"
        st.caption(
            "Pas de nombre de manches : les matchs s'enchaînent sur chaque "
            f"{place} libéré jusqu'à ce que vous arrêtiez le tournoi."
        )
        rounds_mode = "auto"
        custom_rounds, target_rests = 1, 1
    elif mode == "badminton":
        rounds_mode = st.radio(
            "Nombre de manches",
            options=[MINIMAL_DURATION, MAXIMUM_PLAY_TIME, RESTS_PER_PLAYER, "personnalise"],
            format_func=_badminton_round_strategy_label,
            help=_badminton_round_strategy_help(),
            horizontal=True,
            key="config_badminton_rounds_mode",
        )
        custom_rounds, target_rests = _render_round_count_inputs(st, rounds_mode)
    else:
        rounds_mode = st.radio(
            "Nombre de manches",
            options=["auto", "personnalise"],
            format_func=lambda value: "Automatique" if value == "auto" else "Personnalisé",
            horizontal=True,
            key="config_rounds_mode",
        )
        custom_rounds, target_rests = _render_round_count_inputs(st, rounds_mode)
    return rotation, continuous, rounds_mode, custom_rounds, target_rests


def _render_player_levels_config(st, mode: str, player_validation: dict):
    """Niveaux joueurs (badminton uniquement). Retourne (player_levels, seed_by_level)."""
    player_levels: dict = {}
    seed_by_level = False
    if mode == "badminton" and player_validation["players"]:
        player_levels = _render_player_levels(st, player_validation["players"])
        if player_levels:
            seed_by_level = st.checkbox(
                "Équilibrer le tirage du 1er tour par niveau",
                value=True,
                key="config_seed_by_level",
                help="Apparie un confirmé avec un débutant pour des équipes équilibrées.",
            )
    return player_levels, seed_by_level


def _render_mode_specific_config(st, mode: str):
    """Config spécifique au mode (jeux/terrains). Retourne (ordered_games, games_text, selected_games, custom_games, courts)."""
    if mode == "jeux_insolites":
        st.subheader(CONFIGURATION_STEPS[3])
        ordered_games = _render_unusual_games_configuration(st)
        return ordered_games, "", [], [], None
    # badminton — ajouter ici un elif pour chaque nouveau mode
    courts = st.number_input(
        "Nombre de terrains",
        min_value=1,
        step=1,
        key="config_courts",
    )
    return [], "", [], [], courts


def _compute_rounds_strategy(
    mode: str,
    continuous: bool,
    rounds_mode: str,
    courts,
    players_text: str,
    custom_rounds,
    target_rests,
):
    """Calcule le nombre de manches et la stratégie badminton (logique pure, pas d'UI)."""
    if continuous:
        return "auto", None
    if rounds_mode == "personnalise":
        return int(custom_rounds), None
    if mode == "badminton" and rounds_mode == RESTS_PER_PLAYER:
        player_count = len([l for l in players_text.splitlines() if l.strip()])
        courts_count = int(courts) if courts is not None else 0
        try:
            plan = rests_per_player_plan(player_count, courts_count, int(target_rests))
            return plan.round_count, None
        except (ValueError, ZeroDivisionError):
            return "auto", None
    if mode == "badminton" and rounds_mode != "personnalise":
        return "auto", rounds_mode
    return "auto", None


def _render_configuration_form(st) -> None:
    st.header("Créer un tournoi")
    _render_configuration_steps(st)

    st.subheader(CONFIGURATION_STEPS[0])
    mode = st.selectbox(
        "Type de tournoi",
        options=list(USER_MODE_LABELS.keys()),
        format_func=mode_label,
        key="config_mode",
    )

    if mode == "poules":
        _render_pool_configuration_form(st)
        return
    if mode in TEAM_FORMATS:
        render_team_format_form(st, mode)
        return

    st.divider()
    st.subheader(CONFIGURATION_STEPS[1])
    first_column, second_column = st.columns(2)
    with first_column:
        name = st.text_input("Nom du tournoi", key="config_name")
        tournament_date = st.date_input("Date", key="config_date", format="DD/MM/YYYY")
    with second_column:
        rotation, continuous, rounds_mode, custom_rounds, target_rests = (
            _render_schedule_config(st, mode)
        )

    st.divider()
    st.subheader(CONFIGURATION_STEPS[2])
    st.caption("Saisissez un joueur par ligne. Le tirage du 1er tour est aléatoire.")
    if st.session_state.pop("_pending_sort", False):
        lines = [l for l in st.session_state.get("config_players", "").splitlines() if l.strip()]
        lines.sort(key=lambda l: l.lower())
        st.session_state["config_players"] = "\n".join(lines)
    players_text = st.text_area(
        "Liste des joueurs",
        height=220,
        key="config_players",
    )
    player_validation = player_list_validation(players_text)
    _render_player_validation(st, player_validation)

    if st.button("Trier les noms par ordre alphabétique", use_container_width=False):
        st.session_state["_pending_sort"] = True
        st.rerun()

    player_levels, seed_by_level = _render_player_levels_config(st, mode, player_validation)

    st.divider()
    ordered_games, games_text, selected_games, custom_games, courts = (
        _render_mode_specific_config(st, mode)
    )

    rounds, badminton_strategy = _compute_rounds_strategy(
        mode, continuous, rounds_mode, courts, players_text, custom_rounds, target_rests
    )

    configuration_arguments = {
        "mode": mode,
        "name": name,
        "tournament_date": tournament_date.isoformat(),
        "rounds": rounds,
        "players_text": players_text,
        "games_text": games_text,
        "selected_games": selected_games,
        "custom_games": custom_games,
        "ordered_games": ordered_games,
        "courts": int(courts) if courts is not None else None,
        "absences": [] if continuous else _render_absences_expander(
            st,
            players_text,
            rounds,
            mode,
            int(courts) if courts is not None else None,
            badminton_strategy,
        ),
        "badminton_round_strategy": badminton_strategy,
        "seed_by_level": seed_by_level,
        "player_levels": player_levels,
        "badminton_rotation": rotation,
    }

    if continuous:
        st.divider()
        st.caption(
            "En rotation continue, les absences se gèrent pendant le tournoi : "
            "mettez un joueur en pause puis réintégrez-le quand il revient."
        )
    elif mode == "badminton":
        _render_badminton_plan_preview(
            st,
            players_text,
            int(courts) if courts is not None else None,
            rounds,
            badminton_strategy,
            target_rests=int(target_rests) if rounds_mode == RESTS_PER_PLAYER else None,
        )

    st.divider()
    st.subheader(CONFIGURATION_STEPS[5])
    configuration_error = None
    try:
        yaml_configuration = build_streamlit_config(**configuration_arguments)
    except Exception as error:
        yaml_configuration = None
        configuration_error = str(error)
    else:
        _sync_future_absences_and_save(st, yaml_configuration)

    summary = configuration_summary(
        configuration_arguments,
        yaml_configuration,
        configuration_error,
    )
    _render_configuration_summary(st, summary)

    st.divider()
    st.subheader(CONFIGURATION_STEPS[6])
    action_column, yaml_column = st.columns(2)
    with action_column:
        if st.button(
            "Lancer le tournoi",
            key="launch_tournament",
            type="primary",
            disabled=yaml_configuration is None,
            use_container_width=True,
        ):
            try:
                configuration = build_streamlit_config(**configuration_arguments)
                with st.spinner("Génération du tournoi..."):
                    tournament = generate_from_streamlit_config(configuration)
                _store_new_tournament(st, tournament, configuration)
                _auto_save_streamlit_state(st)
                st.rerun()
            except Exception as error:
                st.error(str(error))
    with yaml_column:
        if yaml_configuration is not None:
            st.download_button(
                "Télécharger la configuration",
                data=configuration_to_yaml(yaml_configuration),
                file_name="config_tournoi.yaml",
                mime="application/x-yaml",
                use_container_width=True,
            )


def _initial_ranking(tournament) -> list:
    # Dispatch par mode — ajouter un elif pour chaque nouveau mode.
    if is_continuous(tournament):
        return continuous_ranking_rows(tournament)
    if tournament.mode == "badminton":
        return ranking_rows(tournament, 0)
    return unusual_games_ranking_rows(tournament, 0)


def _store_new_tournament(st, tournament, configuration) -> None:
    st.session_state.tournament = tournament
    st.session_state.app_configuration = configuration
    st.session_state.tournament_state = TournamentState()
    st.session_state.played_rounds = []
    st.session_state.results = {}
    st.session_state.ranking = _initial_ranking(tournament)
    st.session_state.pop("interactive_export", None)
    st.session_state.pop("generated_tournament", None)
    _clear_continuous_widgets(st.session_state)
    st.session_state.pop("state_file_path", None)
    st.session_state.state_id = uuid4().hex

    if tournament.mode == "jeux_insolites":
        st.session_state.current_unusual_round = 0


def mode_label(value: str) -> str:
    return USER_MODE_LABELS.get(value, value)


def _render_configuration_steps(st) -> None:
    st.markdown(" · ".join(CONFIGURATION_STEPS))


def player_list_validation(players_text: str) -> dict:
    raw_lines = players_text.splitlines()
    players = [line.strip() for line in raw_lines if line.strip()]
    empty_line_count = sum(1 for line in raw_lines if not line.strip())
    counts = Counter(players)
    duplicates = sorted(name for name, count in counts.items() if count > 1)
    messages = []
    if empty_line_count:
        messages.append(f"{empty_line_count} ligne vide sera ignorée.")
    if duplicates:
        messages.append("Doublons détectés : " + ", ".join(duplicates) + ".")
    if len(players) < 4:
        messages.append("Ajoutez au moins 4 joueurs pour préparer un match.")
    return {
        "players": players,
        "count": len(players),
        "empty_line_count": empty_line_count,
        "duplicates": duplicates,
        "messages": messages,
        "is_valid": not duplicates and len(players) >= 4,
    }


_LEVEL_OPTIONS = {"": None, "Débutant": 1, "Intermédiaire": 2, "Confirmé": 3}


def _render_player_levels(st, players: list[str]) -> dict[str, int]:
    st.caption("Niveau de chaque joueur (optionnel) :")
    levels: dict[str, int] = {}
    cols_per_row = 3
    for i in range(0, len(players), cols_per_row):
        cols = st.columns(cols_per_row)
        for j, col in enumerate(cols):
            if i + j >= len(players):
                break
            name = players[i + j]
            with col:
                selected = st.selectbox(
                    name,
                    options=list(_LEVEL_OPTIONS.keys()),
                    key=f"config_level_{name}",
                )
                if _LEVEL_OPTIONS[selected] is not None:
                    levels[name] = _LEVEL_OPTIONS[selected]
    return levels


def _render_player_validation(st, validation: dict) -> None:
    st.caption(f"{validation['count']} joueur(s) renseigné(s).")
    for message in validation["messages"]:
        if "Doublons" in message or "au moins" in message:
            st.warning(message)
        else:
            st.info(message)


def configuration_summary(arguments: dict, configuration, error: str | None) -> dict:
    players = player_list_validation(arguments.get("players_text", ""))["players"]
    absences = arguments.get("absences") or []
    mode = arguments.get("mode", "")
    summary = {
        "is_valid": configuration is not None and error is None,
        "error": error,
        "common": {
            "Nom": arguments.get("name", ""),
            "Date": arguments.get("tournament_date", ""),
            "Mode": mode_label(mode),
            "Joueurs": len(players),
            "Manches": configuration.round_count if configuration else arguments.get("rounds"),
            "Absences": len(absences),
        },
        "details": {},
    }
    if configuration is None:
        return summary

    if mode == "jeux_insolites" and configuration.badminton_rotation == CONTINUOUS_ROTATION:
        summary["common"]["Manches"] = "Libre"
        summary["details"] = {
            "Ateliers (un par jeu)": len(configuration.games),
            "Format": _badminton_rotation_label(CONTINUOUS_ROTATION),
            "Joueurs en attente": max(0, len(players) - 4 * len(configuration.games)),
        }
    elif mode == "jeux_insolites":
        round_count = configuration.round_count or manches_par_tournoi(len(players))
        match_count_per_round = len(players) // 4
        summary["details"] = {
            "Jeux": len(configuration.games),
            "Ordre de priorité": " → ".join(configuration.games),
            "Matchs estimés": round_count * match_count_per_round,
            "Repos prévus par manche": len(players) - match_count_per_round * 4,
        }
    elif mode == "badminton" and configuration.badminton_rotation == CONTINUOUS_ROTATION:
        summary["common"]["Manches"] = "Libre"
        summary["details"] = {
            "Terrains": configuration.courts,
            "Format": _badminton_rotation_label(CONTINUOUS_ROTATION),
            "Joueurs en attente": max(0, len(players) - 4 * (configuration.courts or 0)),
        }
    elif mode == "badminton":
        if configuration.badminton_matches_by_round:
            total_matches = sum(configuration.badminton_matches_by_round)
            matches_per_player = total_matches * 4 // len(players) if players else 0
            rests_per_player = configuration.round_count - matches_per_player
            unused_courts = sum(
                configuration.courts - match_count
                for match_count in configuration.badminton_matches_by_round
            )
            summary["details"] = {
                "Terrains": configuration.courts,
                "Format": _badminton_round_strategy_label(
                    configuration.badminton_round_strategy or MAXIMUM_PLAY_TIME
                ),
                "Matchs / joueur": matches_per_player,
                "Repos / joueur": rests_per_player,
                "Matchs totaux": total_matches,
                "Terrains inutilisés": unused_courts,
            }
        else:
            summary["details"] = {
                "Terrains": configuration.courts,
                "Format": "Personnalisé",
            }
    return summary


def _render_configuration_summary(st, summary: dict) -> None:
    if summary["error"]:
        st.error(summary["error"])
    else:
        st.success("La configuration est prête.")

    columns = st.columns(3)
    items = list(summary["common"].items()) + list(summary["details"].items())
    for index, (label, value) in enumerate(items):
        columns[index % 3].metric(label, value if value not in (None, "") else "Non renseigné")


def _auto_save_streamlit_state(st) -> Path | None:
    tournament = st.session_state.get("tournament")
    configuration = st.session_state.get("app_configuration")
    if tournament is None or configuration is None:
        return None

    current_round = _current_round_for_state(st)
    output_path = save_streamlit_state(
        tournament=tournament,
        configuration=configuration,
        tournament_state=st.session_state.tournament_state,
        played_rounds=st.session_state.played_rounds,
        ranking=st.session_state.ranking,
        current_round=current_round,
        state_id=st.session_state.get("state_id"),
        path=st.session_state.get("state_file_path"),
    )
    st.session_state.state_file_path = str(output_path)
    return output_path


def _current_round_for_state(st) -> int:
    tournament = st.session_state.get("tournament")
    played_round_count = len(st.session_state.get("played_rounds", []))
    if tournament is None:
        return played_round_count
    if tournament.mode == "jeux_insolites":
        return st.session_state.get("current_unusual_round", played_round_count)
    return min(played_round_count, max(0, len(tournament.rounds) - 1))


def _state_file_bytes(st) -> bytes | None:
    state_file = st.session_state.get("state_file_path")
    if not state_file:
        return None
    path = Path(state_file)
    if not path.exists():
        return None
    return path.read_bytes()


def _sync_future_absences_and_save(st, candidate_configuration) -> None:
    tournament = st.session_state.get("tournament")
    configuration = st.session_state.get("app_configuration")
    if tournament is None or configuration is None or candidate_configuration is None:
        return
    if not _same_tournament_configuration(configuration, candidate_configuration):
        return
    if configuration.absences == candidate_configuration.absences:
        return
    played_round_count = len(st.session_state.played_rounds)
    changed_rounds = {
        round_number
        for absence in candidate_configuration.absences
        for round_number in absence.get("manches", [])
        if isinstance(round_number, int)
    }
    if any(round_number <= played_round_count for round_number in changed_rounds):
        st.warning("Les absences de manches déjà validées ne sont pas modifiées.")
        return

    st.session_state.app_configuration = replace(
        configuration,
        absences=candidate_configuration.absences,
    )
    tournament.absences = candidate_configuration.absences
    _auto_save_streamlit_state(st)


def _same_tournament_configuration(left, right) -> bool:
    return (
        left.mode == right.mode
        and left.name == right.name
        and left.date == right.date
        and left.players == right.players
        and left.games == right.games
        and left.courts == right.courts
        and left.round_count == right.round_count
    )


def _render_badminton_app(st, tournament, configuration) -> None:
    st.header("Tournoi badminton")
    played_round_count = len(st.session_state.played_rounds)
    has_pending_round = played_round_count < len(tournament.rounds)

    if has_pending_round:
        _render_reconfigure_section(st, tournament, configuration)
        st.divider()
        current_round = tournament.rounds[played_round_count]
        _render_current_round(st, current_round, played_round_count)
    else:
        st.success(f"Manche {played_round_count} validée.")
        round_limit_reached = (
            configuration.round_count is not None
            and played_round_count >= configuration.round_count
        )
        _render_reconfigure_section(st, tournament, configuration)
        st.divider()
        if st.button(
            "Générer la manche suivante",
            key="generate_next_badminton_round",
            type="primary",
            disabled=round_limit_reached,
            use_container_width=True,
        ):
            try:
                generate_next_round(
                    tournament,
                    played_round_count,
                    match_count=_planned_match_count(configuration, played_round_count),
                )
                _auto_save_streamlit_state(st)
                st.rerun()
            except Exception as error:
                st.error(str(error))
        if round_limit_reached:
            st.info("Le nombre de manches prévu est atteint.")

    st.subheader("Classement")
    _render_badminton_tiebreakers(st)
    render_ranking_table(st, st.session_state.ranking)

    _render_badminton_export(
        st,
        configuration,
        disabled=False,
        export=lambda output_path: export_played_tournament(
            tournament,
            output_path,
        ),
    )


def _render_badminton_export(st, configuration, *, disabled: bool, export) -> None:
    if st.button(
        "Exporter vers Excel",
        key="export_badminton_excel",
        disabled=disabled,
        use_container_width=True,
    ):
        try:
            export_directory = (
                application_paths().exports
                if is_frozen()
                else Path(tempfile.mkdtemp(prefix="tournoi-export-"))
            )
            export_directory.mkdir(parents=True, exist_ok=True)
            output_path = export_directory / streamlit_output_filename(configuration)
            export(output_path)
            _store_generated_file(st, output_path, key="interactive_export")
            _auto_save_streamlit_state(st)
            st.success(f"Fichier créé : {output_path}")
        except Exception as error:
            st.error(str(error))

    _render_download(
        st,
        "interactive_export",
        "Télécharger l'export Excel",
    )
    _render_state_download(st)


def _render_continuous_badminton_app(st, tournament, configuration) -> None:
    sport = "jeux insolites" if tournament.mode == "jeux_insolites" else "badminton"
    st.header(f"Tournoi {sport} · rotation continue")
    ongoing = ongoing_matches(tournament)
    queue = waiting_players(tournament)
    match_counts = started_match_counts(tournament)
    finished_count = len(finished_rounds(tournament))

    st.markdown(
        f"**{finished_count}** matchs terminés · **{len(ongoing)}** en cours · "
        f"**{len(queue)}** joueurs en attente · **{len(tournament.paused_players)}** en pause"
    )
    _render_continuous_balance(st, tournament, ongoing)

    notice = st.session_state.pop("continuous_notice", None)
    if notice:
        st.success(notice)

    st.subheader("Ateliers" if tournament.mode == "jeux_insolites" else "Terrains")
    st.caption(
        "Choisissez l'équipe gagnante puis « Match terminé » : le match suivant "
        "démarre aussitôt sur ce terrain."
    )
    courts = list(range(1, (tournament.courts or 0) + 1))
    # Tous les terrains sur une ligne tant que possible, sinon deux lignes égales.
    rows_needed = -(-len(courts) // CONTINUOUS_MAX_COURTS_PER_ROW)
    per_row = max(1, -(-len(courts) // max(rows_needed, 1)))
    proposed_ids: set[int] = set()
    for row_start in range(0, len(courts), per_row):
        columns = st.columns(per_row)
        for column, court in zip(columns, courts[row_start:row_start + per_row]):
            with column:
                if court in ongoing:
                    _render_continuous_ongoing_match(st, tournament, ongoing[court])
                else:
                    proposed_ids |= _render_continuous_free_court(
                        st,
                        tournament,
                        court,
                        queue,
                        proposed_ids,
                        match_counts,
                    )

    _render_continuous_queue(st, queue, match_counts)
    _render_continuous_pauses(st, tournament)
    _render_continuous_corrections(st, tournament)

    st.subheader("Classement")
    if tournament.mode == "badminton":
        _render_badminton_tiebreakers(st)
    render_ranking_table(st, st.session_state.ranking)
    _render_badminton_export(
        st,
        configuration,
        disabled=finished_count == 0,
        export=lambda output_path: export_continuous_tournament(tournament, output_path),
    )


def _render_continuous_ongoing_match(st, tournament, rnd) -> None:
    match = rnd.matches[0]
    winner = _render_match_card(
        st,
        f"{_court_title(tournament, match.court)} · match n°{rnd.number}",
        match.team1,
        match.team2,
        result_key=f"continuous_winner_{rnd.number}",
        compact=True,
    )
    validate_column, cancel_column = st.columns([3, 2])
    if validate_column.button(
        "Match terminé",
        key=f"continuous_validate_{rnd.number}",
        type="primary",
        disabled=winner is None,
        use_container_width=True,
    ):
        record_result(tournament, rnd.number, winner)
        _start_next_continuous_match(st, tournament, match.court)
        _refresh_continuous_state(st)
        st.rerun()
    if cancel_column.button(
        "Annuler",
        help="Annuler ce match : les joueurs retournent dans la file d'attente.",
        key=f"continuous_cancel_{rnd.number}",
        use_container_width=True,
    ):
        cancel_match(tournament, rnd.number)
        _refresh_continuous_state(st)
        st.rerun()


def _start_next_continuous_match(st, tournament, court: int) -> None:
    proposal = propose_match(tournament, court)
    if proposal is None:
        st.session_state.continuous_notice = (
            f"{_court_title(tournament, court)} libéré : aucun match à lancer."
        )
        return
    start_match(tournament, proposal)
    st.session_state.continuous_notice = (
        f"{_court_title(tournament, court)} : appelez {proposal.team1} contre {proposal.team2}."
    )


def _render_continuous_free_court(
    st,
    tournament,
    court: int,
    queue: list[Player],
    excluded_ids: set[int],
    match_counts: Counter,
) -> set[int]:
    skips = st.session_state.setdefault("continuous_skips", {})
    proposal = propose_match(tournament, court, excluded_ids, skips.get(court, 0))
    with st.container(border=True):
        st.markdown(f"**{_court_title(tournament, court)}** · libre")
        if proposal is None:
            if tournament.target_matches is not None:
                st.info("Rien à lancer ici : l'objectif se termine sur les autres terrains.")
            else:
                st.info("Pas assez de joueurs disponibles pour lancer un match.")
            return set()

        players_by_id = {player.id: player for player in tournament.players}
        options = [player.id for player in queue]
        proposed_ids = list(proposal.team1.ids() + proposal.team2.ids())
        signature_key = f"continuous_proposal_{court}"
        slot_keys = [f"continuous_slot_{court}_{slot}" for slot in range(4)]
        if st.session_state.get(signature_key) != proposed_ids:
            st.session_state[signature_key] = proposed_ids
            for slot_key, player_id in zip(slot_keys, proposed_ids):
                st.session_state[slot_key] = player_id
        for slot_key, player_id in zip(slot_keys, proposed_ids):
            if st.session_state.get(slot_key) not in options:
                st.session_state[slot_key] = player_id

        selected_ids = [st.session_state[slot_key] for slot_key in slot_keys]
        st.markdown(
            "**A** · "
            + " + ".join(players_by_id[player_id].name for player_id in selected_ids[:2])
            + "  \n**B** · "
            + " + ".join(players_by_id[player_id].name for player_id in selected_ids[2:])
        )
        start_column, change_column = st.columns([3, 2])
        start_clicked = start_column.button(
            "Lancer",
            key=f"continuous_start_{court}",
            type="primary",
            use_container_width=True,
        )
        with change_column.popover("Changer", use_container_width=True):
            selected_ids = _render_continuous_player_choices(
                st, options, slot_keys, players_by_id, match_counts
            )
            if st.button(
                "Autre proposition",
                key=f"continuous_reroll_{court}",
                use_container_width=True,
            ):
                skips[court] = skips.get(court, 0) + 1
                st.rerun()

        if start_clicked:
            chosen = [players_by_id[player_id] for player_id in selected_ids]
            try:
                start_match(
                    tournament,
                    Match(
                        Team(chosen[0], chosen[1]),
                        Team(chosen[2], chosen[3]),
                        game=court_game(tournament, court),
                        court=court,
                    ),
                )
            except ValueError as error:
                st.error(str(error))
            else:
                skips.pop(court, None)
                st.session_state.continuous_notice = (
                    f"{_court_title(tournament, court)} : appelez {chosen[0].name} + {chosen[1].name} "
                    f"contre {chosen[2].name} + {chosen[3].name}."
                )
                _refresh_continuous_state(st)
                st.rerun()
    return set(selected_ids)


def _court_title(tournament, court: int) -> str:
    if tournament.mode == "jeux_insolites":
        return f"{court_game(tournament, court)} (atelier {court})"
    return f"Terrain {court}"


def _render_continuous_player_choices(
    st,
    options: list[int],
    slot_keys: list[str],
    players_by_id: dict,
    match_counts: Counter,
) -> list[int]:
    st.caption("Remplacez un joueur absent ou indisponible. (n) = matchs joués.")
    selected_ids = []
    for team_index in range(2):
        team_label = "Équipe A" if team_index == 0 else "Équipe B"
        for slot in range(2):
            selected_ids.append(st.selectbox(
                f"{team_label} · joueur {slot + 1}",
                options=options,
                format_func=lambda player_id: (
                    f"{players_by_id[player_id].name} ({match_counts[player_id]})"
                ),
                key=slot_keys[team_index * 2 + slot],
            ))
    return selected_ids


def _render_continuous_balance(st, tournament, ongoing: dict) -> None:
    players = active_players(tournament)
    if not players:
        return
    finished = finished_match_counts(tournament)
    lowest = min(finished[player.id] for player in players)
    highest = max(finished[player.id] for player in players)
    target = tournament.target_matches

    extra_players = extra_match_player_count(tournament)
    if target is not None and target_reached(tournament):
        extra_text = (
            f" {extra_players} joueur(s) en ont joué {target + 1} pour compléter le dernier match."
            if extra_players
            else ""
        )
        st.success(
            f"Objectif atteint : tous les joueurs ont joué {target} matchs.{extra_text} "
            "Vous pouvez arrêter le tournoi."
        )
    elif target is not None:
        extra_text = (
            f" {extra_players} joueur(s) en joueront {target + 1} pour compléter le "
            "dernier match (un match occupe 4 places)."
            if extra_players
            else ""
        )
        st.info(
            f"Fin à égalité en cours : {target} matchs par joueur. "
            f"Encore {remaining_matches_to_target(tournament)} match(s) à lancer.{extra_text}"
        )
    elif lowest == highest and not ongoing:
        st.success(f"Équilibre : tous les joueurs ont joué {lowest} match(s).")
    else:
        behind = [player.name for player in players if finished[player.id] == lowest]
        behind_text = ", ".join(behind) if len(behind) <= 10 else f"{len(behind)} joueurs"
        st.info(
            f"Matchs terminés par joueur : de {lowest} à {highest}. "
            f"À {lowest} match(s) : {behind_text}."
        )

    with st.expander("Terminer le tournoi à égalité de matchs", expanded=target is not None):
        if target is not None:
            if st.button("Annuler l'objectif", key="continuous_target_clear"):
                set_target(tournament, None)
                _refresh_continuous_state(st)
                st.rerun()
            return
        _render_continuous_target_choices(st, tournament)


def _render_continuous_target_choices(st, tournament) -> None:
    options = target_options(tournament)
    st.caption(
        "Choisissez combien de matchs chaque joueur aura joués à la fin. Seuls les "
        "nombres donnant une égalité parfaite sont proposés. L'application ne lance "
        "plus que les matchs nécessaires, puis laisse les terrains libres."
    )
    if options[0]["extra_players"]:
        st.warning(
            "Égalité parfaite impossible avec les joueurs en pause : quelques joueurs "
            "feront un match de plus pour compléter le dernier match."
        )
    courts = tournament.courts or 1
    columns = st.columns(len(options))
    for index, (column, option) in enumerate(zip(columns, options)):
        if column.button(
            f"Tous à {option['target']} matchs",
            key=f"continuous_target_{option['target']}",
            type="primary" if index == 0 else "secondary",
            use_container_width=True,
        ):
            _set_continuous_target(st, tournament, option["target"])
        remaining = option["remaining_matches"]
        detail = (
            f"Encore {remaining} match(s) à lancer, environ {-(-remaining // courts)} "
            "par terrain."
        )
        if option["extra_players"]:
            detail += f" {option['extra_players']} joueur(s) avec un match de plus."
        column.caption(detail)

    with st.popover("Autre nombre"):
        first_target = options[0]["target"]
        target_value = st.number_input(
            "Matchs par joueur",
            min_value=1,
            step=1,
            value=first_target,
            key=f"continuous_target_value_{first_target}",
        )
        if st.button("Valider", key="continuous_target_set"):
            _set_continuous_target(st, tournament, int(target_value))


def _set_continuous_target(st, tournament, target: int) -> None:
    try:
        set_target(tournament, target)
    except ValueError as error:
        st.error(str(error))
        return
    _refresh_continuous_state(st)
    st.rerun()


def _render_continuous_queue(st, queue: list[Player], match_counts: Counter) -> None:
    with st.expander(f"File d'attente ({len(queue)} joueurs)"):
        if not queue:
            st.caption("Tous les joueurs disponibles sont sur un terrain.")
            return
        st.caption(
            "Priorité : le moins de matchs joués, puis l'attente la plus longue. "
            "Entre parenthèses : matchs joués."
        )
        st.markdown(" · ".join(
            f"{position}. {player.name} ({match_counts[player.id]})"
            for position, player in enumerate(queue, start=1)
        ))


def _render_continuous_pauses(st, tournament) -> None:
    players_by_id = {player.id: player for player in tournament.players}
    if "continuous_paused" not in st.session_state:
        st.session_state.continuous_paused = list(tournament.paused_players)

    def update_paused_players() -> None:
        tournament.paused_players = list(st.session_state.continuous_paused)
        _refresh_continuous_state(st)

    with st.expander("Absences, blessures, retards : mettre des joueurs en pause"):
        st.caption(
            "Un joueur en pause n'est plus proposé. S'il est sur un terrain, "
            "il termine d'abord son match. Retirez-le de la liste quand il revient."
        )
        st.multiselect(
            "Joueurs en pause",
            options=list(players_by_id),
            format_func=lambda player_id: players_by_id[player_id].name,
            key="continuous_paused",
            on_change=update_paused_players,
        )


def _render_continuous_corrections(st, tournament) -> None:
    done = finished_rounds(tournament)
    if not done:
        return
    rounds_by_number = {rnd.number: rnd for rnd in done}
    with st.expander("Corriger un résultat"):
        number = st.selectbox(
            "Match",
            options=[rnd.number for rnd in reversed(done)],
            format_func=lambda value: (
                f"n°{value} · Terrain {rounds_by_number[value].matches[0].court} · "
                f"{rounds_by_number[value].matches[0]}"
            ),
            key="continuous_fix_match",
        )
        match = rounds_by_number[number].matches[0]
        winner = st.radio(
            "Gagnant",
            options=[1, 2],
            format_func=lambda value: (
                f"Équipe A ({match.team1})" if value == 1 else f"Équipe B ({match.team2})"
            ),
            index=match.winner - 1,
            key=f"continuous_fix_winner_{number}",
        )
        if st.button("Enregistrer la correction", key="continuous_fix_save"):
            record_result(tournament, number, winner)
            _refresh_continuous_state(st)
            st.rerun()


def _refresh_continuous_state(st) -> None:
    tournament = st.session_state.tournament
    state = TournamentState.from_tournament(finished_tournament(tournament))
    st.session_state.tournament_state = state
    st.session_state.results = dict(state.known_results)
    st.session_state.ranking = continuous_ranking_rows(tournament)
    _auto_save_streamlit_state(st)


def _clear_continuous_widgets(session_state) -> None:
    for key in list(session_state.keys()):
        if str(key).startswith("continuous_"):
            del session_state[key]


def _render_reconfigure_section(st, tournament, configuration) -> None:
    played_round_count = len(st.session_state.played_rounds)
    next_round = played_round_count + 1
    player_names = [p.name for p in tournament.players]

    with st.expander("Modifier les participants en cours de tournoi", expanded=False):
        tab_late, tab_injury, tab_reinstate = st.tabs(
            ["Retardataire", "Blessure / Absence", "Réintégration"]
        )

        with tab_late:
            st.caption(
                "Le joueur est déjà inscrit mais arrive en retard. "
                "Il sera absent des manches précédentes et rejouera à partir de la manche indiquée."
            )
            col1, col2 = st.columns([3, 2])
            with col1:
                late_player = st.selectbox(
                    "Joueur",
                    options=player_names,
                    key="reconfig_late_player",
                )
            with col2:
                late_from = st.number_input(
                    "Arrive à la manche",
                    min_value=next_round,
                    value=next_round,
                    step=1,
                    key="reconfig_late_from",
                )
            if st.button("Marquer absent pour les manches précédentes", key="reconfig_add_late", type="primary"):
                _add_late_arrival(st, tournament, configuration, late_player, int(late_from))

        with tab_injury:
            st.caption(
                "Marquez un joueur absent à partir d'une manche (blessure, départ anticipé…). "
                "Les manches suivantes seront régénérées sans lui."
            )
            col1, col2 = st.columns([3, 2])
            with col1:
                absent_player = st.selectbox(
                    "Joueur",
                    options=player_names,
                    key="reconfig_absent_player",
                )
            with col2:
                absent_from = st.number_input(
                    "Absent à partir de la manche",
                    min_value=next_round,
                    value=next_round,
                    step=1,
                    key="reconfig_absent_from",
                )
            if st.button("Marquer absent", key="reconfig_mark_absent", type="primary"):
                _add_player_absence(st, tournament, configuration, absent_player, int(absent_from))

        with tab_reinstate:
            st.caption(
                "Réintégrez un joueur précédemment blessé ou retardataire. "
                "Les absences à partir de la manche indiquée seront supprimées."
            )
            absent_names = sorted({
                absence["joueur"]
                for absence in (tournament.absences or [])
                if any(r >= next_round for r in absence.get("manches", []))
            })
            if not absent_names:
                st.info("Aucun joueur n'a d'absence prévue pour les prochaines manches.")
            else:
                col1, col2 = st.columns([3, 2])
                with col1:
                    reinstate_player = st.selectbox(
                        "Joueur",
                        options=absent_names,
                        key="reconfig_reinstate_player",
                    )
                with col2:
                    reinstate_from = st.number_input(
                        "Réintégré à partir de la manche",
                        min_value=next_round,
                        value=next_round,
                        step=1,
                        key="reconfig_reinstate_from",
                    )
                if st.button("Réintégrer", key="reconfig_reinstate", type="primary"):
                    _reinstate_player(st, tournament, configuration, reinstate_player, int(reinstate_from))


def _add_late_arrival(
    st, tournament, configuration, player_name: str, from_round: int
) -> None:
    absent_rounds = list(range(1, from_round))
    absences = list(tournament.absences or [])
    for absence in absences:
        if absence.get("joueur") == player_name:
            merged = sorted(set(absence.get("manches", [])) | set(absent_rounds))
            absence["manches"] = merged
            break
    else:
        if absent_rounds:
            absences.append({"joueur": player_name, "manches": absent_rounds})
    tournament.absences = absences

    del tournament.rounds[len(st.session_state.played_rounds):]

    st.session_state.app_configuration = replace(
        configuration,
        absences=absences,
        badminton_matches_by_round=None,
    )
    _auto_save_streamlit_state(st)
    st.success(f"'{player_name}' sera absent des manches 1 à {from_round - 1} et jouera à partir de la manche {from_round}.")
    st.rerun()


def _add_player_absence(
    st, tournament, configuration, player_name: str, from_round: int
) -> None:
    total_rounds = configuration.round_count or 50
    absent_rounds = list(range(from_round, total_rounds + 1))

    absences = list(tournament.absences or [])
    for absence in absences:
        if absence.get("joueur") == player_name:
            merged = sorted(set(absence.get("manches", [])) | set(absent_rounds))
            absence["manches"] = merged
            break
    else:
        absences.append({"joueur": player_name, "manches": absent_rounds})
    tournament.absences = absences

    del tournament.rounds[len(st.session_state.played_rounds):]

    st.session_state.app_configuration = replace(
        configuration,
        absences=absences,
        badminton_matches_by_round=None,
    )
    _auto_save_streamlit_state(st)
    st.success(f"'{player_name}' marqué absent à partir de la manche {from_round}.")
    st.rerun()


def _reinstate_player(
    st, tournament, configuration, player_name: str, from_round: int
) -> None:
    absences = list(tournament.absences or [])
    new_absences = []
    for absence in absences:
        if absence.get("joueur") == player_name:
            kept_rounds = [r for r in absence.get("manches", []) if r < from_round]
            if kept_rounds:
                new_absences.append({"joueur": player_name, "manches": kept_rounds})
        else:
            new_absences.append(absence)
    tournament.absences = new_absences

    del tournament.rounds[len(st.session_state.played_rounds):]

    st.session_state.app_configuration = replace(
        configuration,
        absences=new_absences,
        badminton_matches_by_round=None,
    )
    _auto_save_streamlit_state(st)
    st.success(f"'{player_name}' réintégré à partir de la manche {from_round}.")
    st.rerun()


def _render_unusual_games_app(st, tournament) -> None:
    st.header("Tournoi jeux insolites")
    played_round_count = len(st.session_state.played_rounds)
    current_round_index = min(
        st.session_state.get("current_unusual_round", played_round_count),
        max(0, len(tournament.rounds) - 1),
    )
    st.success(
        f"{len(tournament.rounds)} manches générées pour "
        f"{len(tournament.players)} joueurs."
    )

    _render_unusual_games_resume(st, tournament)
    _render_unusual_pauses(st, tournament, played_round_count)
    current_round_index = _render_unusual_games_navigation(
        st,
        tournament,
        current_round_index,
    )

    if current_round_index < played_round_count:
        _render_locked_unusual_round(st, tournament.rounds[current_round_index])
    elif current_round_index == played_round_count and played_round_count < len(tournament.rounds):
        _render_unusual_current_round(
            st,
            tournament.rounds[current_round_index],
            played_round_count,
        )
    else:
        st.info("Toutes les manches prévues sont validées.")

    if played_round_count < len(tournament.rounds):
        if st.button(
            "Manche suivante",
            disabled=played_round_count == current_round_index,
            use_container_width=True,
        ):
            st.session_state.current_unusual_round = played_round_count
            st.rerun()

    st.subheader("Classement")
    render_ranking_table(st, st.session_state.ranking)

    if st.button(
        "Exporter vers Excel",
        key="export_unusual_excel",
        use_container_width=True,
    ):
        try:
            export_directory = (
                application_paths().exports
                if is_frozen()
                else Path(tempfile.mkdtemp(prefix="tournoi-export-"))
            )
            export_directory.mkdir(parents=True, exist_ok=True)
            output_path = export_directory / streamlit_output_filename(
                st.session_state.app_configuration
            )
            export_unusual_games_tournament(tournament, output_path)
            _store_generated_file(st, output_path)
            _auto_save_streamlit_state(st)
            st.success(f"Fichier créé : {output_path}")
        except Exception as error:
            st.error(str(error))

    _render_download(
        st,
        "generated_tournament",
        "Télécharger l'export Excel",
    )
    _render_state_download(st)


def _render_unusual_pauses(st, tournament, played_round_count: int) -> None:
    if played_round_count >= len(tournament.rounds):
        return
    current = unusual_paused_players(tournament, played_round_count)
    title = "Absences, pauses, retours"
    if current:
        title += f" ({len(current)} en pause)"
    with st.expander(title):
        st.caption(
            "Un joueur en pause ne joue plus jusqu'à son retour : retirez-le de la liste "
            f"quand il revient. Les manches {played_round_count + 1} à {len(tournament.rounds)} "
            "sont alors recalculées (équipes, adversaires, jeux) ; les manches validées ne changent pas."
        )
        selected = st.multiselect(
            "Joueurs en pause",
            options=[player.name for player in tournament.players],
            default=current,
            key=f"unusual_paused_{played_round_count}",
        )
        if st.button(
            "Recalculer les manches restantes",
            key="unusual_apply_pauses",
            disabled=sorted(selected) == sorted(current),
            use_container_width=True,
        ):
            try:
                replan_unusual_games(tournament, played_round_count, selected)
            except ValueError as error:
                st.error(str(error))
                return
            for key in [k for k in st.session_state if str(k).startswith("unusual_winner_")]:
                del st.session_state[key]
            if st.session_state.get("app_configuration") is not None:
                st.session_state.app_configuration = replace(
                    st.session_state.app_configuration, absences=list(tournament.absences)
                )
            _auto_save_streamlit_state(st)
            st.rerun()


def _render_unusual_games_resume(st, tournament) -> None:
    with st.expander("Reprendre depuis un ancien fichier Excel", expanded=False):
        uploaded_file = st.file_uploader(
            "Fichier Excel commencé",
            type=["xlsx"],
            key="unusual_resume_file",
        )
        if st.button(
            "Reprendre ce fichier Excel",
            disabled=uploaded_file is None,
            use_container_width=True,
        ):
            try:
                source_path = save_uploaded_excel(
                    uploaded_file.name,
                    uploaded_file.getvalue(),
                )
                full_tournament = full_tournament_from_excel(source_path)
                if full_tournament.mode != "jeux_insolites":
                    raise ValueError("Ce fichier n'est pas un tournoi de jeux insolites.")

                played_tournament = tournament_from_excel(source_path)
                full_tournament.game_rules = tournament.game_rules
                st.session_state.tournament = full_tournament
                st.session_state.tournament_state = unusual_games_tournament_state(
                    full_tournament,
                    len(played_tournament.rounds),
                )
                st.session_state.played_rounds = list(played_tournament.rounds)
                st.session_state.results = dict(st.session_state.tournament_state.known_results)
                st.session_state.ranking = unusual_games_ranking_rows(
                    full_tournament,
                    len(played_tournament.rounds),
                )
                st.session_state.current_unusual_round = len(played_tournament.rounds)
                st.rerun()
            except Exception as error:
                st.error(str(error))


def _render_unusual_games_navigation(st, tournament, current_round_index: int) -> int:
    played_round_count = len(st.session_state.played_rounds)
    visible_rounds = tournament.rounds[: min(played_round_count + 1, len(tournament.rounds))]
    current_round_index = min(current_round_index, len(visible_rounds) - 1)
    labels = [
        (
            f"Manche {rnd.number}"
            + (" validée" if index < played_round_count else " courante")
        )
        for index, rnd in enumerate(visible_rounds)
    ]
    selected_label = st.selectbox(
        "Manche affichée",
        options=labels,
        index=current_round_index,
        key="unusual_round_selector",
    )
    selected_index = labels.index(selected_label)
    st.session_state.current_unusual_round = selected_index
    return selected_index


def _render_locked_unusual_round(st, rnd) -> None:
    st.subheader(f"Manche {rnd.number} validée")
    _render_round_availability(st, rnd, None)
    for column, match in zip(_match_grid(st, len(rnd.matches)), rnd.matches):
        with column:
            winner = "A" if match.winner == 1 else "B"
            _render_match_card(
                st, match.game, match.team1, match.team2, winner_label=f"{winner} gagne", compact=True
            )
    _render_round_inactive_players(st, rnd)


def _render_unusual_current_round(st, current_round, played_round_count: int) -> None:
    st.subheader(f"Manche {current_round.number}")
    st.caption(
        f"Progression : manche {current_round.number} sur "
        f"{len(st.session_state.tournament.rounds)}"
    )
    _render_round_availability(st, current_round, None)
    winners = []

    columns = _match_grid(st, len(current_round.matches))
    for match_index, (column, match) in enumerate(zip(columns, current_round.matches), start=1):
        with column:
            winner = _render_match_card(
                st,
                match.game,
                match.team1,
                match.team2,
                result_key=f"unusual_winner_{current_round.number}_{match_index}",
                compact=True,
            )
        winners.append(winner)

    _render_round_inactive_players(st, current_round)

    if st.button(
        "Valider la manche",
        key="validate_unusual_round",
        type="primary",
        use_container_width=True,
    ):
        if any(winner is None for winner in winners):
            st.error("Renseignez le résultat de chaque match.")
            return

        try:
            state = validate_unusual_games_round(
                st.session_state.tournament,
                played_round_count,
                winners,
            )
            st.session_state.tournament_state = state
            st.session_state.played_rounds = list(state.played_rounds)
            st.session_state.results = dict(state.known_results)
            st.session_state.ranking = unusual_games_ranking_rows(
                st.session_state.tournament,
                played_round_count + 1,
            )
            st.session_state.current_unusual_round = min(
                played_round_count + 1,
                len(st.session_state.tournament.rounds) - 1,
            )
            _auto_save_streamlit_state(st)
            st.rerun()
        except Exception as error:
            st.error(str(error))


def _render_unusual_games_configuration(st) -> list[dict]:
    st.subheader("Jeux")
    ordered_games = _session_ordered_games(st.session_state)
    st.markdown("**Ordre des jeux**")
    st.caption(
        "Faites glisser les jeux pour modifier leur priorité. "
        "Le premier jeu de la liste sera utilisé en priorité lorsque tous les jeux "
        "ne peuvent pas être joués le même nombre de fois."
    )
    _render_game_catalog_details(st, {game.get("nom") for game in ordered_games})

    add_columns = st.columns([2, 1])
    available_catalog_games = [
        game
        for game in catalog_game_names()
        if game not in [entry.get("nom") for entry in ordered_games]
    ]
    with add_columns[0]:
        if available_catalog_games:
            selected_catalog_game = st.selectbox(
                "Ajouter un jeu du catalogue",
                options=available_catalog_games,
                key="config_catalog_game_to_add",
                placeholder="Choisir un jeu",
            )
        else:
            selected_catalog_game = None
            st.caption("Tous les jeux du catalogue sont déjà dans la liste.")
    with add_columns[1]:
        if st.button(
            "Ajouter",
            key="add_catalog_game",
            disabled=selected_catalog_game is None,
            use_container_width=True,
        ):
            ordered_games.append(_catalog_game_entry(selected_catalog_game))
            st.session_state.config_ordered_games = ordered_games
            st.rerun()

    with st.expander("Ajouter un jeu personnalisé", expanded=False):
        custom_icon = st.text_input("Icône ou emoji", key="new_custom_game_icon")
        custom_name = st.text_input("Nom", key="new_custom_game_name")
        custom_rule = st.text_area(
            "Objectif ou règle courte",
            height=90,
            key="new_custom_game_rule",
        )
        custom_flow = st.text_area(
            "Déroulement",
            height=90,
            key="new_custom_game_flow",
        )
        first_column, second_column = st.columns(2)
        with first_column:
            custom_distance = st.text_input("Distance", key="new_custom_game_distance")
        with second_column:
            custom_victory = st.text_input(
                "Condition de victoire",
                key="new_custom_game_victory",
            )
        if st.button(
            "Ajouter le jeu personnalisé",
            key="add_custom_game",
            disabled=not custom_name.strip(),
            use_container_width=True,
        ):
            ordered_games.append(
                _custom_game_entry(
                    custom_name,
                    custom_rule,
                    custom_flow,
                    custom_distance,
                    custom_victory,
                    custom_icon,
                )
            )
            st.session_state.config_ordered_games = ordered_games
            st.rerun()

    ordered_games = _render_sortable_games(st, ordered_games)
    st.session_state.config_ordered_games = ordered_games

    for index, game in enumerate(ordered_games):
        with st.container(border=True):
            columns = st.columns([4, 1, 1, 1])
            with columns[0]:
                if game.get("type") == "custom":
                    game["icone"] = st.text_input(
                        "Icône ou emoji",
                        value=game.get("icone", ""),
                        key=f"ordered_game_icon_{game['id']}",
                    )
                    game["nom"] = st.text_input(
                        "Nom",
                        value=game.get("nom", ""),
                        key=f"ordered_game_name_{game['id']}",
                    )
                    game["regle"] = st.text_area(
                        "Objectif ou règle courte",
                        value=game.get("regle", ""),
                        height=80,
                        key=f"ordered_game_rule_{game['id']}",
                    )
                    game["deroulement"] = st.text_area(
                        "Déroulement",
                        value=game.get("deroulement", ""),
                        height=80,
                        key=f"ordered_game_flow_{game['id']}",
                    )
                    info_columns = st.columns(2)
                    with info_columns[0]:
                        game["distance"] = st.text_input(
                            "Distance",
                            value=game.get("distance", ""),
                            key=f"ordered_game_distance_{game['id']}",
                        )
                    with info_columns[1]:
                        game["condition_victoire"] = st.text_input(
                            "Condition de victoire",
                            value=game.get("condition_victoire", ""),
                            key=f"ordered_game_victory_{game['id']}",
                        )
                else:
                    st.markdown(f"**{_game_display_label(game)}**")
                    st.caption("Jeu du catalogue")
            with columns[1]:
                if st.button("Monter", key=f"move_up_{game['id']}", disabled=index == 0):
                    st.session_state.config_ordered_games = move_ordered_game(
                        ordered_games,
                        game["id"],
                        -1,
                    )
                    st.rerun()
            with columns[2]:
                if st.button(
                    "Descendre",
                    key=f"move_down_{game['id']}",
                    disabled=index == len(ordered_games) - 1,
                ):
                    st.session_state.config_ordered_games = move_ordered_game(
                        ordered_games,
                        game["id"],
                        1,
                    )
                    st.rerun()
            with columns[3]:
                if st.button("Supprimer", key=f"remove_game_{game['id']}"):
                    st.session_state.config_ordered_games = remove_ordered_game(
                        ordered_games,
                        game["id"],
                    )
                    st.rerun()

    st.session_state.config_ordered_games = ordered_games
    return ordered_games


def game_card_data(game_name: str, selected_games: set[str] | None = None) -> dict:
    metadata = game_metadata_for(game_name)
    return {
        "icon": metadata.get("icon", ""),
        "name": game_name,
        "short_rule": metadata.get("short_rule", ""),
        "distance": metadata.get("distance", ""),
        "victory_condition": metadata.get("victory_condition", ""),
        "selected": game_name in (selected_games or set()),
        "details": formatted_game_rule(game_name, metadata),
    }


def _render_game_catalog_details(st, selected_games: set[str]) -> None:
    with st.expander("Consulter les règles du catalogue", expanded=False):
        for game_name in catalog_game_names():
            card = game_card_data(game_name, selected_games)
            with st.container(border=True):
                title = f"{card['icon']} {card['name']}".strip()
                if card["selected"]:
                    title += " · sélectionné"
                st.markdown(f"**{title}**")
                st.write(card["short_rule"])
                st.caption(
                    f"Distance : {card['distance']} | "
                    f"Victoire : {card['victory_condition']}"
                )
                with st.expander("Détail", expanded=False):
                    st.text(card["details"])


def _render_sortable_games(st, ordered_games: list[dict]) -> list[dict]:
    if len(ordered_games) < 2:
        return ordered_games

    # Streamlit custom components serialize through PyArrow. On the legacy
    # backend even constructing streamlit-sortables could therefore SIGILL.
    if table_backend() == "html":
        st.info("Glisser-déposer indisponible : utilisez Monter / Descendre.")
        return ordered_games

    try:
        from streamlit_sortables import sort_items
    except ImportError:
        st.info("Glisser-déposer indisponible : utilisez Monter / Descendre.")
        return ordered_games

    sortable_items = sortable_game_items(ordered_games)
    sorted_labels = sort_items(
        sortable_items,
        direction="vertical",
        key="config_ordered_games_sortable",
    )
    reordered_games, warning = reordered_games_from_sortable_return(
        ordered_games,
        sorted_labels,
    )
    if warning:
        st.warning(warning)
    return reordered_games


def sortable_game_items(ordered_games: list[dict]) -> list[str]:
    labels_by_id = _sortable_labels_by_id(ordered_games)
    return list(labels_by_id.values())


def _sortable_labels_by_id(ordered_games: list[dict]) -> dict[str, str]:
    base_labels = [
        _game_display_label(game)
        for game in ordered_games
    ]
    duplicate_counts = {
        label: base_labels.count(label)
        for label in base_labels
    }
    seen = {}
    labels_by_id = {}
    for index, (game, base_label) in enumerate(zip(ordered_games, base_labels), start=1):
        seen[base_label] = seen.get(base_label, 0) + 1
        suffix = (
            f" ({seen[base_label]})"
            if duplicate_counts[base_label] > 1
            else ""
        )
        labels_by_id[game["id"]] = f"{index}. {base_label}{suffix}"
    return labels_by_id


def _game_display_label(game: dict) -> str:
    icon = str(game.get("icone") or game.get("icon") or "").strip()
    if not icon and game.get("type") == "catalog":
        icon = game_metadata_for(str(game.get("nom", ""))).get("icon", "")
    name = str(game.get("nom", "")).strip()
    return f"{icon} {name}".strip()


def reordered_games_from_sortable_return(
    ordered_games: list[dict],
    sortable_values: list[str],
) -> tuple[list[dict], str | None]:
    ordered_ids = _ordered_game_ids_from_sortable_values(
        ordered_games,
        sortable_values,
    )
    if ordered_ids is None:
        return (
            ordered_games,
            "Le tri des jeux a renvoyé une valeur inattendue. "
            "L'ordre précédent est conservé.",
        )

    return apply_ordered_game_ids(ordered_games, ordered_ids), None


def _ordered_game_ids_from_sortable_values(
    ordered_games: list[dict],
    sortable_values: list[str],
) -> list[str] | None:
    if len(sortable_values) != len(ordered_games):
        return None

    labels_by_id = _sortable_labels_by_id(ordered_games)
    ids_by_label = {
        label: game_id
        for game_id, label in labels_by_id.items()
    }
    known_ids = set(labels_by_id)
    ordered_ids = []
    for value in sortable_values:
        game_id = _game_id_from_sortable_value(value)
        if game_id is None:
            game_id = ids_by_label.get(value)
        if game_id is None:
            game_id = _game_id_from_display_value(ordered_games, value)
        if game_id is None or game_id not in known_ids or game_id in ordered_ids:
            return None
        ordered_ids.append(game_id)

    if set(ordered_ids) != known_ids:
        return None
    return ordered_ids


def _game_id_from_sortable_value(value: str) -> str | None:
    if SORTABLE_GAME_SEPARATOR not in value:
        return None
    game_id, _display_label = value.split(SORTABLE_GAME_SEPARATOR, 1)
    return game_id or None


def _game_id_from_display_value(ordered_games: list[dict], value: str) -> str | None:
    display_label = _strip_sortable_position(value)
    matching_games = [
        game
        for game in ordered_games
        if _game_display_label(game) == display_label
        or str(game.get("nom", "")).strip() == display_label
    ]
    if len(matching_games) != 1:
        return None
    return matching_games[0]["id"]


def _strip_sortable_position(value: str) -> str:
    _prefix, separator, suffix = value.partition(". ")
    if separator and _prefix.strip().isdigit():
        return suffix.strip()
    return value.strip()


def _session_ordered_games(session_state) -> list[dict]:
    if "config_ordered_games" not in session_state:
        session_state["config_ordered_games"] = [
            _catalog_game_entry(game)
            for game in session_state.get("config_selected_games", [])
        ]
    return [dict(game) for game in session_state["config_ordered_games"]]


def _catalog_game_entry(name: str) -> dict:
    catalog_id = game_metadata_for(name).get("id") or name
    return {"id": f"catalog:{catalog_id}", "type": "catalog", "nom": name}


def _custom_game_entry(
    name: str,
    rule: str = "",
    flow: str = "",
    distance: str = "",
    victory_condition: str = "",
    icon: str = "",
) -> dict:
    return {
        "id": f"custom:{uuid4().hex}",
        "type": "custom",
        "icone": icon.strip(),
        "nom": name.strip(),
        "regle": rule.strip(),
        "deroulement": flow.strip(),
        "distance": distance.strip(),
        "condition_victoire": victory_condition.strip(),
    }


def apply_ordered_game_ids(ordered_games: list[dict], ordered_ids: list[str]) -> list[dict]:
    games_by_id = {
        game["id"]: game
        for game in ordered_games
    }
    reordered = [
        games_by_id[game_id]
        for game_id in ordered_ids
        if game_id in games_by_id
    ]
    reordered.extend(
        game
        for game in ordered_games
        if game["id"] not in ordered_ids
    )
    return reordered


def move_ordered_game(ordered_games: list[dict], game_id: str, direction: int) -> list[dict]:
    reordered = list(ordered_games)
    index = next(
        (current_index for current_index, game in enumerate(reordered) if game["id"] == game_id),
        None,
    )
    if index is None:
        return reordered
    target_index = max(0, min(len(reordered) - 1, index + direction))
    reordered[index], reordered[target_index] = reordered[target_index], reordered[index]
    return reordered


def remove_ordered_game(ordered_games: list[dict], game_id: str) -> list[dict]:
    return [
        game
        for game in ordered_games
        if game["id"] != game_id
    ]


def _render_absences_expander(
    st,
    players_text: str,
    rounds: str | int | None,
    mode: str,
    courts: int | None,
    badminton_strategy: str | None,
) -> list[dict]:
    st.divider()
    with st.expander("Absences (optionnel)", expanded=False):
        return _render_absences_configuration(
            st, players_text, rounds, mode, courts, badminton_strategy
        )


def _render_absences_configuration(
    st,
    players_text: str,
    rounds: str | int | None,
    mode: str,
    courts: int | None,
    badminton_strategy: str | None,
) -> list[dict]:
    st.caption("Indiquez uniquement les manches auxquelles un joueur ne pourra pas participer.")
    player_names = [line.strip() for line in players_text.splitlines() if line.strip()]
    if not player_names:
        st.caption("Renseignez les joueurs avant d'indiquer leurs disponibilités.")
        return []

    absence_count = st.number_input(
        "Nombre d'indisponibilités à renseigner",
        min_value=0,
        step=1,
        key="config_absence_count",
    )
    if int(absence_count) == 0:
        return []

    round_options = _round_options_for_absences(
        player_count=len(player_names),
        rounds=rounds,
        mode=mode,
        courts=courts,
        badminton_strategy=badminton_strategy,
    )
    absences = []
    for index in range(int(absence_count)):
        columns = st.columns([1, 2, 1])
        with columns[0]:
            player = st.selectbox(
                "Joueur",
                options=player_names,
                key=f"absence_player_{index}",
            )
        with columns[1]:
            absence_rounds = st.multiselect(
                "Manches",
                options=round_options,
                key=f"absence_rounds_{index}",
            )
            if len(absence_rounds) == len(round_options):
                st.warning(
                    "Ce joueur est absent pendant tout le tournoi. "
                    "Retirez-le plutôt de la liste des participants."
                )
        with columns[2]:
            if st.button("Supprimer", key=f"absence_remove_{index}"):
                remove_absence_constraint(st.session_state, index, int(absence_count))
                st.rerun()
        absences.append({"joueur": player, "manches": absence_rounds})

    return absences


def remove_absence_constraint(session_state, index: int, absence_count: int) -> None:
    for current_index in range(index, absence_count - 1):
        session_state[f"absence_player_{current_index}"] = session_state.get(
            f"absence_player_{current_index + 1}",
            "",
        )
        session_state[f"absence_rounds_{current_index}"] = session_state.get(
            f"absence_rounds_{current_index + 1}",
            [],
        )
    session_state.pop(f"absence_player_{absence_count - 1}", None)
    session_state.pop(f"absence_rounds_{absence_count - 1}", None)
    session_state["config_absence_count"] = max(0, absence_count - 1)


def _round_options_for_absences(
    *,
    player_count: int,
    rounds: str | int | None,
    mode: str,
    courts: int | None,
    badminton_strategy: str | None,
) -> list[int]:
    if isinstance(rounds, int):
        round_count = rounds
    elif mode == "badminton" and courts is not None:
        round_count = badminton_round_plan(
            player_count,
            courts,
            badminton_strategy or MAXIMUM_PLAY_TIME,
        ).round_count
    else:
        round_count = manches_par_tournoi(player_count)

    return list(range(1, round_count + 1))


def _render_badminton_plan_preview(
    st,
    players_text: str,
    courts: int | None,
    rounds: str | int | None,
    badminton_strategy: str | None,
    target_rests: int | None = None,
) -> None:
    player_count = len([line for line in players_text.splitlines() if line.strip()])
    if player_count < 4 or courts is None:
        return

    try:
        if isinstance(rounds, int) and badminton_strategy is None and target_rests is not None:
            plan = rests_per_player_plan(player_count, courts, target_rests)
        elif isinstance(rounds, int):
            plan = manual_badminton_round_plan(player_count, courts, rounds)
        elif badminton_strategy is not None:
            plan = badminton_round_plan(player_count, courts, badminton_strategy)
        else:
            return
    except ValueError as error:
        st.warning(str(error))
        return

    st.caption("Prévision badminton")
    summary = _badminton_plan_summary(plan)
    columns = st.columns(len(summary))
    for column, (label, value) in zip(columns, summary.items()):
        column.metric(label, value)


def _badminton_plan_summary(plan) -> dict:
    if plan.rests_per_player == plan.max_rests_per_player:
        rest_balance = "✓"
    else:
        rest_balance = f"{plan.rests_per_player} ou {plan.max_rests_per_player}"
    return {
        "Manches": plan.round_count,
        "Matchs / joueur": plan.matches_per_player,
        "Repos / joueur": plan.rests_per_player,
        "Équilibre repos": rest_balance,
        "Matchs totaux": plan.total_matches,
        "Terrains inutilisés": plan.unused_court_slots,
    }


def _planned_match_count(configuration, played_round_count: int) -> int | None:
    if not configuration.badminton_matches_by_round:
        return None
    if played_round_count >= len(configuration.badminton_matches_by_round):
        return None
    return configuration.badminton_matches_by_round[played_round_count]


def _render_badminton_tiebreakers(st) -> None:
    with st.expander("Critères de départage", expanded=False):
        st.markdown(
            """
1. Nombre de victoires
2. Difficulté du parcours : somme des victoires de tous les adversaires rencontrés. Une valeur élevée indique que le joueur a joué contre des joueurs qui gagnent beaucoup.
3. Force des partenaires : somme des victoires de tous les partenaires de jeu. À victoires égales, une valeur plus faible signifie que le joueur a performé avec des partenaires moins bien classés — ce qui valorise sa performance.
4. Défaites
5. Ordre alphabétique
"""
        )


def _render_current_round(st, current_round, played_round_count: int) -> None:
    total_rounds = len(st.session_state.tournament.rounds)
    st.subheader(f"Manche {current_round.number}")
    st.caption(f"Progression : manche {current_round.number} sur {total_rounds}")
    _render_round_availability(
        st,
        current_round,
        st.session_state.tournament.courts,
    )
    winners = []

    columns = _match_grid(st, len(current_round.matches))
    for match_index, (column, match) in enumerate(zip(columns, current_round.matches), start=1):
        with column:
            winner = _render_match_card(
                st,
                f"Terrain {match.court or match_index}",
                match.team1,
                match.team2,
                result_key=f"winner_{current_round.number}_{match_index}",
                compact=True,
            )
        winners.append(winner)

    _render_round_inactive_players(st, current_round)

    if st.button(
        "Valider la manche",
        key="validate_badminton_round",
        type="primary",
        use_container_width=True,
    ):
        if any(winner is None for winner in winners):
            st.error("Renseignez le résultat de chaque match.")
            return

        try:
            state = validate_current_round(
                st.session_state.tournament,
                played_round_count,
                winners,
            )
            st.session_state.tournament_state = state
            st.session_state.played_rounds = list(state.played_rounds)
            st.session_state.results = dict(state.known_results)
            st.session_state.ranking = ranking_rows(
                st.session_state.tournament,
                played_round_count + 1,
            )
            _auto_save_streamlit_state(st)
            st.rerun()
        except Exception as error:
            st.error(str(error))


def _render_round_availability(st, rnd, available_courts: int | None) -> None:
    if available_courts is None:
        st.caption(f"Terrains utilisés : {len(rnd.matches)}")
    else:
        st.caption(f"Terrains utilisés : {len(rnd.matches)} / {available_courts}")


def _match_grid(st, count: int) -> list:
    """Colonnes pour afficher ``count`` cartes de match côte à côte (6 par ligne au plus)."""
    per_row = min(CONTINUOUS_MAX_COURTS_PER_ROW, max(count, 1))
    columns = []
    for start in range(0, count, per_row):
        columns += st.columns(per_row)[: min(per_row, count - start)]
    return columns


def _render_match_card(
    st,
    title: str,
    team1,
    team2,
    *,
    result_key: str | None = None,
    winner_label: str | None = None,
    compact: bool = False,
):
    with st.container(border=True):
        st.markdown(f"**{title}**")
        if compact:
            st.markdown(f"**Éq. A** · {team1}  \n**Éq. B** · {team2}")
        else:
            first_column, second_column = st.columns(2)
            first_column.markdown(f"**Équipe A**  \n{team1}")
            second_column.markdown(f"**Équipe B**  \n{team2}")
        if winner_label:
            st.success(winner_label)
            return None
        return st.radio(
            "Gagnant" if compact else "Résultat",
            options=[1, 2],
            format_func=lambda value: (
                ("Éq. A gagne" if value == 1 else "Éq. B gagne")
                if compact
                else ("Équipe A gagne" if value == 1 else "Équipe B gagne")
            ),
            index=None,
            horizontal=True,
            key=result_key,
            label_visibility="collapsed" if compact else "visible",
        )


def _render_round_inactive_players(st, rnd) -> None:
    if rnd.absent_players:
        st.caption("Absents imposés : " + ", ".join(player.name for player in rnd.absent_players))
    if rnd.resting_players:
        st.caption("Joueurs au repos : " + ", ".join(player.name for player in rnd.resting_players))


def _initialize_badminton_session(session_state) -> None:
    defaults = {
        "tournament": None,
        "tournament_state": TournamentState(),
        "played_rounds": [],
        "results": {},
        "ranking": [],
        "current_unusual_round": 0,
    }
    for key, value in defaults.items():
        if key not in session_state:
            session_state[key] = value


def _yaml_files() -> list[Path]:
    # La configuration par défaut d'abord, puis les yaml posés à côté du
    # projet ou de l'exécutable (et dans le dossier de données en bundle).
    from config import APP_PATHS, CONFIG_FILE, PROJECT_ROOT
    folders = [PROJECT_ROOT] + ([APP_PATHS.data] if APP_PATHS else [])
    others = sorted(
        path.resolve()
        for folder in folders
        for path in folder.glob("*.yaml")
        if not path.name.endswith(".example.yaml")
    )
    default = [CONFIG_FILE.resolve()] if CONFIG_FILE.exists() else []
    return list(dict.fromkeys(default + others))


def _load_yaml_config(session_state) -> dict:
    from config import load_tournament_config
    selected = session_state.get("config_yaml_file")
    if selected:
        path = Path(selected)
        if path.exists():
            return load_tournament_config(path)
    return load_tournament_config()


def _render_yaml_selector(st) -> None:
    yaml_files = _yaml_files()
    if len(yaml_files) <= 1:
        return
    options = [str(p) for p in yaml_files]

    def _on_yaml_change():
        keys_to_clear = [
            k for k in st.session_state
            if k.startswith(("config_", "tf_")) and k != "config_yaml_file"
        ]
        for k in keys_to_clear:
            del st.session_state[k]

    st.selectbox(
        "Fichier de configuration",
        options=options,
        format_func=lambda p: Path(p).stem,
        key="config_yaml_file",
        on_change=_on_yaml_change,
    )


def _initialize_configuration_session(session_state) -> None:
    from streamlit_config import _parse_players_with_levels
    cfg = _load_yaml_config(session_state)
    players_raw = cfg["players"]
    player_names, player_levels = _parse_players_with_levels("\n".join(players_raw))
    rounds = cfg["tournament_rounds"]
    absences = cfg["absences"]
    try:
        cfg_date = date.fromisoformat(cfg["tournament_date"]) if cfg.get("tournament_date") else date.today()
    except (ValueError, TypeError):
        cfg_date = date.today()
    defaults = {
        "app_configuration": None,
        "config_mode": cfg["tournament_mode"],
        "config_name": cfg["tournament_name"],
        "config_date": cfg_date,
        "config_rounds_mode": "auto" if rounds is None else "personnalise",
        "config_badminton_rounds_mode": "personnalise" if isinstance(rounds, int) else MAXIMUM_PLAY_TIME,
        "config_rounds": rounds or 1,
        "config_players": "\n".join(player_names),
        "config_games": "\n".join(cfg["games"]),
        "config_selected_games": cfg["games"] or catalog_game_names(),
        "config_custom_game_count": 0,
        "config_absence_count": len(absences),
        "config_courts": cfg["tournament_courts"] or 5,
        "config_badminton_rotation": (
            CONTINUOUS_ROTATION
            if cfg.get("tournament_rotation") == CONTINUOUS_ROTATION
            else ROUND_ROTATION
        ),
    }
    for key, value in defaults.items():
        if key not in session_state:
            session_state[key] = value
    _level_label = {1: "Débutant", 2: "Intermédiaire", 3: "Confirmé"}
    for name, level in player_levels.items():
        level_key = f"config_level_{name}"
        if level_key not in session_state:
            session_state[level_key] = _level_label.get(level, "")
    for index, absence in enumerate(absences):
        player_key = f"absence_player_{index}"
        rounds_key = f"absence_rounds_{index}"
        if player_key not in session_state:
            session_state[player_key] = absence.get("joueur", "")
        if rounds_key not in session_state:
            session_state[rounds_key] = absence.get("manches", [])

    if cfg["tournament_mode"] in TEAM_FORMATS:
        prefill_team_form(session_state, cfg)

    # Pré-remplissage du formulaire poules depuis YAML
    pool_teams = cfg.get("pool_teams") or []
    if pool_teams and cfg["tournament_mode"] == "poules":
        pool_courts = cfg.get("tournament_courts") or 2
        pool_defaults = {
            "pool_config_courts": pool_courts,
            "pool_config_pool_count": cfg.get("pool_count") or 1,
            "pool_config_team_count": len(pool_teams),
            "pool_config_advancing": cfg.get("pool_teams_advancing", 2),
            "pool_score_target": cfg.get("pool_score_target", 15),
            "pool_score_lead": cfg.get("pool_score_min_lead", 2),
            "pool_score_max": cfg.get("pool_score_max", 21),
        }
        for key, value in pool_defaults.items():
            if key not in session_state:
                session_state[key] = value
        for i, team in enumerate(pool_teams):
            if f"pool_p1_{i}" not in session_state:
                session_state[f"pool_p1_{i}"] = team.get("player1", "")
            if f"pool_p2_{i}" not in session_state:
                session_state[f"pool_p2_{i}"] = team.get("player2", "")
            if f"pool_tname_{i}" not in session_state:
                session_state[f"pool_tname_{i}"] = team.get("name") or ""


def _badminton_round_strategy_label(value: str) -> str:
    labels = {
        MINIMAL_DURATION: "Format le plus court",
        MAXIMUM_PLAY_TIME: "Utilisation maximale des terrains",
        RESTS_PER_PLAYER: "X repos / joueur",
        "personnalise": "Personnalisé",
    }
    return labels[value]


def _badminton_rotation_label(value: str) -> str:
    return {
        ROUND_ROTATION: "Par manches",
        CONTINUOUS_ROTATION: "Rotation continue",
    }[value]


def _badminton_rotation_help() -> str:
    return (
        "Par manches : tous les terrains démarrent ensemble et la manche suivante "
        "est générée quand tous les résultats sont saisis.\n\n"
        "Rotation continue : dès qu'un terrain (ou un atelier de jeu) se libère, "
        "l'application propose un nouveau match avec les joueurs qui attendent "
        "depuis le plus longtemps ; en jeux insolites, ceux qui ont le moins "
        "pratiqué ce jeu passent en priorité."
    )


def _badminton_round_strategy_help() -> str:
    return (
        "Format le plus court : Cherche le plus petit nombre de manches permettant "
        "à tous les joueurs de disputer le même nombre de matchs. Certains terrains "
        "peuvent rester inutilisés lors de certaines manches.\n\n"
        "Utilisation maximale des terrains : Utilise autant que possible tous les "
        "terrains à chaque manche et équilibre les repos entre les joueurs. Ce choix "
        "peut nécessiter davantage de manches.\n\n"
        "X repos / joueur : Calcule automatiquement le nombre de manches pour que "
        "chaque joueur se repose exactement (ou presque) le nombre de fois souhaité."
    )


RANKING_ROW_COLORS = {
    "gold": "background-color: #FFD966; color: #1F1F1F;",
    "silver": "background-color: #D9E1F2; color: #1F1F1F;",
    "bronze": "background-color: #F4B183; color: #1F1F1F;",
    "last": "background-color: #F4CCCC; color: #1F1F1F;",
}


def _ranking_row_style(row, total_rows: int) -> list[str]:
    rank = row.get("Rang")
    style = ""
    if rank == 1:
        style = RANKING_ROW_COLORS["gold"]
    elif rank == 2:
        style = RANKING_ROW_COLORS["silver"]
    elif rank == 3:
        style = RANKING_ROW_COLORS["bronze"]
    elif rank == total_rows:
        style = RANKING_ROW_COLORS["last"]
    return [style] * len(row)


def _styled_ranking_dataframe(rows, total_rows: int | None = None):
    import pandas as pd

    dataframe = pd.DataFrame(rows)
    return dataframe.style.apply(
        _ranking_row_style,
        axis=1,
        total_rows=total_rows or len(dataframe),
    )


def _apply_global_style(st) -> None:
    st.markdown(
        """
<style>
    html {
        font-size: 14px !important;
    }
    .block-container {
        max-width: 1800px;
        padding-left: clamp(.75rem, 2vw, 2rem);
        padding-right: clamp(.75rem, 2vw, 2rem);
        padding-top: 3.5rem;
        padding-bottom: 2rem;
    }
    h1 {
        font-size: 1.8rem !important;
        padding: .25rem 0 !important;
    }
    h2 {
        font-size: 1.4rem !important;
        padding: .25rem 0 !important;
    }
    h3 {
        font-size: 1.15rem !important;
        padding: .2rem 0 !important;
    }
    div[data-testid="stVerticalBlock"] {
        gap: .6rem;
    }
    div[data-testid="stTextInput"],
    div[data-testid="stDateInput"],
    div[data-testid="stNumberInput"],
    div[data-testid="stRadio"],
    div[data-testid="stSelectbox"] {
        max-width: 620px;
    }
    div[data-testid="stDataFrame"],
    div[data-testid="stTable"] {
        overflow-x: auto;
    }
    div[data-testid="stDataFrame"] {
        min-height: 220px;
    }
    div[data-testid="stMetric"] {
        min-width: 120px;
    }
    div[data-testid="stButton"] button,
    div[data-testid="stDownloadButton"] button {
        min-height: 2.25rem;
        font-weight: 650;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 8px;
    }
    [data-testid="stMarkdownContainer"] p {
        line-height: 1.45;
    }
</style>
""",
        unsafe_allow_html=True,
    )


def _render_file_workflows(st) -> None:
    st.subheader("Générer un tournoi")

    if st.button("Générer le tournoi", type="primary", use_container_width=True):
        try:
            with st.spinner("Génération du tournoi..."):
                output_path = generate_tournament_file()
            _store_generated_file(st, output_path)
            st.success(f"Fichier créé : {output_path}")
        except Exception as error:
            st.error(str(error))

    _render_download(st, "generated_tournament", "Télécharger le tournoi")

    st.divider()
    st.subheader("Continuer un tournoi")
    uploaded_file = st.file_uploader(
        "Sélectionner le fichier Excel du tournoi",
        type=["xlsx"],
    )
    if st.button(
        "Continuer le tournoi",
        disabled=uploaded_file is None,
        use_container_width=True,
    ):
        try:
            source_path = save_uploaded_excel(
                uploaded_file.name,
                uploaded_file.getvalue(),
            )
            with st.spinner("Génération de la manche suivante..."):
                output_path = continue_tournament_file(source_path)
            _store_generated_file(st, output_path, key="continued_tournament")
            st.success(f"Fichier créé : {output_path}")
        except Exception as error:
            st.error(str(error))

    _render_download(
        st,
        "continued_tournament",
        "Télécharger le tournoi continué",
    )


def _store_generated_file(st, output_path: Path, key: str = "generated_tournament") -> None:
    st.session_state[key] = {
        "name": output_path.name,
        "data": output_path.read_bytes(),
    }


def _render_download(st, key: str, label: str) -> None:
    generated_file = st.session_state.get(key)
    if not generated_file:
        return

    st.download_button(
        label,
        data=generated_file["data"],
        file_name=generated_file["name"],
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


def _render_state_download(st) -> None:
    state_data = _state_file_bytes(st)
    if state_data is None:
        return
    state_path = Path(st.session_state.state_file_path)
    st.download_button(
        "Télécharger la sauvegarde",
        data=state_data,
        file_name=state_path.name,
        mime="application/json",
        use_container_width=True,
    )


def _error_message(output: str, fallback: str) -> str:
    message = output.strip()
    return message if message else fallback


# ===========================================================================
# Mode tournoi par poules
# ===========================================================================

def _render_pool_configuration_form(st) -> None:
    """Formulaire de création d'un tournoi par poules."""
    st.divider()
    st.subheader("Informations générales")
    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Nom du tournoi", key="pool_config_name")
        tournament_date = st.date_input("Date", key="pool_config_date", format="DD/MM/YYYY")
    with col2:
        courts = st.number_input("Nombre de terrains", min_value=1, step=1, key="pool_config_courts")
        pool_count = st.number_input(
            "Nombre de poules (phase 1)",
            min_value=1,
            max_value=int(courts),
            step=1,
            key="pool_config_pool_count",
        )

    st.divider()
    st.subheader("Équipes")
    st.caption("Saisissez les équipes : un nom optionnel, puis les deux joueurs.")

    team_count = st.number_input("Nombre d'équipes", min_value=2, step=1, key="pool_config_team_count", value=4)
    teams_input: list[dict] = []
    valid = True
    for i in range(int(team_count)):
        c1, c2, c3 = st.columns([2, 2, 2])
        with c1:
            p1 = st.text_input(f"Joueur 1 — Éq. {i + 1}", key=f"pool_p1_{i}")
        with c2:
            p2 = st.text_input(f"Joueur 2 — Éq. {i + 1}", key=f"pool_p2_{i}")
        with c3:
            tname = st.text_input(f"Nom d'équipe (optionnel)", key=f"pool_tname_{i}", label_visibility="visible")
        if not p1.strip() or not p2.strip():
            valid = False
        teams_input.append({"player1": p1.strip(), "player2": p2.strip(), "name": tname.strip() or None})

    st.divider()
    st.subheader("Règles du score")
    score_col1, score_col2, score_col3 = st.columns(3)
    with score_col1:
        target = st.number_input("Score cible", min_value=1, value=15, key="pool_score_target")
    with score_col2:
        min_lead = st.number_input("Écart minimum", min_value=1, value=2, key="pool_score_lead")
    with score_col3:
        max_score = st.number_input("Score maximum", min_value=int(target), value=21, key="pool_score_max")

    st.divider()
    st.subheader("Phase 2")
    teams_advancing = st.number_input(
        "Équipes qualifiées par poule",
        min_value=1,
        max_value=max(1, int(team_count) // int(pool_count)),
        value=min(2, max(1, int(team_count) // int(pool_count))),
        step=1,
        key="pool_config_advancing",
    )
    from pool_generator import phase2_options as _p2_options
    options = _p2_options(int(team_count), int(pool_count), int(teams_advancing))
    if options:
        p2_labels = [o["label"] for o in options]
        p2_choice = st.radio("Organisation de la phase 2", options=p2_labels, key="pool_config_phase2")
        p2_pool_count = options[p2_labels.index(p2_choice)]["pool_count"]
    else:
        st.info("Pas assez d'équipes qualifiées pour organiser une phase 2.")
        p2_pool_count = 1

    st.divider()
    # Téléchargement de la configuration en YAML
    if valid:
        import yaml as _yaml
        yaml_teams = [
            ({"joueur1": t["player1"], "joueur2": t["player2"], "nom": t["name"]}
             if t["name"] else {"joueur1": t["player1"], "joueur2": t["player2"]})
            for t in teams_input
        ]
        yaml_data = {
            "tournoi": {
                "mode": "poules",
                "nom": name or "",
                "date": tournament_date.isoformat(),
                "terrains": int(courts),
                "poules": int(pool_count),
                "equipes_qualifiees": int(teams_advancing),
                "score_cible": int(target),
                "ecart_min": int(min_lead),
                "score_max": int(max_score),
            },
            "equipes": yaml_teams,
        }
        yaml_str = _yaml.dump(yaml_data, allow_unicode=True, default_flow_style=False, sort_keys=False)
        fname = f"{(name or 'tournoi_poules').replace(' ', '_')}.yaml"
        st.download_button(
            "💾 Télécharger la configuration (YAML)",
            data=yaml_str.encode("utf-8"),
            file_name=fname,
            mime="text/yaml",
            key="pool_download_yaml",
        )

    if not valid:
        st.warning("Veuillez remplir tous les joueurs des équipes.")
    elif st.button("Lancer le tournoi par poules", type="primary", use_container_width=True, key="pool_launch"):
        try:
            tournament = create_pool_tournament(
                teams_input=teams_input,
                courts=int(courts),
                pool_count=int(pool_count),
                teams_advancing_per_pool=int(teams_advancing),
                phase2_pool_count=p2_pool_count,
                score_config=ScoreConfig(
                    target=int(target),
                    min_lead=int(min_lead),
                    max_score=int(max_score),
                ),
                name=name or None,
                date=tournament_date.isoformat(),
            )
            st.session_state.pool_tournament = tournament
            st.rerun()
        except Exception as e:
            st.error(str(e))


def _render_pool_app(st, tournament) -> None:
    """Interface principale pour un tournoi par poules en cours."""
    name = tournament.name or "Tournoi par poules"
    st.header(name)

    btn_col1, btn_col2, btn_col3 = st.columns([2, 2, 3])
    with btn_col1:
        if st.button("← Nouveau tournoi", key="pool_new_tournament"):
            st.session_state.pop("pool_tournament", None)
            st.rerun()
    with btn_col2:
        if st.button("💾 Sauvegarder", key="pool_save"):
            try:
                path = save_pool_tournament(tournament)
                st.success(f"Sauvegardé : {path.name}")
            except Exception as e:
                st.error(str(e))
    with btn_col3:
        try:
            from pool_excel_export import export_pool_tournament_to_bytes
            xlsx_bytes = export_pool_tournament_to_bytes(tournament)
            fname = f"{(tournament.name or 'tournoi_poules').replace(' ', '_')}.xlsx"
            st.download_button(
                "📥 Exporter Excel",
                data=xlsx_bytes,
                file_name=fname,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="pool_export_excel",
            )
        except Exception as e:
            st.caption(f"Export indisponible : {e}")

    phase = tournament.current_phase
    phase_number = phase.number if phase else len(tournament.phases)

    # Bandeau de progression
    active_phase = tournament.current_phase or tournament.phases[phase_number - 1]
    total_matches = sum(len(pool.matches) for pool in active_phase.pools)
    played_matches = sum(1 for pool in active_phase.pools for m in pool.matches if m.is_played)
    pct = int(played_matches / total_matches * 100) if total_matches else 0
    st.success(
        f"Phase {phase_number} · "
        f"{len(tournament.teams)} équipes · "
        f"{tournament.courts} terrain(s) · "
        f"{played_matches}/{total_matches} matchs ({pct} %)"
    )

    # Tournoi clos : classement final uniquement
    if tournament.is_complete:
        tabs = st.tabs(["Classement final", "Classements par poule"])
        with tabs[0]:
            _render_final_standings(st, tournament)
        with tabs[1]:
            _render_pool_standings_all(st, phase_number, tournament)
        return

    # Vue organisateur : prochains matchs par terrain
    _render_organizer_view(st, tournament)

    phase = tournament.current_phase or tournament.phases[phase_number - 1]
    if len(phase.pools) <= 4:
        cols = st.columns(len(phase.pools))
        for col, pool in zip(cols, phase.pools):
            with col:
                st.subheader(pool.name)
                _render_pool_tab(st, tournament, pool)
    else:
        tabs = st.tabs([pool.name for pool in phase.pools])
        for tab, pool in zip(tabs, phase.pools):
            with tab:
                _render_pool_tab(st, tournament, pool)

    # Boutons de fin de phase
    if can_advance(tournament):
        st.divider()
        st.success("Tous les matchs de cette phase sont terminés !")
        from pool_generator import phase2_options as _p2_opts
        last_phase = tournament.phases[-1]
        options = _p2_opts(
            len(tournament.teams),
            len(last_phase.pools),
            last_phase.teams_advancing_per_pool,
        )
        col_next, col_end = st.columns(2)
        with col_end:
            if st.button("Terminer le tournoi ici", key="pool_finish"):
                tournament.finished = True
                st.rerun()
        if options:
            p2_labels = [o["label"] for o in options]
            p2_choice = st.radio("Organisation de la phase suivante", options=p2_labels, key="pool_phase2_choice")
            p2_pool_count = options[p2_labels.index(p2_choice)]["pool_count"]
            with col_next:
                if st.button("Passer à la phase suivante", type="primary", key="pool_advance"):
                    advance_to_next_phase(tournament, phase2_pool_count=p2_pool_count)
                    st.rerun()

    # Résultats des phases précédentes
    if len(tournament.phases) > 1:
        for prev_phase in tournament.phases[:-1]:
            with st.expander(f"Résultats Phase {prev_phase.number}", expanded=False):
                _render_pool_standings_all(st, prev_phase.number, tournament)


def _render_organizer_view(st, tournament) -> None:
    """Bandeau compact : terrains en cours et prochains matchs à appeler."""
    phase = tournament.current_phase
    if phase is None:
        return

    all_matches = [m for pool in phase.pools for m in pool.matches]
    pending = [m for m in all_matches if not m.is_played]
    if not pending:
        return

    # Round actif = round_number le plus bas parmi les matchs non joués
    min_round = min((m.round_number or 0) for m in pending)
    current_round = [m for m in pending if (m.round_number or 0) == min_round]
    next_round_num = min_round + 1
    next_round = [m for m in pending if (m.round_number or 0) == next_round_num]

    with st.expander(f"🎯 Organisateur — Tour {min_round} en cours ({len(current_round)} match(s))", expanded=True):
        # Matchs en cours, triés par terrain
        cols = st.columns(min(len(current_round), 4))
        for col, match in zip(cols, sorted(current_round, key=lambda m: m.court or 0)):
            with col:
                pool_name = next(
                    (pool.name for pool in phase.pools if match in pool.matches), ""
                )
                st.markdown(
                    f"**T{match.court}** · *{pool_name}*  \n"
                    f"{match.team1.label()}  \n"
                    f"vs  \n"
                    f"{match.team2.label()}"
                )
        if next_round:
            st.caption(
                f"Prochains (tour {next_round_num}) : "
                + " · ".join(
                    f"T{m.court} {m.team1.label()} / {m.team2.label()}"
                    for m in sorted(next_round, key=lambda m: m.court or 0)
                )
            )


def _render_pool_tab(st, tournament, pool) -> None:
    """Colonne d'une poule : matchs groupés par tour + classement."""
    st.caption(tournament.score_config.validation_hint())

    # Groupe les matchs par numéro de tour
    from collections import defaultdict
    rounds: dict[int, list] = defaultdict(list)
    for match in pool.matches:
        key = match.round_number if match.round_number is not None else 0
        rounds[key].append(match)

    for round_num in sorted(rounds):
        round_matches = rounds[round_num]
        all_played = all(m.is_played for m in round_matches)
        label = f"Tour {round_num}" if round_num > 0 else "Matchs"
        courts_str = ", ".join(f"T{m.court}" for m in round_matches)
        icon = "✅" if all_played else ("🔜" if any(m.is_played for m in round_matches) else "⏳")
        with st.expander(f"{icon} {label} — {courts_str}", expanded=not all_played):
            for match in round_matches:
                _render_single_match(st, tournament, match)

    st.divider()
    # Classement de la poule en bas de l'onglet
    st.markdown("**Classement**")
    standings = rank_pool(pool)
    _render_standings_table(st, standings)


def _render_single_match(st, tournament, match) -> None:
    """Affiche un match unique avec saisie ou résultat."""
    if match.is_played:
        col1, col2 = st.columns([6, 1])
        with col1:
            winner = match.team1.label() if match.winner == 1 else match.team2.label()
            st.write(
                f"✅ **{match.team1.label()}** {match.score1} — "
                f"{match.score2} **{match.team2.label()}**"
                f" &nbsp; _(Terrain {match.court})_"
            )
        with col2:
            if st.button("✏️", key=f"pool_edit_{match.id}", help="Modifier le score"):
                reset_match_score(tournament, match.id)
                st.rerun()
    else:
        st.markdown(
            f"🏸 **{match.team1.label()}** vs **{match.team2.label()}**"
            f" &nbsp; — &nbsp; Terrain {match.court}"
        )
        col1, col2, col3 = st.columns([3, 3, 2])
        with col1:
            s1 = st.number_input(
                match.team1.label(), min_value=0, step=1,
                key=f"pool_s1_{match.id}",
            )
        with col2:
            s2 = st.number_input(
                match.team2.label(), min_value=0, step=1,
                key=f"pool_s2_{match.id}",
            )
        with col3:
            st.write("")
            if st.button("Valider", key=f"pool_submit_{match.id}", type="primary"):
                error = submit_match_score(tournament, match.id, int(s1), int(s2))
                if error:
                    st.error(error)
                else:
                    st.rerun()


def _render_standings_table(st, standings) -> None:
    """Affiche un classement sous forme de tableau HTML simple (sans pyarrow)."""
    headers = ["Rang", "Équipe", "V", "D", "+/-", "Pts +", "Pts -"]
    rows = [
        [i + 1, s.team.label(), s.wins, s.losses, s.point_diff, s.points_for, s.points_against]
        for i, s in enumerate(standings)
    ]
    html = "<table style='width:100%;border-collapse:collapse'>"
    html += "<tr>" + "".join(f"<th style='border:1px solid #ddd;padding:6px;background:#f0f2f6'>{h}</th>" for h in headers) + "</tr>"
    for row in rows:
        html += "<tr>" + "".join(f"<td style='border:1px solid #ddd;padding:6px;text-align:center'>{v}</td>" for v in row) + "</tr>"
    html += "</table>"
    st.html(html)


def _render_pool_standings_all(st, phase_number: int, tournament) -> None:
    """Affiche le classement de toutes les poules d'une phase."""
    phase = None
    for p in tournament.phases:
        if p.number == phase_number:
            phase = p
            break
    if phase is None:
        return

    for pool in phase.pools:
        st.subheader(pool.name)
        _render_standings_table(st, rank_pool(pool))


def _render_final_standings(st, tournament) -> None:
    """Affiche le classement final du tournoi."""
    st.subheader("Classement final")
    standings = final_rankings(tournament)
    headers = ["Rang", "Équipe", "Poule finale", "V", "D", "+/-"]
    rows = [
        [s.rank, s.team.label(), s.pool_name, s.wins, s.losses, s.point_diff]
        for s in standings
    ]
    html = "<table style='width:100%;border-collapse:collapse'>"
    html += "<tr>" + "".join(f"<th style='border:1px solid #ddd;padding:6px;background:#f0f2f6'>{h}</th>" for h in headers) + "</tr>"
    for row in rows:
        html += "<tr>" + "".join(f"<td style='border:1px solid #ddd;padding:6px;text-align:center'>{v}</td>" for v in row) + "</tr>"
    html += "</table>"
    st.html(html)


if __name__ == "__main__":
    render_app()
