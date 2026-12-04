from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from badminton_workflow import played_tournament
from tests.e2e.excel_assertions import assert_excel_matches_tournament


PLAYERS = [f"Joueur {index}" for index in range(1, 13)]


def _configured_badminton_app(monkeypatch, tmp_path) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.text_input("config_name").set_value("Recette badminton")
    app.date_input("config_date").set_value(date(2026, 8, 15))
    app.radio("config_badminton_rounds_mode").set_value("personnalise")
    app.number_input("config_rounds").set_value(4)
    app.text_area("config_players").set_value("\n".join(PLAYERS))
    app.number_input("config_courts").set_value(3)
    app.run()
    assert not app.button("launch_tournament").disabled
    return app.button("launch_tournament").click().run(timeout=60)


def _win_and_validate_current_round(app: AppTest, winner: int = 1) -> AppTest:
    current_round = app.session_state.tournament.rounds[len(app.session_state.played_rounds)]
    for match_index in range(1, len(current_round.matches) + 1):
        app.radio(f"winner_{current_round.number}_{match_index}").set_value(winner)
    return app.button("validate_badminton_round").click().run(timeout=60)


@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.slow
def test_complete_badminton_html_flow_and_excel(monkeypatch, tmp_path):
    app = _configured_badminton_app(monkeypatch, tmp_path)
    assert not list(app.exception)
    tournament = app.session_state.tournament
    assert len(tournament.players) == 12
    assert len(tournament.rounds[0].matches) == 3
    assert len(tournament.rounds[0].resting_players) == 0
    assert {match.court for match in tournament.rounds[0].matches} == {1, 2, 3}
    assert any("Progression : manche 1 sur 1" in caption.value for caption in app.caption)

    app = _win_and_validate_current_round(app, 1)
    assert len(app.session_state.played_rounds) == 1
    assert all(match.winner == 1 for match in tournament.rounds[0].matches)
    ranking = list(app.session_state.ranking)
    assert sum(row["Matchs joués"] for row in ranking) == 12
    assert sum(row["Victoires"] for row in ranking) == 6
    assert sum(row["Défaites"] for row in ranking) == 6
    assert any("ranking-table" in markdown.value for markdown in app.markdown)
    assert "pyarrow" not in __import__("sys").modules

    # AppTest 1.60 retains disappeared radio nodes for one interaction. Keep
    # their state addressable while clicking the newly displayed action.
    for match_index in range(1, 4):
        app.session_state[f"winner_1_{match_index}"] = 1
    app = app.button("generate_next_badminton_round").click().run(timeout=60)
    assert len(tournament.rounds) == 2
    app = _win_and_validate_current_round(app, 2)
    assert len(app.session_state.played_rounds) == 2
    assert sum(row["Matchs joués"] for row in app.session_state.ranking) == 24

    for match_index in range(1, 4):
        app.session_state[f"winner_2_{match_index}"] = 2
    app = app.button("export_badminton_excel").click().run(timeout=60)
    exported = app.session_state.interactive_export
    workbook_path = tmp_path / exported["name"]
    workbook_path.write_bytes(exported["data"])
    assert_excel_matches_tournament(
        workbook_path,
        played_tournament(tournament, 2),
        list(app.session_state.ranking),
        app.session_state.app_configuration,
    )
    assert list(tmp_path.joinpath("state").glob("*.json"))


@pytest.mark.ui
@pytest.mark.e2e
def test_badminton_absences_and_unused_courts(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.text_input("config_name").set_value("Badminton absences")
    app.radio("config_badminton_rounds_mode").set_value("personnalise")
    app.number_input("config_rounds").set_value(3)
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 11)))
    app.number_input("config_courts").set_value(3)
    app.number_input("config_absence_count").set_value(1).run()
    app.selectbox("absence_player_0").set_value("Joueur 1")
    app.multiselect("absence_rounds_0").set_value([1])
    app.run()
    app.button("launch_tournament").click().run(timeout=60)

    rnd = app.session_state.tournament.rounds[0]
    assert [player.name for player in rnd.absent_players] == ["Joueur 1"]
    assert len(rnd.matches) == 2
    assert len(rnd.resting_players) == 1
    captions = [caption.value for caption in app.caption]
    assert "Terrains utilisés : 2 / 3" in captions
    assert any("Absents imposés : Joueur 1" in value for value in captions)
    assert any("Joueurs au repos" in value for value in captions)
