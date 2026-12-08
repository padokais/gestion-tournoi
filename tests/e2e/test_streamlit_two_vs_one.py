from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).parents[2] / "src" / "streamlit_app.py"
ELEVEN = "\n".join(f"Joueur {i}" for i in range(1, 12))


def _launch(monkeypatch, tmp_path, mode: str, rotation: str, courts: int | None) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.selectbox("config_mode").set_value(mode).run()
    app.radio("config_badminton_rotation").set_value(rotation).run()
    app.text_area("config_players").set_value(ELEVEN)
    if courts:
        app.number_input("config_courts").set_value(courts)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    assert not list(app.exception)
    return app._run(widget_state=None)  # type: ignore[attr-defined]


@pytest.mark.ui
@pytest.mark.e2e
def test_badminton_round_two_vs_one_from_the_screen(monkeypatch, tmp_path):
    app = _launch(monkeypatch, tmp_path, "badminton", "manches", courts=3)
    rnd = app.session_state.tournament.rounds[0]
    assert len(rnd.resting_players) == 3
    assert any("ils attendent, ou jouent un 2 contre 1" in m.value for m in app.markdown)

    solo_id = rnd.resting_players[2].id
    app.selectbox(f"two_vs_one_solo_{rnd.number}").set_value(solo_id).run()
    app = app.button(f"two_vs_one_{rnd.number}").click().run()
    assert not list(app.exception)
    rnd = app.session_state.tournament.rounds[0]
    assert len(rnd.matches) == 3 and rnd.matches[2].team2.ids() == (solo_id,)

    # Retour en arrière possible, puis on le relance et on valide la manche.
    # Initialiser les radios avant le cancel pour éviter le lookup InitialValue.
    for index in range(1, 4):
        app.radio(f"winner_{rnd.number}_{index}").set_value(1)
    app = app.button(f"two_vs_one_cancel_{rnd.number}").click().run()
    app = app._run(widget_state=None)  # type: ignore[attr-defined]
    assert len(app.session_state.tournament.rounds[0].resting_players) == 3
    app = app.button(f"two_vs_one_{rnd.number}").click().run()
    for index in range(1, 4):
        app.radio(f"winner_{rnd.number}_{index}").set_value(1)
    app = app.button("validate_badminton_round").click().run(timeout=60)
    assert not list(app.exception)
    assert sum(row["Matchs joués"] for row in app.session_state.ranking) == 11


@pytest.mark.ui
@pytest.mark.e2e
def test_three_players_keep_resting_without_action(monkeypatch, tmp_path):
    app = _launch(monkeypatch, tmp_path, "badminton", "manches", courts=3)
    rnd = app.session_state.tournament.rounds[0]
    for index in range(1, 3):
        app.radio(f"winner_{rnd.number}_{index}").set_value(2)
    app = app.button("validate_badminton_round").click().run(timeout=60)
    assert not list(app.exception)
    assert sum(row["Matchs joués"] for row in app.session_state.ranking) == 8


@pytest.mark.ui
@pytest.mark.e2e
def test_unusual_games_round_two_vs_one_from_the_screen(monkeypatch, tmp_path):
    app = _launch(monkeypatch, tmp_path, "jeux_insolites", "manches", courts=None)
    rnd = app.session_state.tournament.rounds[0]
    if len(rnd.resting_players) != 3 or not [
        game for game in app.session_state.tournament.game_order if game not in {m.game for m in rnd.matches}
    ]:
        pytest.skip("configuration par défaut sans atelier libre")
    app = app.button(f"two_vs_one_{rnd.number}").click().run()
    assert not list(app.exception)
    assert len(app.session_state.tournament.rounds[0].matches) == 3


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_two_vs_one_from_the_screen(monkeypatch, tmp_path):
    app = _launch(monkeypatch, tmp_path, "badminton", "continue", courts=3)
    assert app.selectbox("continuous_solo_3")
    app = app.button("continuous_two_vs_one_3").click().run()
    assert not list(app.exception)
    tournament = app.session_state.tournament
    assert len(tournament.rounds) == 3 and tournament.rounds[-1].matches[0].is_two_vs_one
    assert any("appelez" in s.value for s in app.success)
