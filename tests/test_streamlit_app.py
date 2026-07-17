import streamlit_app
from badminton_rounds import MINIMAL_DURATION, badminton_round_plan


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


def test_badminton_strategy_labels_and_help_are_explicit():
    assert streamlit_app._badminton_round_strategy_label(MINIMAL_DURATION) == (
        "Format le plus court"
    )
    assert streamlit_app._badminton_round_strategy_label("temps_de_jeu_maximal") == (
        "Utilisation maximale des terrains"
    )

    help_text = streamlit_app._badminton_round_strategy_help()

    assert "Cherche le plus petit nombre de manches" in help_text
    assert "Utilise autant que possible tous les terrains" in help_text


def test_badminton_plan_summary_contains_calculated_values():
    plan = badminton_round_plan(22, 5, MINIMAL_DURATION)

    assert streamlit_app._badminton_plan_summary(plan) == {
        "Manches": 3,
        "Matchs / joueur": 2,
        "Repos / joueur": 1,
        "Matchs totaux": 11,
        "Terrains inutilisés": 4,
    }


def test_ordered_game_helpers_add_reorder_and_remove_custom_game():
    games = [
        {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        {"id": "custom:1", "type": "custom", "nom": "Spikeball"},
        {"id": "catalog:Kubb", "type": "catalog", "nom": "Kubb"},
    ]

    reordered = streamlit_app.apply_ordered_game_ids(
        games,
        ["catalog:Kubb", "custom:1", "catalog:Cornhole"],
    )

    assert [game["nom"] for game in reordered] == ["Kubb", "Spikeball", "Cornhole"]
    assert [game["nom"] for game in streamlit_app.move_ordered_game(reordered, "custom:1", -1)] == [
        "Spikeball",
        "Kubb",
        "Cornhole",
    ]
    assert streamlit_app.remove_ordered_game(reordered, "custom:1") == [
        {"id": "catalog:Kubb", "type": "catalog", "nom": "Kubb"},
        {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
    ]


def test_sortable_games_use_stable_ids_and_keep_component_order():
    games = [
        {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        {"id": "catalog:Mölkky", "type": "catalog", "nom": "Mölkky"},
        {"id": "custom:1", "type": "custom", "nom": "Spikeball"},
    ]
    sortable_items = streamlit_app.sortable_game_items(games)

    assert sortable_items == ["1. 🟦 Cornhole", "2. 🎳 Mölkky", "3. Spikeball"]
    assert not any("catalog:" in item or "custom:" in item for item in sortable_items)

    reordered, warning = streamlit_app.reordered_games_from_sortable_return(
        games,
        [sortable_items[1], sortable_items[2], sortable_items[0]],
    )

    assert warning is None
    assert [game["id"] for game in reordered] == [
        "catalog:Mölkky",
        "custom:1",
        "catalog:Cornhole",
    ]


def test_sortable_games_accept_prefixed_display_labels_when_unambiguous():
    games = [
        {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        {"id": "catalog:Mölkky", "type": "catalog", "nom": "Mölkky"},
        {"id": "custom:1", "type": "custom", "nom": "Spikeball"},
    ]

    reordered, warning = streamlit_app.reordered_games_from_sortable_return(
        games,
        ["2. Mölkky", "3. Spikeball", "1. Cornhole"],
    )

    assert warning is None
    assert [game["id"] for game in reordered] == [
        "catalog:Mölkky",
        "custom:1",
        "catalog:Cornhole",
    ]


def test_sortable_games_keep_previous_order_for_unknown_label_without_keyerror():
    games = [
        {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        {"id": "catalog:Mölkky", "type": "catalog", "nom": "Mölkky"},
    ]

    reordered, warning = streamlit_app.reordered_games_from_sortable_return(
        games,
        ["2. Palet", "1. Cornhole"],
    )

    assert reordered == games
    assert "valeur inattendue" in warning


def test_sortable_games_keep_previous_order_for_ambiguous_display_label():
    games = [
        {"id": "custom:1", "type": "custom", "nom": "Palet"},
        {"id": "custom:2", "type": "custom", "nom": "Palet"},
    ]

    reordered, warning = streamlit_app.reordered_games_from_sortable_return(
        games,
        ["2. Palet", "1. Palet"],
    )

    assert reordered == games
    assert "valeur inattendue" in warning


def test_sortable_games_keep_labels_clean_for_duplicate_names():
    games = [
        {"id": "custom:1", "type": "custom", "nom": "Palet", "icone": "⚪"},
        {"id": "custom:2", "type": "custom", "nom": "Palet", "icone": "⚪"},
    ]

    assert streamlit_app.sortable_game_items(games) == [
        "1. ⚪ Palet (1)",
        "2. ⚪ Palet (2)",
    ]


def test_streamlit_ranking_style_highlights_podium_and_last_rows():
    rows = [
        {"Rang": 1, "Joueur": "Alice"},
        {"Rang": 2, "Joueur": "Bob"},
        {"Rang": 3, "Joueur": "Claire"},
        {"Rang": 4, "Joueur": "David"},
    ]

    styles = [
        streamlit_app._ranking_row_style(row, len(rows))[0]
        for row in rows
    ]

    assert styles == [
        streamlit_app.RANKING_ROW_COLORS["gold"],
        streamlit_app.RANKING_ROW_COLORS["silver"],
        streamlit_app.RANKING_ROW_COLORS["bronze"],
        streamlit_app.RANKING_ROW_COLORS["last"],
    ]
