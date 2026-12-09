"""
Plantage du PC pendant le tournoi : au redémarrage, l'application propose de
reprendre le dernier tournoi sauvegardé, sans rien perdre des matchs validés.
"""

import json
import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from knockout_workflow import create_bracket
from pool_workflow import create_pool_tournament
from state_persistence import save_knockout_bracket, save_pool_tournament, write_json_atomically
from team_formats import FORMAT_ROUND_ROBIN, create_team_tournament, save_tournament

APP_PATH = Path(__file__).parents[2] / "src" / "streamlit_app.py"


@pytest.fixture
def in_tmp(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    return tmp_path


def _restart() -> AppTest:
    """Nouvelle session, comme après avoir relancé l'application."""
    return AppTest.from_file(str(APP_PATH), default_timeout=60).run()


def _banner(app: AppTest) -> str:
    return " ".join(warning.value for warning in app.warning if "interrompu" in warning.value)


def test_atomic_write_keeps_the_previous_save_when_writing_fails(tmp_path):
    path = write_json_atomically(tmp_path / "tournoi.json", {"manche": 1})

    class NotSerializable:
        pass

    with pytest.raises(TypeError):
        write_json_atomically(path, {"manche": NotSerializable()})  # écriture interrompue

    assert json.loads(path.read_text(encoding="utf-8")) == {"manche": 1}
    assert [p.name for p in tmp_path.glob("*.json")] == ["tournoi.json"]


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_badminton_resumes_after_a_crash(in_tmp):
    app = _restart()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_input("config_name").set_value("Tournoi interne")
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 15)))
    app.number_input("config_courts").set_value(3)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    rnd = app.session_state.tournament.rounds[0]
    app.radio(f"continuous_winner_{rnd.number}").set_value(2).run()
    app = app.button(f"continuous_validate_{rnd.number}").click().run()
    before = app.session_state.tournament

    resumed = _restart()
    assert "Tournoi interne" in _banner(resumed)
    resumed = resumed.button("auto_resume").click().run()

    assert not list(resumed.exception)
    assert resumed.session_state.tournament == before
    assert resumed.session_state.tournament.rounds[0].matches[0].winner == 2
    assert not _banner(resumed)


@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.parametrize("kind", ["team", "pool", "knockout"])
def test_every_tournament_type_resumes_after_a_crash(in_tmp, kind):
    if kind == "team":
        teams = [{"players": [f"A{i}", f"B{i}"]} for i in range(1, 7)]
        save_tournament(create_team_tournament(FORMAT_ROUND_ROBIN, teams, courts=2, team_size=2, name="Championnat"),
                        in_tmp / "state")
        session_key = "team_tournament"
    elif kind == "pool":
        save_pool_tournament(create_pool_tournament(
            [{"player1": f"A{i}", "player2": f"B{i}", "name": None} for i in range(1, 9)],
            courts=2, pool_count=2, name="Championnat",
        ))
        session_key = "pool_tournament"
    else:
        save_knockout_bracket(create_bracket([{"label": f"Équipe {i}"} for i in range(1, 9)], courts=2,
                                             name="Championnat"))
        session_key = "knockout_bracket"

    app = _restart()
    assert "Championnat" in _banner(app)
    app = app.button("auto_resume").click().run()

    assert not list(app.exception)
    assert app.session_state[session_key] is not None


@pytest.mark.ui
@pytest.mark.e2e
def test_old_or_dismissed_saves_do_not_show_the_banner(in_tmp):
    path = save_knockout_bracket(create_bracket([{"label": f"Équipe {i}"} for i in range(1, 5)], courts=1,
                                                name="Championnat"))
    app = _restart()
    app = app.button("dismiss_recovery").click().run()
    assert not _banner(app)

    yesterday = path.stat().st_mtime - 24 * 3600
    os.utime(path, (yesterday, yesterday))
    assert not _banner(_restart())
    # La sauvegarde reste disponible dans l'onglet « Reprendre un tournoi ».
    assert any("Championnat" in info.value for info in _restart().info)
