"""Bloc « Statistiques et bilan PDF » sous le classement de l'organisateur."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from team_formats import FORMAT_ROUND_ROBIN, create_team_tournament, record_score, save_tournament

APP_PATH = Path(__file__).parents[2] / "src" / "streamlit_app.py"


@pytest.fixture
def in_tmp(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    return tmp_path


def _report_text(app: AppTest) -> str:
    return " ".join(markdown.value for markdown in app.markdown)


def _pdf_buttons(app: AppTest, key: str) -> list:
    return [button for button in app.get("download_button") if button.proto.id.endswith(f"{key}_pdf")]


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_tournament_shows_statistics_and_pdf(in_tmp):
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 9)))
    app.number_input("config_courts").set_value(2)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    assert any("apparaîtront après le premier match" in info.value for info in app.info)

    rnd = app.session_state.tournament.rounds[0]
    app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{rnd.number}").click().run()

    assert not list(app.exception)
    assert any(expander.label == "📊 Statistiques et bilan PDF" for expander in app.expander)
    assert "Équilibre des matchs" in _report_text(app)
    assert "Matchs joués" in _report_text(app)
    assert _pdf_buttons(app, "continuous_report")


@pytest.mark.ui
@pytest.mark.e2e
def test_team_tournament_shows_scores_and_pdf(in_tmp):
    teams = [{"players": [f"A{i}", f"B{i}"]} for i in range(1, 5)]
    tournament = create_team_tournament(FORMAT_ROUND_ROBIN, teams, courts=2, team_size=2, name="Championnat")
    for game in [g for g in tournament.games if not g.is_bye][:2]:
        record_score(tournament, game.id, 13, 4)
    save_tournament(tournament, in_tmp / "state")

    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app = app.button("auto_resume").click().run()

    assert not list(app.exception)
    text = _report_text(app)
    assert "Scores" in text and "Match le plus serré" in text
    assert _pdf_buttons(app, "tf_report")
