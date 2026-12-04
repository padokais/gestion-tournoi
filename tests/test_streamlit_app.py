import streamlit_app
from badminton_rounds import MINIMAL_DURATION, badminton_round_plan
from streamlit_config import build_streamlit_config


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

    summary = streamlit_app._badminton_plan_summary(plan)
    assert summary["Manches"] == 3
    assert summary["Matchs / joueur"] == 2
    assert summary["Repos / joueur"] == 1
    assert summary["Matchs totaux"] == 11
    assert summary["Terrains inutilisés"] == 4
    assert "Équilibre repos" in summary


def test_user_labels_and_steps_do_not_expose_internal_mode_names():
    assert streamlit_app.mode_label("jeux_insolites") == "Jeux insolites"
    assert streamlit_app.mode_label("badminton") == "Badminton"
    visible_text = " ".join(streamlit_app.USER_MODE_LABELS.values())

    assert "jeux_insolites" not in visible_text
    assert "badminton" not in visible_text
    assert streamlit_app.CONFIGURATION_STEPS == [
        "1. Choisir le type de tournoi",
        "2. Renseigner les informations générales",
        "3. Ajouter les joueurs",
        "4. Choisir les jeux ou les terrains",
        "5. Indiquer les absences",
        "6. Vérifier le résumé",
        "7. Lancer le tournoi",
    ]


def test_player_list_validation_counts_players_and_reports_duplicates():
    validation = streamlit_app.player_list_validation("Claire\nAlice\n\nClaire")

    assert validation["count"] == 3
    assert validation["empty_line_count"] == 1
    assert validation["duplicates"] == ["Claire"]
    assert not validation["is_valid"]
    assert any("Doublons" in message for message in validation["messages"])


def test_configuration_summary_reports_invalid_configuration():
    arguments = {
        "mode": "jeux_insolites",
        "name": "Tournoi",
        "tournament_date": "2026-08-15",
        "rounds": "auto",
        "players_text": "Alice\nBob",
        "absences": [],
    }

    summary = streamlit_app.configuration_summary(
        arguments,
        None,
        "Ajoutez davantage de joueurs.",
    )

    assert not summary["is_valid"]
    assert summary["error"] == "Ajoutez davantage de joueurs."
    assert summary["common"]["Mode"] == "Jeux insolites"
    assert summary["common"]["Joueurs"] == 2


def test_configuration_summary_for_unusual_games_uses_user_labels():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi",
        tournament_date="2026-08-15",
        rounds=2,
        players_text="\n".join(f"Joueur {index}" for index in range(8)),
        selected_games=["Cornhole", "Kubb"],
    )
    summary = streamlit_app.configuration_summary(
        {
            "mode": "jeux_insolites",
            "name": "Tournoi",
            "tournament_date": "2026-08-15",
            "rounds": 2,
            "players_text": "\n".join(f"Joueur {index}" for index in range(8)),
            "absences": [{"joueur": "Joueur 1", "manches": [1]}],
        },
        configuration,
        None,
    )

    assert summary["is_valid"]
    assert summary["common"]["Mode"] == "Jeux insolites"
    assert summary["details"]["Jeux"] == 2
    assert summary["details"]["Matchs estimés"] == 4


def test_game_card_data_marks_selected_game_and_keeps_details_accessible():
    card = streamlit_app.game_card_data("Cornhole", {"Cornhole"})

    assert card["selected"]
    assert card["icon"]
    assert card["name"] == "Cornhole"
    assert "Objectif :" in card["details"]
    assert "Distance :" in card["details"]


def test_remove_absence_constraint_shifts_following_values():
    session_state = {
        "config_absence_count": 3,
        "absence_player_0": "Alice",
        "absence_rounds_0": [1],
        "absence_player_1": "Bob",
        "absence_rounds_1": [2],
        "absence_player_2": "Claire",
        "absence_rounds_2": [3],
    }

    streamlit_app.remove_absence_constraint(session_state, 1, 3)

    assert session_state["config_absence_count"] == 2
    assert session_state["absence_player_1"] == "Claire"
    assert session_state["absence_rounds_1"] == [3]
    assert "absence_player_2" not in session_state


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


def test_html_backend_skips_sortable_component(monkeypatch):
    messages = []
    games = [
        {"id": "catalog:one", "nom": "Un"},
        {"id": "catalog:two", "nom": "Deux"},
    ]
    monkeypatch.setattr(streamlit_app, "table_backend", lambda: "html")

    class FakeStreamlit:
        def info(self, message):
            messages.append(message)

    assert streamlit_app._render_sortable_games(FakeStreamlit(), games) == games
    assert messages == ["Glisser-déposer indisponible : utilisez Monter / Descendre."]


def test_bundle_lists_default_config_then_yaml_next_to_executable(monkeypatch, tmp_path):
    import config
    from app_paths import application_paths

    bundle = tmp_path / "TournoiJeuxInsolites"
    bundle.mkdir()
    (bundle / "config_tournoi_13_12_26.yaml").write_text("tournoi: {}\n", encoding="utf-8")
    (bundle / "config_tournoi.example.yaml").write_text("tournoi: {}\n", encoding="utf-8")
    paths = application_paths(tmp_path / "data")
    paths.data.mkdir()
    paths.config.write_text("tournoi: {}\n", encoding="utf-8")
    monkeypatch.setattr(config, "PROJECT_ROOT", bundle)
    monkeypatch.setattr(config, "APP_PATHS", paths)
    monkeypatch.setattr(config, "CONFIG_FILE", paths.config)

    assert [path.name for path in streamlit_app._yaml_files()] == [
        "config_tournoi.yaml",
        "config_tournoi_13_12_26.yaml",
    ]
