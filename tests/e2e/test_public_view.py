from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from badminton_continuous import waiting_players
from knockout_workflow import create_bracket
from pool_workflow import create_pool_tournament
from public_view import public_title
from state_persistence import save_knockout_bracket, save_pool_tournament
import team_formats
from team_formats import create_team_tournament, games_on_court, save_tournament

APP_PATH = Path(__file__).parents[2] / "src" / "streamlit_app.py"


def _public(tmp_path) -> AppTest:
    public = AppTest.from_file(str(APP_PATH), default_timeout=60)
    public.query_params["vue"] = "public"
    return public.run()


def _cards(public: AppTest) -> str:
    """Contenu HTML des cartes de matchs de l'écran public."""
    return "\n".join(element.proto.body for element in public.get("html"))


def _assert_read_only(public: AppTest) -> None:
    assert not list(public.exception)
    assert not public.button
    assert "Gestionnaire" not in " ".join(title.value for title in public.title)


@pytest.fixture
def in_tmp(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    return tmp_path


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_without_tournament(in_tmp):
    public = _public(in_tmp)
    _assert_read_only(public)
    assert any("Aucun tournoi" in element.value for element in public.info)


@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.parametrize("tournament_format", sorted(team_formats.TEAM_FORMATS))
def test_public_view_shows_every_team_format(in_tmp, tournament_format):
    if tournament_format == team_formats.FORMAT_MELEE:
        teams = [{"players": [f"Joueur {i}"]} for i in range(1, 13)]
    else:
        teams = [{"players": [f"A{i}", f"B{i}"], "name": f"Équipe <{i}>"} for i in range(1, 9)]
    tournament = create_team_tournament(
        tournament_format, teams, courts=2, team_size=2,
        name="concours public", date="2026-12-13", seed=1,
    )
    save_tournament(tournament, in_tmp / "state")

    public = _public(in_tmp)
    _assert_read_only(public)
    assert [title.value for title in public.title] == ["Concours public · 13/12/2026"]
    cards = _cards(public)
    for game in games_on_court(tournament):
        assert f"Terrain {game.court}" in cards
    assert "Équipe <" not in cards  # noms échappés dans le HTML
    assert any(header.value == "Classement" for header in public.subheader)


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_shows_pool_tournament(in_tmp):
    tournament = create_pool_tournament(
        [{"player1": f"A{i}", "player2": f"B{i}", "name": None} for i in range(1, 9)],
        courts=2, pool_count=2, name="Poules du club", date="2026-12-13",
    )
    save_pool_tournament(tournament)

    public = _public(in_tmp)
    _assert_read_only(public)
    assert [title.value for title in public.title] == ["Poules du club · 13/12/2026"]
    assert "Terrain 1" in _cards(public)


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_shows_knockout_bracket(in_tmp):
    bracket = create_bracket([{"label": f"Équipe {i}"} for i in range(1, 9)], courts=2, name="Coupe", date="2026-12-13")
    save_knockout_bracket(bracket)

    public = _public(in_tmp)
    _assert_read_only(public)
    assert [title.value for title in public.title] == ["Coupe · 13/12/2026"]
    assert "Équipe 1" in _cards(public)


def _launch_round_tournament(in_tmp, mode: str, rotation: str, players: int, courts: int | None = None) -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    app.selectbox("config_mode").set_value(mode).run()
    app.radio("config_badminton_rotation").set_value(rotation).run()
    app.text_input("config_name").set_value("Public")
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, players + 1)))
    if courts:
        app.number_input("config_courts").set_value(courts)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    assert not list(app.exception)
    return app


