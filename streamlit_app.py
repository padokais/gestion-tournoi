from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile

from config import TOURNAMENT_MODE
from main import main as generate_tournament
from tournament import command_continue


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
        page_title="Tournoi de jeux insolites",
        layout="centered",
    )
    st.title("Tournoi de jeux insolites")
    st.write(
        "Générez un tournoi 2 contre 2 ou poursuivez un tournoi commencé "
        "à partir de son fichier Excel."
    )
    st.caption(f"Mode détecté : `{TOURNAMENT_MODE}`")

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
