from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from badminton_continuous import ongoing_matches, waiting_players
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
    app.radio("config_badminton_rounds_mode").set_value("personnalise").run()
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
    app.radio("config_badminton_rounds_mode").set_value("personnalise").run()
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


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_rotation_refills_a_freed_court(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_input("config_name").set_value("Rotation continue")
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 31)))
    app.number_input("config_courts").set_value(5)
    app.run()
    assert not app.button("launch_tournament").disabled
    app = app.button("launch_tournament").click().run(timeout=60)
    assert not list(app.exception)

    tournament = app.session_state.tournament
    assert tournament.rotation == "continue"
    assert len(tournament.rounds) == 5
    third_court = next(rnd for rnd in tournament.rounds if rnd.matches[0].court == 3)

    app.radio(f"continuous_winner_{third_court.number}").set_value(2).run()
    app = app.button(f"continuous_validate_{third_court.number}").click().run(timeout=60)
    assert not list(app.exception)
    assert third_court.matches[0].winner == 2
    assert sum(row["Victoires"] for row in app.session_state.ranking) == 2

    # The next match starts on the freed court without any extra click.
    assert len(tournament.rounds) == 6
    new_match = tournament.rounds[-1].matches[0]
    assert new_match.court == 3 and new_match.winner is None
    finisher_ids = set(third_court.matches[0].team1.ids() + third_court.matches[0].team2.ids())
    assert not finisher_ids & set(new_match.team1.ids() + new_match.team2.ids())
    assert any("Terrain 3 : appelez" in element.value for element in app.success)

    # AppTest 1.60 retains the vanished result radio for one interaction.
    app.session_state[f"continuous_winner_{third_court.number}"] = 2
    app = app.button("export_badminton_excel").click().run(timeout=60)
    assert not list(app.exception)
    assert app.session_state.interactive_export
    assert list(tmp_path.joinpath("state").glob("*.json"))


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_rotation_relaunches_a_cancelled_court(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_input("config_name").set_value("Rotation annulation")
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 25)))
    app.number_input("config_courts").set_value(5)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    tournament = app.session_state.tournament
    cancelled = next(rnd for rnd in tournament.rounds if rnd.matches[0].court == 2)

    app = app.button(f"continuous_cancel_{cancelled.number}").click().run(timeout=60)
    assert not list(app.exception)
    assert len(tournament.rounds) == 4
    proposed_ids = list(app.session_state["continuous_proposal_2"])
    replacement = next(
        player for player in waiting_players(tournament) if player.id not in proposed_ids
    )
    app.selectbox("continuous_slot_2_0").set_value(replacement.id)
    app = app.button("continuous_start_2").click().run(timeout=60)

    assert not list(app.exception)
    assert len(tournament.rounds) == 5
    relaunched = tournament.rounds[-1].matches[0]
    assert relaunched.court == 2
    assert replacement.id in relaunched.team1.ids() + relaunched.team2.ids()
    assert any("Terrain 2 : appelez" in element.value for element in app.success)


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_rotation_waits_for_enough_ready_players(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 25)))
    app.number_input("config_courts").set_value(5)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    tournament = app.session_state.tournament
    first, second = list(ongoing_matches(tournament).values())[:2]

    # 4 joueurs en attente + 4 qui sortent : le terrain attend d'en avoir 10.
    app.radio(f"continuous_winner_{first.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{first.number}").click().run(timeout=60)
    assert not list(app.exception)
    assert len(ongoing_matches(tournament)) == 4
    assert any("8/10 joueurs prêts" in element.value for element in app.success)
    court = first.matches[0].court
    assert app.button(f"continuous_start_{court}").label == "Lancer quand même"

    # Un 2e match terminé : 12 joueurs prêts, un terrain repart ; il en reste 8, l'autre attend.
    app.radio(f"continuous_winner_{second.number}").set_value(2).run()
    app = app.button(f"continuous_validate_{second.number}").click().run(timeout=60)
    assert not list(app.exception)
    assert len(ongoing_matches(tournament)) == 4
    assert sum("appelez" in element.value for element in app.success) == 1
    assert len(waiting_players(tournament)) == 8


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_rotation_offers_equal_end_targets(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_input("config_name").set_value("Rotation fin")
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 31)))
    app.number_input("config_courts").set_value(5)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    tournament = app.session_state.tournament

    target_keys = [button.key for button in app.button if button.key.startswith("continuous_target_")]
    assert "continuous_target_2" in target_keys
    assert "continuous_target_1" not in target_keys
    app = app.button("continuous_target_2").click().run(timeout=60)

    assert not list(app.exception)
    assert tournament.target_matches == 2
    assert any("Encore 10 match(s) à lancer" in element.value for element in app.info)


