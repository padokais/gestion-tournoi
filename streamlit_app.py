from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile

from badminton_rounds import (
    MAXIMUM_PLAY_TIME,
    MINIMAL_DURATION,
    badminton_round_plan,
    manual_badminton_round_plan,
)
from badminton_workflow import (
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
from main import main as generate_tournament
from tournament import command_continue
from game_catalog import catalog_game_names
from excel_import import full_tournament_from_excel, tournament_from_excel
from streamlit_config import (
    build_streamlit_config,
    configuration_to_yaml,
    generate_from_streamlit_config,
    streamlit_output_filename,
)
from unusual_games_workflow import (
    export_tournament_with_results as export_unusual_games_tournament,
    ranking_rows as unusual_games_ranking_rows,
    tournament_state as unusual_games_tournament_state,
    validate_current_round as validate_unusual_games_round,
)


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


def render_app() -> None:
    import streamlit as st

    _initialize_configuration_session(st.session_state)
    _initialize_badminton_session(st.session_state)
    st.set_page_config(
        page_title="Gestionnaire de tournois 2v2",
        layout="wide",
    )
    _apply_global_style(st)
    st.title("Gestionnaire de tournois 2v2")
    st.write("Configurez et pilotez votre tournoi directement dans l’application.")
    _render_configuration_form(st)

    tournament = st.session_state.tournament
    configuration = st.session_state.app_configuration
    if tournament is None or configuration is None:
        return

    st.divider()
    if tournament.mode == "badminton":
        _render_badminton_app(st, tournament, configuration)
    else:
        _render_unusual_games_app(st, tournament)


def _render_configuration_form(st) -> None:
    st.header("Configuration")
    mode = st.selectbox(
        "Mode",
        options=["jeux_insolites", "badminton"],
        format_func=lambda value: (
            "Jeux insolites" if value == "jeux_insolites" else "Badminton"
        ),
        key="config_mode",
    )
    first_column, second_column = st.columns(2)
    with first_column:
        name = st.text_input("Nom du tournoi", key="config_name")
        tournament_date = st.date_input("Date", key="config_date")
    with second_column:
        if mode == "badminton":
            rounds_mode = st.radio(
                "Nombre de manches",
                options=[MINIMAL_DURATION, MAXIMUM_PLAY_TIME, "personnalise"],
                format_func=_badminton_round_strategy_label,
                horizontal=True,
                key="config_badminton_rounds_mode",
            )
        else:
            rounds_mode = st.radio(
                "Nombre de manches",
                options=["auto", "personnalise"],
                format_func=lambda value: (
                    "Automatique" if value == "auto" else "Personnalisé"
                ),
                horizontal=True,
                key="config_rounds_mode",
            )
        custom_rounds = st.number_input(
            "Manches",
            min_value=1,
            step=1,
            disabled=rounds_mode != "personnalise",
            key="config_rounds",
        )

    players_text = st.text_area(
        "Joueurs, un par ligne",
        height=220,
        key="config_players",
    )
    if mode == "jeux_insolites":
        selected_games, custom_games = _render_unusual_games_configuration(st)
        games_text = ""
        courts = None
    else:
        games_text = ""
        selected_games = []
        custom_games = []
        courts = st.number_input(
            "Nombre de terrains",
            min_value=1,
            step=1,
            key="config_courts",
        )

    rounds = "auto" if rounds_mode != "personnalise" else int(custom_rounds)
    badminton_strategy = rounds_mode if mode == "badminton" and rounds_mode != "personnalise" else None
    configuration_arguments = {
        "mode": mode,
        "name": name,
        "tournament_date": tournament_date.isoformat(),
        "rounds": rounds,
        "players_text": players_text,
        "games_text": games_text,
        "selected_games": selected_games,
        "custom_games": custom_games,
        "courts": int(courts) if courts is not None else None,
        "absences": _render_absences_configuration(
            st,
            players_text,
            rounds,
            mode,
            int(courts) if courts is not None else None,
            badminton_strategy,
        ),
        "badminton_round_strategy": badminton_strategy,
    }

    if mode == "badminton":
        _render_badminton_plan_preview(
            st,
            players_text,
            int(courts) if courts is not None else None,
            rounds,
            badminton_strategy,
        )

    try:
        yaml_configuration = build_streamlit_config(**configuration_arguments)
    except Exception:
        yaml_configuration = None

    action_column, yaml_column = st.columns(2)
    with action_column:
        if st.button("Générer", type="primary", use_container_width=True):
            try:
                configuration = build_streamlit_config(**configuration_arguments)
                with st.spinner("Génération du tournoi..."):
                    tournament = generate_from_streamlit_config(configuration)
                _store_new_tournament(st, tournament, configuration)
                st.rerun()
            except Exception as error:
                st.error(str(error))
    with yaml_column:
        if yaml_configuration is not None:
            st.download_button(
                "Exporter cette configuration YAML",
                data=configuration_to_yaml(yaml_configuration),
                file_name="config_tournoi.yaml",
                mime="application/x-yaml",
                use_container_width=True,
            )


def _store_new_tournament(st, tournament, configuration) -> None:
    st.session_state.tournament = tournament
    st.session_state.app_configuration = configuration
    st.session_state.tournament_state = TournamentState()
    st.session_state.played_rounds = []
    st.session_state.results = {}
    st.session_state.ranking = (
        ranking_rows(tournament, 0)
        if tournament.mode == "badminton"
        else unusual_games_ranking_rows(tournament, 0)
    )
    st.session_state.pop("interactive_export", None)
    st.session_state.pop("generated_tournament", None)

    if tournament.mode == "jeux_insolites":
        st.session_state.current_unusual_round = 0


def _render_badminton_app(st, tournament, configuration) -> None:
    st.header("Tournoi badminton")
    played_round_count = len(st.session_state.played_rounds)
    has_pending_round = played_round_count < len(tournament.rounds)

    if has_pending_round:
        current_round = tournament.rounds[played_round_count]
        _render_current_round(st, current_round, played_round_count)
    else:
        st.success(f"Manche {played_round_count} validée.")
        round_limit_reached = (
            configuration.round_count is not None
            and played_round_count >= configuration.round_count
        )
        if st.button(
            "Générer la manche suivante",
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
                st.rerun()
            except Exception as error:
                st.error(str(error))
        if round_limit_reached:
            st.info("Le nombre de manches prévu est atteint.")

    st.subheader("Classement")
    _render_badminton_tiebreakers(st)
    st.dataframe(
        st.session_state.ranking,
        hide_index=True,
        use_container_width=True,
    )

    export_disabled = not st.session_state.played_rounds
    if st.button(
        "Exporter Excel",
        disabled=export_disabled,
        use_container_width=True,
    ):
        try:
            export_directory = Path(tempfile.mkdtemp(prefix="tournoi-export-"))
            output_path = export_directory / streamlit_output_filename(configuration)
            export_played_tournament(
                tournament,
                played_round_count,
                output_path,
            )
            _store_generated_file(st, output_path, key="interactive_export")
            st.success(f"Fichier créé : {output_path}")
        except Exception as error:
            st.error(str(error))

    _render_download(
        st,
        "interactive_export",
        "Télécharger le fichier Excel",
    )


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
    st.dataframe(
        st.session_state.ranking,
        hide_index=True,
        use_container_width=True,
    )

    if st.button("Exporter Excel", use_container_width=True):
        try:
            export_directory = Path(tempfile.mkdtemp(prefix="tournoi-export-"))
            output_path = export_directory / streamlit_output_filename(
                st.session_state.app_configuration
            )
            export_unusual_games_tournament(tournament, output_path)
            _store_generated_file(st, output_path)
            st.success(f"Fichier créé : {output_path}")
        except Exception as error:
            st.error(str(error))

    _render_download(
        st,
        "generated_tournament",
        "Télécharger le fichier Excel",
    )


def _render_unusual_games_resume(st, tournament) -> None:
    with st.expander("Reprendre depuis un fichier Excel", expanded=False):
        uploaded_file = st.file_uploader(
            "Fichier Excel commencé",
            type=["xlsx"],
            key="unusual_resume_file",
        )
        if st.button(
            "Reprendre ce tournoi",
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
    for match in rnd.matches:
        winner = "Équipe A" if match.winner == 1 else "Équipe B"
        with st.container(border=True):
            st.markdown(f"**{match.game}**")
            st.write(f"Équipe A : {match.team1}")
            st.write(f"Équipe B : {match.team2}")
            st.success(f"{winner} gagne")
    _render_round_inactive_players(st, rnd)


def _render_unusual_current_round(st, current_round, played_round_count: int) -> None:
    st.subheader(f"Manche {current_round.number}")
    _render_round_availability(st, current_round, None)
    winners = []

    for match_index, match in enumerate(current_round.matches, start=1):
        with st.container(border=True):
            st.markdown(f"**{match.game}**")
            st.write(f"Équipe A : {match.team1}")
            st.write(f"Équipe B : {match.team2}")
            winner = st.radio(
                "Résultat",
                options=[1, 2],
                format_func=lambda value: (
                    "Équipe A gagne" if value == 1 else "Équipe B gagne"
                ),
                index=None,
                horizontal=True,
                key=f"unusual_winner_{current_round.number}_{match_index}",
            )
            winners.append(winner)

    _render_round_inactive_players(st, current_round)

    if st.button("Valider la manche", type="primary", use_container_width=True):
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
            st.rerun()
        except Exception as error:
            st.error(str(error))


def _render_unusual_games_configuration(st) -> tuple[list[str], list[dict]]:
    st.subheader("Jeux")
    selected_games = st.multiselect(
        "Jeux du catalogue",
        options=catalog_game_names(),
        default=st.session_state.config_selected_games,
        help="Les jeux sont utilisés dans cet ordre de priorité.",
        key="config_selected_games",
    )

    if selected_games:
        st.caption("Ordre actuel : " + " → ".join(selected_games))

    custom_count = st.number_input(
        "Nombre de jeux personnalisés",
        min_value=0,
        step=1,
        key="config_custom_game_count",
    )
    custom_games = []
    for index in range(int(custom_count)):
        with st.container(border=True):
            st.markdown(f"**Jeu personnalisé {index + 1}**")
            name = st.text_input("Nom", key=f"custom_game_name_{index}")
            short_rule = st.text_area(
                "Règle courte",
                height=90,
                key=f"custom_game_rule_{index}",
            )
            first_column, second_column = st.columns(2)
            with first_column:
                distance = st.text_input("Distance", key=f"custom_game_distance_{index}")
            with second_column:
                victory_condition = st.text_input(
                    "Condition de victoire",
                    key=f"custom_game_victory_{index}",
                )
            custom_games.append(
                {
                    "nom": name,
                    "regle": short_rule,
                    "distance": distance,
                    "condition_victoire": victory_condition,
                }
            )

    return selected_games, custom_games


def _render_absences_configuration(
    st,
    players_text: str,
    rounds: str | int | None,
    mode: str,
    courts: int | None,
    badminton_strategy: str | None,
) -> list[dict]:
    st.subheader("Absences")
    player_names = [line.strip() for line in players_text.splitlines() if line.strip()]
    if not player_names:
        st.caption("Renseignez les joueurs avant d'ajouter des absences.")
        return []

    absence_count = st.number_input(
        "Nombre de contraintes d'absence",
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
        columns = st.columns([1, 2])
        with columns[0]:
            player = st.selectbox(
                "Joueur absent",
                options=player_names,
                key=f"absence_player_{index}",
            )
        with columns[1]:
            absence_rounds = st.multiselect(
                "Manches",
                options=round_options,
                key=f"absence_rounds_{index}",
            )
        absences.append({"joueur": player, "manches": absence_rounds})

    return absences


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
) -> None:
    player_count = len([line for line in players_text.splitlines() if line.strip()])
    if player_count < 4 or courts is None:
        return

    try:
        if isinstance(rounds, int):
            plan = manual_badminton_round_plan(player_count, courts, rounds)
        elif badminton_strategy is not None:
            plan = badminton_round_plan(player_count, courts, badminton_strategy)
        else:
            return
    except ValueError as error:
        st.warning(str(error))
        return

    st.caption("Prévision badminton")
    columns = st.columns(5)
    values = [
        ("Manches", plan.round_count),
        ("Matchs / joueur", plan.matches_per_player),
        ("Repos / joueur", plan.rests_per_player),
        ("Matchs totaux", plan.total_matches),
        ("Terrains inutilisés", plan.unused_court_slots),
    ]
    for column, (label, value) in zip(columns, values):
        column.metric(label, value)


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
2. Difficulté du parcours : somme des points des adversaires rencontrés ; une valeur élevée signifie que le joueur a affronté des adversaires performants.
3. Force des partenaires : somme des points des partenaires rencontrés ; à résultats égaux, une valeur plus faible signifie que la performance a été obtenue avec des partenaires globalement moins bien classés.
4. Défaites
5. Ordre alphabétique
"""
        )


def _render_current_round(st, current_round, played_round_count: int) -> None:
    st.subheader(f"Manche {current_round.number}")
    _render_round_availability(
        st,
        current_round,
        st.session_state.tournament.courts,
    )
    winners = []

    for match_index, match in enumerate(current_round.matches, start=1):
        with st.container(border=True):
            st.markdown(f"**Terrain {match.court or match_index}**")
            st.write(f"Équipe A : {match.team1}")
            st.write(f"Équipe B : {match.team2}")
            winner = st.radio(
                "Résultat",
                options=[1, 2],
                format_func=lambda value: (
                    "Équipe A gagne" if value == 1 else "Équipe B gagne"
                ),
                index=None,
                horizontal=True,
                key=f"winner_{current_round.number}_{match_index}",
            )
            winners.append(winner)

    _render_round_inactive_players(st, current_round)

    if st.button(
        "Valider la manche",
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
            st.rerun()
        except Exception as error:
            st.error(str(error))


def _render_round_availability(st, rnd, available_courts: int | None) -> None:
    if available_courts is None:
        st.caption(f"Terrains utilisés : {len(rnd.matches)}")
    else:
        st.caption(f"Terrains utilisés : {len(rnd.matches)} / {available_courts}")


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


def _initialize_configuration_session(session_state) -> None:
    defaults = {
        "app_configuration": None,
        "config_mode": TOURNAMENT_MODE,
        "config_name": TOURNAMENT_NAME,
        "config_date": date.fromisoformat(TOURNAMENT_DATE),
        "config_rounds_mode": (
            "auto" if TOURNAMENT_ROUNDS is None else "personnalise"
        ),
        "config_badminton_rounds_mode": (
            MAXIMUM_PLAY_TIME if TOURNAMENT_ROUNDS is None else "personnalise"
        ),
        "config_rounds": TOURNAMENT_ROUNDS or 1,
        "config_players": "\n".join(PLAYERS),
        "config_games": "\n".join(GAMES),
        "config_selected_games": GAMES or catalog_game_names(),
        "config_custom_game_count": 0,
        "config_absence_count": len(ABSENCES),
        "config_courts": TOURNAMENT_COURTS or 1,
    }
    for key, value in defaults.items():
        if key not in session_state:
            session_state[key] = value
    for index, absence in enumerate(ABSENCES):
        player_key = f"absence_player_{index}"
        rounds_key = f"absence_rounds_{index}"
        if player_key not in session_state:
            session_state[player_key] = absence.get("joueur", "")
        if rounds_key not in session_state:
            session_state[rounds_key] = absence.get("manches", [])


def _badminton_round_strategy_label(value: str) -> str:
    labels = {
        MINIMAL_DURATION: "Durée minimale",
        MAXIMUM_PLAY_TIME: "Temps de jeu maximal",
        "personnalise": "Personnalisé",
    }
    return labels[value]


def _apply_global_style(st) -> None:
    st.markdown(
        """
<style>
    .block-container {
        max-width: 1180px;
        padding-left: clamp(1rem, 4vw, 3rem);
        padding-right: clamp(1rem, 4vw, 3rem);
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
    div[data-testid="stMetric"] {
        min-width: 120px;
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


def _error_message(output: str, fallback: str) -> str:
    message = output.strip()
    return message if message else fallback


if __name__ == "__main__":
    render_app()
