from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from team_formats import games_on_court, is_finished, pending_games

APP_PATH = Path(__file__).parents[2] / "src" / "streamlit_app.py"


def _app(monkeypatch, tmp_path, mode: str) -> AppTest:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.selectbox("config_mode").set_value(mode).run()
    assert not list(app.exception)
    return app


def _launch(app: AppTest) -> AppTest:
    """Lance le tournoi en corrigeant l'arbre combiné produit par st.rerun().

    st.rerun() accumule les messages de deux runs (formulaire + tournoi).
    Un second _run(widget_state=None) réexécute le script en mode tournoi
    (team_tournament est en session_state) et renvoie un arbre propre
    sans les widgets stale du formulaire de config.
    """
    app = app.button("tf_launch").click().run()
    return app._run(widget_state=None)  # type: ignore[attr-defined]


def _enter_score(app: AppTest, game, score1: int, score2: int) -> AppTest:
    app.number_input(f"tf_s1_{game.id}").set_value(score1)
    app.number_input(f"tf_s2_{game.id}").set_value(score2).run()
    app = app.button(f"tf_ok_{game.id}").click().run()
    assert not list(app.exception)
    return app


def _play_visible_games(app: AppTest) -> AppTest:
    tournament = app.session_state.team_tournament
    for game in games_on_court(tournament):
        app = _enter_score(app, game, 13, 7)
    return app


@pytest.mark.ui
@pytest.mark.e2e
def test_swiss_tournament_from_typed_teams_to_the_end(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "suisse")
    assert app.radio("tf_team_size").value == 3  # pétanque : triplettes
    app.text_input("tf_name").set_value("Concours du club")
    app.number_input("tf_courts").set_value(2)
    app.text_area("tf_teams_text").set_value(
        "\n".join(f"Équipe {i} : A{i}, B{i}, C{i}" for i in range(1, 6))
    ).run()
    app.number_input("tf_rounds").set_value(2).run()
    app = _launch(app)
    assert not list(app.exception)

    tournament = app.session_state.team_tournament
    assert tournament.team_size == 3 and tournament.planned_rounds == 2
    for _ in range(2):
        while pending_games(tournament):
            app = _play_visible_games(app)
        if not is_finished(tournament):
            app = app.button("tf_next").click().run()
            assert not list(app.exception)
    assert is_finished(tournament)
    assert any("Vainqueur" in element.value for element in app.success)
    assert list(tmp_path.joinpath("state").glob("*_suisse.json"))


@pytest.mark.ui
@pytest.mark.e2e
def test_invalid_score_is_explained(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "championnat")
    app.text_area("tf_teams_text").set_value("Ana, Bob, Cid\nDan, Eva, Fay\nGus, Hal, Ivy").run()
    app = _launch(app)
    game = games_on_court(app.session_state.team_tournament)[0]
    app = _enter_score(app, game, 11, 9)
    assert any("13 points" in element.value for element in app.error)
    assert not game.is_played


@pytest.mark.ui
@pytest.mark.e2e
def test_knockout_with_drawn_solo_players(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "elimination")
    app.selectbox("tf_sport").set_value("gagnant").run()
    app.radio("tf_team_size").set_value(1).run()
    app.radio("tf_team_source").set_value("tirage").run()
    app.text_area("tf_players_text").set_value("\n".join(f"Joueur {i}" for i in range(1, 7))).run()
    assert not app.error
    app = _launch(app)
    tournament = app.session_state.team_tournament
    assert len(tournament.entrants) == 6

    for _ in range(10):
        for game in games_on_court(tournament):
            app.radio(f"tf_win_{game.id}").set_value(1).run()
            app = app.button(f"tf_ok_{game.id}").click().run()
            assert not list(app.exception)
        if is_finished(tournament):
            break
        if not pending_games(tournament):
            app = app.button("tf_next").click().run()
    assert is_finished(tournament)
    assert len(app.tabs) >= 2  # tableau principal + consolante


@pytest.mark.ui
@pytest.mark.e2e
def test_team_tournament_can_be_resumed_from_local_save(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "championnat")
    app.text_area("tf_teams_text").set_value("Ana, Bob, Cid\nDan, Eva, Fay").run()
    app = _launch(app)
    app = app.button("tf_close").click().run()
    assert app.session_state.team_tournament is None if "team_tournament" in app.session_state else True

    app = app.button("resume_local_team_state").click().run()
    assert not list(app.exception)
    assert len(app.session_state.team_tournament.entrants) == 2