@pytest.mark.ui
@pytest.mark.e2e
def test_continuous_player_history(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 13)))
    app.number_input("config_courts").set_value(3)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    rnd = app.session_state.tournament.rounds[0]
    player = rnd.matches[0].team1.player1
    app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{rnd.number}").click().run()
    app.selectbox("continuous_history_player").set_value(player.id).run()
    assert not list(app.exception)
    assert any(": 1 gagné(s), 0 perdu(s)." in c.value for c in app.caption)


@pytest.mark.ui
@pytest.mark.e2e
def test_player_genders_are_chosen_on_screen(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 9)))
    app.number_input("config_courts").set_value(2)
    app.run()
    for index in range(1, 9):
        app.selectbox(f"config_gender_Joueur {index}").set_value("H" if index % 2 else "F")
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)

    assert not list(app.exception)
    tournament = app.session_state.tournament
    assert {player.gender for player in tournament.players} == {"H", "F"}
    for rnd in tournament.rounds:
        match = rnd.matches[0]
        assert ["".join(sorted(p.gender for p in team.players())) for team in (match.team1, match.team2)] == ["FH", "FH"]


def test_players_without_level_get_an_estimated_level(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 9)))
    app.number_input("config_courts").set_value(2)
    app.run()
    for index in range(1, 7):
        app.selectbox(f"config_level_Joueur {index}").set_value("Confirmé" if index % 2 else "Débutant")
    app.run()
    assert app.selectbox("config_level_Joueur 7").value == ""
    app = app.button("launch_tournament").click().run(timeout=60)

    assert not list(app.exception)
    tournament = app.session_state.tournament
    assert [player.level for player in tournament.players][-2:] == [None, None]
    assert any(expander.label.startswith("Niveaux estimés (2 joueurs") for expander in app.expander)


def test_final_phase_after_equality(monkeypatch, tmp_path):
    from badminton_continuous import in_final_phase, ongoing_matches

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOURNOI_TABLE_BACKEND", "html")
    app_path = Path(__file__).parents[2] / "src" / "streamlit_app.py"
    app = AppTest.from_file(str(app_path), default_timeout=60).run()
    app.selectbox("config_mode").set_value("badminton").run()
    app.radio("config_badminton_rotation").set_value("continue").run()
    app.text_area("config_players").set_value("\n".join(f"Joueur {i}" for i in range(1, 9)))
    app.number_input("config_courts").set_value(2)
    app.run()
    app = app.button("launch_tournament").click().run(timeout=60)
    tournament = app.session_state.tournament
    tournament.target_matches = 1
    for rnd in list(tournament.rounds):
        app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
        app = app.button(f"continuous_validate_{rnd.number}").click().run()

    # Égalité atteinte : phase finale, fin du tournoi ou retour au mode classique.
    assert app.button("continuous_finish") and app.button("continuous_classic")
    app.selectbox("continuous_final_matches").set_value(2).run()
    app = app.button("continuous_final_start").click().run()
    tournament = app.session_state.tournament
    assert not list(app.exception)
    assert in_final_phase(tournament) and len(ongoing_matches(tournament)) == 2
    assert any("Phase finale : manche 1/2" in info.value for info in app.info)

    # La manche suivante part d'un bloc quand tous les matchs sont terminés.
    first, second = sorted(ongoing_matches(tournament).values(), key=lambda rnd: rnd.number)
    app.radio(f"continuous_winner_{first.number}").set_value(1).run()
    app = app.button(f"continuous_validate_{first.number}").click().run()
    assert len(ongoing_matches(app.session_state.tournament)) == 1
    app.radio(f"continuous_winner_{second.number}").set_value(2).run()
    app = app.button(f"continuous_validate_{second.number}").click().run()
    assert len(ongoing_matches(app.session_state.tournament)) == 2
    assert any("manche 2/2" in info.value for info in app.info)

    # Fin de la phase finale : tournoi terminé d'office, sans reproposer les choix.
    for rnd in sorted(ongoing_matches(app.session_state.tournament).values(), key=lambda rnd: rnd.number):
        app.radio(f"continuous_winner_{rnd.number}").set_value(1).run()
        app = app.button(f"continuous_validate_{rnd.number}").click().run()
    assert app.session_state.tournament.closed
    assert any("Tournoi terminé" in success.value for success in app.success)
    keys = {button.key for button in app.button}
    assert not keys & {"continuous_final_start", "continuous_finish", "continuous_classic", "continuous_reopen"}