@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.parametrize("mode", ["badminton", "jeux_insolites"])
def test_public_view_follows_continuous_rotation(in_tmp, mode):
    app = _launch_round_tournament(in_tmp, mode, "continue", players=30, courts=3 if mode == "badminton" else None)
    tournament = app.session_state.tournament
    rnd = tournament.rounds[0]
    app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{rnd.number}").click().run()  # déclenche la sauvegarde

    public = _public(in_tmp)
    _assert_read_only(public)
    assert public.title[0].value.startswith("Public")
    cards = _cards(public)
    assert cards.count('class="team"') >= 2 * 2
    assert ("atelier" in cards) == (mode == "jeux_insolites")
    has_next = any("Prochains appelés" in header.value for header in public.subheader)
    assert has_next == (len(waiting_players(app.session_state.tournament)) >= 4)


@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.parametrize("mode", ["badminton", "jeux_insolites"])
def test_public_view_follows_rounds(in_tmp, mode):
    _launch_round_tournament(in_tmp, mode, "manches", players=9, courts=2 if mode == "badminton" else None)
    assert list((in_tmp / "state").glob("*.json"))  # sauvegarde dès le lancement

    public = _public(in_tmp)
    _assert_read_only(public)
    assert any(header.value.startswith("Manche") for header in public.subheader)
    assert any("Au repos" in caption.value for caption in public.caption)


def test_public_title_shows_name_and_french_date():
    assert public_title("tournoi interne", "2026-12-13") == "Tournoi interne · 13/12/2026"
    assert public_title(None, None) == "Tournoi"


def _assert_celebration_under_results(public: AppTest) -> None:
    """Fin de tournoi : plus de terrains, le « Bravo à tous » arrive après les résultats."""
    _assert_read_only(public)
    html = _cards(public)
    assert "pub-card" not in html
    # Au badminton, seul le GIF de fin (qui porte son « Bravo à tous ») est affiché ;
    # sinon, le bandeau et le dessin (en <img>, st.html effaçant les <svg>).
    if public.get("image"):
        assert len(public.get("image")) == 1 and "bravo-title" not in html
    else:
        assert "Bravo à tous" in html and '<img alt="Un joueur de badminton' in html
    headers = [header.value for header in public.subheader]
    assert headers and headers[0] in {"Classement final", "Podium"}
    assert not any("Prochains appelés" in header for header in headers)


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_celebrates_the_end_of_a_continuous_tournament(in_tmp):
    app = _launch_round_tournament(in_tmp, "badminton", "continue", players=8, courts=2)
    tournament = app.session_state.tournament
    tournament.target_matches = 1  # un match chacun : le tournoi finit avec ces deux matchs
    for rnd in list(tournament.rounds):
        app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
        app = app.button(f"continuous_validate_{rnd.number}").click().run()

    # L'égalité atteinte n'est pas forcément la fin : phase finale ou nouvelle égalité.
    public = _public(in_tmp)
    assert "Classement final" not in [header.value for header in public.subheader]

    app.button("continuous_finish").click().run()
    public = _public(in_tmp)
    _assert_celebration_under_results(public)
    assert "ranking-table" in " ".join(markdown.value for markdown in public.markdown)


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_celebrates_the_end_of_a_knockout(in_tmp):
    from knockout_workflow import submit_match_score

    bracket = create_bracket([{"label": "Rouges"}, {"label": "Bleus"}], courts=1, name="Finale")
    assert submit_match_score(bracket, bracket.rounds[0].matches[0].id, 21, 15) is None
    save_knockout_bracket(bracket)

    public = _public(in_tmp)
    _assert_celebration_under_results(public)
    assert any("🥇 Rouges" in markdown.value for markdown in public.markdown)


@pytest.mark.ui
@pytest.mark.e2e
def test_public_view_celebrates_the_end_of_a_team_tournament(in_tmp):
    tournament = create_team_tournament(
        team_formats.FORMAT_ROUND_ROBIN, [{"players": ["A", "B"]}, {"players": ["C", "D"]}],
        courts=1, team_size=2, name="Duel",
    )
    for game in list(tournament.games):
        team_formats.record_score(tournament, game.id, 13, 7)
    assert team_formats.is_finished(tournament)
    save_tournament(tournament, in_tmp / "state")

    _assert_celebration_under_results(_public(in_tmp))