@pytest.mark.ui
@pytest.mark.e2e
def test_melee_draws_teams_each_round_and_ranks_players(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "melee")
    app.selectbox("tf_sport").set_value("molkky").run()
    app.text_area("tf_players_text").set_value("\n".join(f"Joueur {i}" for i in range(1, 10))).run()
    app.number_input("tf_melee_rounds").set_value(2).run()
    assert any("1 joueur(s) au repos" in element.value for element in app.caption)
    app = _launch(app)
    assert not list(app.exception)
    tournament = app.session_state.team_tournament
    assert any("Au repos cette partie" in element.value for element in app.caption)

    for _ in range(2):
        while pending_games(tournament):
            for game in games_on_court(tournament):
                app = _enter_score(app, game, 50, 30)
        if not is_finished(tournament):
            app = app.button("tf_next").click().run()
    assert is_finished(tournament)
    assert len(app.session_state.team_tournament.rests) == 2


@pytest.mark.ui
@pytest.mark.e2e
def test_example_yaml_prefills_the_swiss_form(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    yaml_path = next(
        option for option in app.selectbox("config_yaml_file").options
        if "petanque_suisse" in option
    )
    app.selectbox("config_yaml_file").set_value(yaml_path).run()
    assert not list(app.exception)
    assert app.selectbox("config_mode").value == "suisse"
    assert app.radio("tf_team_size").value == 3
    assert app.number_input("tf_rounds").value == 4
    assert app.text_input("tf_name").value == "Concours de pétanque"
    app = _launch(app)
    assert len(app.session_state.team_tournament.entrants) == 8


@pytest.mark.ui
@pytest.mark.e2e
def test_pools_then_final_bracket(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "poules_tableau")
    app.selectbox("tf_sport").set_value("palet").run()
    app.radio("tf_team_size").set_value(2).run()
    app.text_area("tf_teams_text").set_value("\n".join(f"Équipe {i} : A{i}, B{i}" for i in range(1, 9))).run()
    assert app.number_input("tf_pool_count").value == 2
    assert any("2 poule(s) de 4 équipes : 12 matchs de poule" in e.value for e in app.caption)
    app = _launch(app)
    assert not list(app.exception)
    tournament = app.session_state.team_tournament

    for _ in range(12):
        games = games_on_court(tournament)
        if not games:
            break
        app = _enter_score(app, games[0], 12, 4)
    app = app.button("tf_next").click().run()
    assert not list(app.exception)
    assert any(g.bracket == "principal" for g in tournament.games)

    for _ in range(10):
        for game in games_on_court(tournament):
            app = _enter_score(app, game, 12, 4)
        if is_finished(tournament):
            break
        if not pending_games(tournament):
            app = app.button("tf_next").click().run()
    assert is_finished(tournament)
    assert [tab.label for tab in app.tabs][:2] == ["Tableau principal", "Consolante"]


@pytest.mark.ui
@pytest.mark.e2e
def test_forfeit_and_melee_pause_from_the_screen(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "championnat")
    app.text_area("tf_teams_text").set_value("A1, A2, A3\nB1, B2, B3\nC1, C2, C3\nD1, D2, D3").run()
    app = _launch(app)
    app.selectbox("tf_forfeit_team").set_value(2).run()
    app = app.button("tf_forfeit").click().run()
    assert not list(app.exception)
    assert any("déclare forfait : 3 match(s)" in e.value for e in app.success)

    melee = _app(monkeypatch, tmp_path, "melee")
    melee.text_area("tf_players_text").set_value("\n".join(f"J{i}" for i in range(1, 13))).run()
    melee = _launch(melee)
    melee.multiselect("tf_paused").set_value([1]).run()
    melee = melee.button("tf_apply_pauses").click().run()
    assert not list(melee.exception)
    assert melee.session_state.team_tournament.absent == [1]


@pytest.mark.ui
@pytest.mark.e2e
def test_undo_last_draw_from_the_screen(monkeypatch, tmp_path):
    app = _app(monkeypatch, tmp_path, "suisse")
    app.text_area("tf_teams_text").set_value("\n".join(f"E{i} : A{i}, B{i}, C{i}" for i in range(1, 5))).run()
    app = _launch(app)
    tournament = app.session_state.team_tournament
    for game in games_on_court(tournament):
        app = _enter_score(app, game, 13, 2)
    app = app.button("tf_next").click().run()
    assert len(tournament.games) == 4
    app = app.button("tf_undo").click().run()
    assert not list(app.exception)
    assert len(app.session_state.team_tournament.games) == 2
    assert any("Dernier tirage annulé" in e.value for e in app.success)
