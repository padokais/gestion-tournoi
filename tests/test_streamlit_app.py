import streamlit_app


def test_streamlit_module_exposes_main_functions():
    assert callable(streamlit_app.render_app)
    assert callable(streamlit_app.generate_tournament_file)
    assert callable(streamlit_app.continue_tournament_file)


def test_badminton_session_contains_interactive_state():
    session_state = {}

    streamlit_app._initialize_badminton_session(session_state)

    assert session_state["tournament"] is None
    assert session_state["played_rounds"] == []
    assert session_state["results"] == {}
    assert session_state["ranking"] == []
    assert session_state["current_unusual_round"] == 0
    assert not session_state["tournament_state"].played_rounds


def test_generate_tournament_file_returns_generated_path(monkeypatch, tmp_path):
    output_path = tmp_path / "tournoi.xlsx"
    output_path.write_bytes(b"excel")
    monkeypatch.setattr(
        streamlit_app,
        "generate_tournament",
        lambda: output_path,
    )

    assert streamlit_app.generate_tournament_file() == output_path


def test_continue_tournament_file_reuses_cli_command(monkeypatch, tmp_path):
    source_path = tmp_path / "tournoi.xlsx"
    source_path.write_bytes(b"excel")
    expected_path = tmp_path / "tournoi_continue.xlsx"

    def fake_continue(args):
        assert args.file == source_path
        expected_path.write_bytes(b"continued")
        return 0

    monkeypatch.setattr(streamlit_app, "command_continue", fake_continue)

    assert streamlit_app.continue_tournament_file(source_path) == expected_path


def test_save_uploaded_excel_uses_safe_filename():
    upload_path = streamlit_app.save_uploaded_excel(
        "../tournoi.xlsx",
        b"excel",
    )

    assert upload_path.name == "tournoi.xlsx"
    assert upload_path.read_bytes() == b"excel"
