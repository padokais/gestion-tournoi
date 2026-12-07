from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from team_formats import games_on_court
from public_view import public_title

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
    assert [title.value for title in public.title] == [public_title("Concours public", app.session_state.team_tournament.date)]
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
    assert [title.value for title in public.title][0].startswith("Badminton public")
    assert "Gestionnaire" not in " ".join(title.value for title in public.title)
    assert len([m for m in public.markdown if "*contre*" in m.value]) == 3
    assert any("Prochains appelés" in m.value for m in public.markdown)


def test_public_title_shows_name_and_french_date():
    assert public_title("tournoi interne", "2026-12-13") == "Tournoi interne · 13/12/2026"
    assert public_title(None, None) == "Tournoi"


def test_qr_code_points_phones_to_the_public_screen(monkeypatch):
    import public_view

    monkeypatch.setattr(public_view, "lan_addresses", lambda: ["192.168.1.20"])
    url = public_view.public_url(8501)
    assert url == "http://192.168.1.20:8501/?vue=public"
    assert public_view.qr_png(url).startswith(b"\x89PNG")

    monkeypatch.setattr(public_view, "lan_addresses", lambda: [])
    assert public_view.public_url(8501) is None


def test_only_this_pc_reaches_the_organiser_screens(monkeypatch):
    import public_view

    class Context:
        ip_address = None

    class FakeSt:
        context = Context()

    monkeypatch.setattr(public_view, "lan_addresses", lambda: ["192.168.1.20"])
    assert not public_view.is_remote_viewer(FakeSt)
    FakeSt.context.ip_address = "192.168.1.20"  # le PC lui-même, par son adresse réseau
    assert not public_view.is_remote_viewer(FakeSt)
    FakeSt.context.ip_address = "192.168.1.42"  # un téléphone
    assert public_view.is_remote_viewer(FakeSt)


def test_lan_addresses_never_returns_loopback():
    import public_view

    assert all(not ip.startswith("127.") for ip in public_view.lan_addresses())
