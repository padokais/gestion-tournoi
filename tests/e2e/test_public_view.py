from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from team_formats import games_on_court

APP_PATH = Path(__file__).parents[2] / "src" / "streamlit_app.py"


def _public(tmp_path) -> AppTest:
    public = AppTest.from_file(str(APP_PATH), default_timeout=60)
    public.query_params["vue"] = "public"
    return public.run()


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_without_tournament(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    public = _public(tmp_path)
    assert not list(public.exception)
    assert any("Aucun tournoi" in element.value for element in public.info)
    assert not public.button  # lecture seule


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_follows_a_team_tournament(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.selectbox("config_mode").set_value("suisse").run()
    app.text_input("tf_name").set_value("Concours public")
    app.text_area("tf_teams_text").set_value("\n".join(f"Équipe {i} : A{i}, B{i}, C{i}" for i in range(1, 7))).run()
    app = app.button("tf_launch").click().run()
    first = games_on_court(app.session_state.team_tournament)[0]

    public = _public(tmp_path)
    assert not list(public.exception)
    assert any(header.value == "Concours public" for header in public.header)
    assert any(f"Terrain {first.court}" in m.value for m in public.markdown)


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_follows_continuous_badminton(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_input("config_name").set_value("Badminton public")
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 15)))
    app.number_input("config_courts").set_value(3)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    rnd = app.session_state.tournament.rounds[0]
    app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{rnd.number}").click().run()  # déclenche la sauvegarde

    public = _public(tmp_path)
    assert not list(public.exception)
    assert any(header.value == "Badminton public" for header in public.header)
    assert len([m for m in public.markdown if "*contre*" in m.value]) == 3
    assert any("Prochains appelés" in m.value for m in public.markdown)
