from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from streamlit_config import configuration_to_yaml
from tests.e2e.excel_assertions import assert_excel_matches_tournament


def _add_catalog_game(app: AppTest, name: str) -> AppTest:
    app.selectbox("config_catalog_game_to_add").set_value(name)
    return app.button("add_catalog_game").click().run()


def _validate_current_round(app: AppTest, winner: int) -> AppTest:
    tournament = app.session_state.tournament
    index = len(app.session_state.played_rounds)
    rnd = tournament.rounds[index]
    for match_index in range(1, len(rnd.matches) + 1):
        app.radio(f"unusual_winner_{rnd.number}_{match_index}").set_value(winner)
    return app.button("validate_unusual_round").click().run(timeout=60)


@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.slow
def test_unusual_games_results_save_resume_and_excel(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    # Start from an empty choice even when config_tournoi.yaml contains games.
    app.session_state["config_ordered_games"] = []
    app.selectbox("config_mode").set_value("jeux_insolites").run()
    assert not list(app.exception), "Le mode HTML ne doit pas construire streamlit-sortables."
    app.text_input("config_name").set_value("Recette jeux insolites")
    app.radio("config_rounds_mode").set_value("personnalise").run()
    app.number_input("config_rounds").set_value(3)
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 10)))
    app.run()
    assert not list(app.exception)

    app = _add_catalog_game(app, "Cornhole")
    app = _add_catalog_game(app, "Kubb")
    app.text_input("new_custom_game_icon").set_value("🟣")
    app.text_input("new_custom_game_name").set_value("Balle cible")
    app.text_area("new_custom_game_rule").set_value("Toucher la cible violette.")
    app.text_area("new_custom_game_flow").set_value("Une balle par équipe.")
    app.text_input("new_custom_game_distance").set_value("5 mètres")
    app.text_input("new_custom_game_victory").set_value("Premier à 5")
    app.run()
    app.button("add_custom_game").click().run()

    custom_id = next(
        game["id"] for game in app.session_state.config_ordered_games
        if game["nom"] == "Balle cible"
    )
    app.button(f"move_up_{custom_id}").click().run()
    assert [game["nom"] for game in app.session_state.config_ordered_games] == [
        "Cornhole", "Balle cible", "Kubb"
    ]

    app.number_input("config_absence_count").set_value(1).run()
    app.selectbox("absence_player_0").set_value("Joueur 9")
    app.multiselect("absence_rounds_0").set_value([2])
    app.run()
    assert not app.button("launch_tournament").disabled
    app.button("launch_tournament").click().run(timeout=60)

    tournament = app.session_state.tournament
    configuration = app.session_state.app_configuration
    assert tournament.game_order == ["Cornhole", "Balle cible", "Kubb"]
    assert configuration.game_match_counts
    assert tournament.absences == [{"joueur": "Joueur 9", "manches": [2]}]
    parsed_yaml = yaml.safe_load(configuration_to_yaml(configuration))
    assert [entry if isinstance(entry, str) else entry["nom"] for entry in parsed_yaml["jeux"]] == tournament.game_order
    assert "Toucher la cible violette" in str(parsed_yaml["jeux"])

    app = _validate_current_round(app, 1)
    app = _validate_current_round(app, 2)
    assert len(app.session_state.played_rounds) == 2
    assert any(player.name == "Joueur 9" for player in tournament.rounds[1].absent_players)
    assert any("ranking-table" in markdown.value for markdown in app.markdown)

    saved_tournament = tournament
    saved_ranking = list(app.session_state.ranking)
    saved_results = dict(app.session_state.results)
    saved_configuration = configuration
    saved_current_round = app.session_state.current_unusual_round
    state_files = list((tmp_path / "state").glob("*.json"))
    assert len(state_files) == 1

    resumed = AppTest.from_file(str(app_path), default_timeout=60).run()
    resumed.button("resume_local_state").click().run(timeout=60)
    assert resumed.session_state.app_configuration == saved_configuration
    assert resumed.session_state.tournament == saved_tournament
    assert list(resumed.session_state.ranking) == saved_ranking
    assert dict(resumed.session_state.results) == saved_results
    assert resumed.session_state.current_unusual_round == saved_current_round
    assert len(resumed.session_state.played_rounds) == 2
    resumed.selectbox("unusual_round_selector").set_value("Manche 1 validée")
    resumed.run()
    assert any("Manche 1 validée" == header.value for header in resumed.subheader)

    resumed.button("export_unusual_excel").click().run(timeout=60)
    exported = resumed.session_state.generated_tournament
    workbook_path = tmp_path / exported["name"]
    workbook_path.write_bytes(exported["data"])
    assert_excel_matches_tournament(
        workbook_path,
        resumed.session_state.tournament,
        list(resumed.session_state.ranking),
        resumed.session_state.app_configuration,
    )


@pytest.mark.ui
@pytest.mark.e2e
def test_unusual_games_pause_replans_the_remaining_rounds(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.session_state["config_ordered_games"] = []
    app.selectbox("config_mode").set_value("jeux_insolites").run()
    app.radio("config_rounds_mode").set_value("personnalise").run()
    app.number_input("config_rounds").set_value(3)
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 9)))
    app.run()
    app = _add_catalog_game(app, "Cornhole")
    app = _add_catalog_game(app, "Kubb")
    app = app.button("launch_tournament").click().run(timeout=60)
    assert not list(app.exception)
    app = _validate_current_round(app, 1)

    app.multiselect("unusual_paused_1").set_value(["Joueur 2", "Joueur 5"]).run()
    app = app.button("unusual_apply_pauses").click().run(timeout=60)
    assert not list(app.exception)

    tournament = app.session_state.tournament
    for rnd in tournament.rounds[1:]:
        assert {p.name for p in rnd.absent_players} == {"Joueur 2", "Joueur 5"}
        assert len(rnd.matches) == 1  # 6 présents : 1 match, 2 au repos
    app = _validate_current_round(app, 2)
    assert not list(app.exception)
    assert len(app.session_state.played_rounds) == 2


@pytest.mark.ui
@pytest.mark.e2e
def test_unusual_games_continuous_rotation_sends_players_to_free_workshops(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.session_state["config_ordered_games"] = []
    app.selectbox("config_mode").set_value("jeux_insolites").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 15)))
    app.run()
    app = _add_catalog_game(app, "Cornhole")
    app = _add_catalog_game(app, "Kubb")
    app = _add_catalog_game(app, "Mölkky")
    assert not list(app.exception)
    app = app.button("launch_tournament").click().run(timeout=60)
    assert not list(app.exception)

    tournament = app.session_state.tournament
    assert tournament.mode == "jeux_insolites" and tournament.courts == 3
    assert [rnd.matches[0].game for rnd in tournament.rounds] == ["Cornhole", "Kubb", "Mölkky"]

    kubb = next(rnd for rnd in tournament.rounds if rnd.matches[0].game == "Kubb")
    app.radio(f"continuous_winner_{kubb.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{kubb.number}").click().run(timeout=60)
    assert not list(app.exception)
    new_match = tournament.rounds[-1].matches[0]
    assert new_match.game == "Kubb" and new_match.winner is None
    assert any("Kubb (atelier 2) : appelez" in element.value for element in app.success)
    assert sum(row["Victoires"] for row in app.session_state.ranking) == 2
    # Chaque atelier en cours rappelle sa règle.
    assert len([m for m in app.markdown if "Objectif :" in m.value]) == 3
