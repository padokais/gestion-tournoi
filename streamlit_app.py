from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile

from badminton_workflow import (
    create_badminton_tournament,
    export_played_tournament,
    generate_next_round,
    ranking_rows,
    validate_current_round,
)
from config import (
    ABSENCES,
    GAME_MATCH_COUNTS,
    GAMES,
    PLAYERS,
    TOURNAMENT_COURTS,
    TOURNAMENT_DATE,
    TOURNAMENT_MODE,
    TOURNAMENT_NAME,
    TOURNAMENT_OUTPUT,
    TOURNAMENT_ROUNDS,
)
from dynamic_tournament import TournamentState
from main import main as generate_tournament
from tournament import command_continue
from validation_config import validate_configuration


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

    st.set_page_config(
        page_title=TOURNAMENT_NAME,
        layout="wide",
    )
    st.title(TOURNAMENT_NAME)
    st.write("Gestion locale d’un tournoi 2 contre 2.")
    st.caption(f"Mode détecté : `{TOURNAMENT_MODE}`")
    _render_configuration(st)

    if TOURNAMENT_MODE == "badminton":
        _render_badminton_app(st)
    else:
        _render_file_workflows(st)


def _render_configuration(st) -> None:
    rounds_label = TOURNAMENT_ROUNDS if TOURNAMENT_ROUNDS is not None else "auto"
    configuration = {
        "Nom": TOURNAMENT_NAME,
        "Date": TOURNAMENT_DATE,
        "Mode": TOURNAMENT_MODE,
        "Joueurs": len(PLAYERS),
        "Terrains": TOURNAMENT_COURTS or "non applicable",
        "Manches prévues": rounds_label,
    }
    st.subheader("Configuration")
    st.dataframe(
        [{"Paramètre": label, "Valeur": value} for label, value in configuration.items()],
        hide_index=True,
        use_container_width=True,
    )
    with st.expander("Liste des joueurs"):
        st.write(", ".join(PLAYERS))


def _render_badminton_app(st) -> None:
    _initialize_badminton_session(st.session_state)

    if st.session_state.tournament is None:
        if st.button(
            "Générer la première manche",
            type="primary",
            use_container_width=True,
        ):
            try:
                validate_configuration(
                    players=PLAYERS,
                    games=GAMES,
                    game_match_counts=GAME_MATCH_COUNTS,
                    tournament_name=TOURNAMENT_NAME,
                    tournament_date=TOURNAMENT_DATE,
                    tournament_mode=TOURNAMENT_MODE,
                    tournament_courts=TOURNAMENT_COURTS,
                    tournament_rounds=TOURNAMENT_ROUNDS,
                    absences=ABSENCES,
                )
                tournament = create_badminton_tournament(
                    PLAYERS,
                    TOURNAMENT_COURTS,
                    ABSENCES,
                )
                st.session_state.tournament = tournament
                st.session_state.tournament_state = TournamentState()
                st.session_state.played_rounds = []
                st.session_state.results = {}
                st.session_state.ranking = ranking_rows(tournament, 0)
                st.rerun()
            except Exception as error:
                st.error(str(error))
        return

    tournament = st.session_state.tournament
    played_round_count = len(st.session_state.played_rounds)
    has_pending_round = played_round_count < len(tournament.rounds)

    if has_pending_round:
        current_round = tournament.rounds[played_round_count]
        _render_current_round(st, current_round, played_round_count)
    else:
        st.success(f"Manche {played_round_count} validée.")
        round_limit_reached = (
            TOURNAMENT_ROUNDS is not None
            and played_round_count >= TOURNAMENT_ROUNDS
        )
        if st.button(
            "Générer la manche suivante",
            type="primary",
            disabled=round_limit_reached,
            use_container_width=True,
        ):
            try:
                generate_next_round(tournament, played_round_count)
                st.rerun()
            except Exception as error:
                st.error(str(error))
        if round_limit_reached:
            st.info("Le nombre de manches prévu est atteint.")

    st.subheader("Classement")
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
            output_path = export_directory / (
                f"{TOURNAMENT_OUTPUT.stem}_streamlit.xlsx"
            )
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


def _render_current_round(st, current_round, played_round_count: int) -> None:
    st.subheader(f"Manche {current_round.number}")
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

    if current_round.resting_players:
        st.caption(
            "Au repos : "
            + ", ".join(player.name for player in current_round.resting_players)
        )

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


def _initialize_badminton_session(session_state) -> None:
    defaults = {
        "tournament": None,
        "tournament_state": TournamentState(),
        "played_rounds": [],
        "results": {},
        "ranking": [],
    }
    for key, value in defaults.items():
        if key not in session_state:
            session_state[key] = value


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
