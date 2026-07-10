from config import (
    DEFAULT_GAME_MATCH_COUNTS,
    DEFAULT_GAMES,
    DEFAULT_PLAYERS,
    DEFAULT_TOURNAMENT_DATE,
    DEFAULT_TOURNAMENT_MODE,
    DEFAULT_TOURNAMENT_NAME,
    DEFAULT_TOURNAMENT_ROUNDS,
    game_match_counts_for,
    joueurs_actifs_par_manche,
    joueurs_au_repos_par_manche,
    load_tournament_config,
    manches_par_tournoi,
    matchs_par_manche,
    tournament_output_filename,
)


def test_load_tournament_config_from_yaml(tmp_path):
    config_path = tmp_path / "config_tournoi.yaml"
    config_path.write_text(
        """
tournoi:
  nom: Tournoi test
  date: 2026-08-15

joueurs:
  - Alice
  - Bob
  - Chloé
  - David
  - Emma
  - Farid
  - Gina
  - Hugo

jeux:
  - Kubb
  - Cornhole
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["tournament_mode"] == DEFAULT_TOURNAMENT_MODE
    assert loaded_config["tournament_courts"] is None
    assert loaded_config["tournament_name"] == "Tournoi test"
    assert loaded_config["tournament_date"] == "2026-08-15"
    assert loaded_config["tournament_rounds"] is None
    assert loaded_config["players"] == [
        "Alice",
        "Bob",
        "Chloé",
        "David",
        "Emma",
        "Farid",
        "Gina",
        "Hugo",
    ]
    assert loaded_config["games"] == ["Kubb", "Cornhole"]
    assert loaded_config["game_match_counts"] == {
        "Kubb": 7,
        "Cornhole": 7,
    }


def test_load_tournament_config_reads_explicit_mode(tmp_path):
    config_path = tmp_path / "config_tournoi.yaml"
    config_path.write_text(
        """
tournoi:
  mode: badminton
  nom: Tournoi test
  date: 2026-08-15
  terrains: 5

joueurs:
  - Alice
  - Bob
  - Chloé
  - David
  - Emma
  - Farid
  - Gina
  - Hugo

jeux:
  - Badminton
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["tournament_mode"] == "badminton"
    assert loaded_config["tournament_courts"] == 5


def test_load_tournament_config_accepts_auto_rounds(tmp_path):
    config_path = tmp_path / "config_tournoi.yaml"
    config_path.write_text(
        """
tournoi:
  nom: Tournoi test
  date: 2026-08-15
  manches: auto

joueurs:
  - Alice
  - Bob
  - Chloé
  - David
  - Emma
  - Farid
  - Gina
  - Hugo

jeux:
  - Kubb
  - Cornhole
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["tournament_rounds"] is None
    assert loaded_config["game_match_counts"] == {
        "Kubb": 7,
        "Cornhole": 7,
    }


def test_load_tournament_config_accepts_limited_rounds(tmp_path):
    config_path = tmp_path / "config_tournoi.yaml"
    config_path.write_text(
        """
tournoi:
  nom: Tournoi test
  date: 2026-08-15
  manches: 5

joueurs:
  - Alice
  - Bob
  - Chloé
  - David
  - Emma
  - Farid
  - Gina
  - Hugo

jeux:
  - Kubb
  - Cornhole
  - Mölkky
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["tournament_rounds"] == 5
    assert loaded_config["game_match_counts"] == {
        "Kubb": 4,
        "Cornhole": 3,
        "Mölkky": 3,
    }


def test_load_tournament_config_reads_absence_constraints(tmp_path):
    config_path = tmp_path / "config_tournoi.yaml"
    config_path.write_text(
        """
tournoi:
  nom: Tournoi test
  date: 2026-08-15

joueurs:
  - Alice
  - Bob
  - Chloé
  - David
  - Emma
  - Farid
  - Gina
  - Hugo
  - Iris
  - Jules
  - Karim

jeux:
  - Kubb
  - Cornhole

contraintes:
  absences:
    - joueur: Alice
      manches: [1, 2, 3]
    - joueur: Hugo
      manches: [5]
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["absences"] == [
        {"joueur": "Alice", "manches": [1, 2, 3]},
        {"joueur": "Hugo", "manches": [5]},
    ]


def test_load_tournament_config_keeps_old_game_quota_format(tmp_path):
    config_path = tmp_path / "config_tournoi.yaml"
    config_path.write_text(
        """
tournoi:
  nom: Tournoi test
  date: 2026-08-15

joueurs:
  - Alice
  - Bob
  - Chloé
  - David
  - Emma
  - Farid
  - Gina
  - Hugo

jeux:
  - nom: Kubb
    matchs: 7
  - nom: Cornhole
    matchs: 7
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["games"] == ["Kubb", "Cornhole"]
    assert loaded_config["game_match_counts"] == {
        "Kubb": 7,
        "Cornhole": 7,
    }


def test_load_tournament_config_falls_back_to_defaults(tmp_path):
    loaded_config = load_tournament_config(tmp_path / "missing.yaml")

    assert loaded_config["tournament_name"] == DEFAULT_TOURNAMENT_NAME
    assert loaded_config["tournament_date"] == DEFAULT_TOURNAMENT_DATE
    assert loaded_config["tournament_rounds"] == DEFAULT_TOURNAMENT_ROUNDS
    assert loaded_config["absences"] == []
    assert loaded_config["players"] == DEFAULT_PLAYERS
    assert loaded_config["games"] == DEFAULT_GAMES
    assert loaded_config["game_match_counts"] == DEFAULT_GAME_MATCH_COUNTS


def test_2v2_round_format_helpers():
    expected_formats = {
        8: (2, 8, 0),
        10: (2, 8, 2),
        11: (2, 8, 3),
        12: (3, 12, 0),
        14: (3, 12, 2),
        16: (4, 16, 0),
        28: (7, 28, 0),
    }

    for player_count, expected in expected_formats.items():
        expected_matches, expected_active_players, expected_resting_players = expected

        assert matchs_par_manche(player_count) == expected_matches
        assert joueurs_actifs_par_manche(player_count) == expected_active_players
        assert joueurs_au_repos_par_manche(player_count) == expected_resting_players


def test_round_count_handles_even_and_odd_player_counts():
    assert manches_par_tournoi(10) == 9
    assert manches_par_tournoi(11) == 11
    assert manches_par_tournoi(12) == 11


def test_game_match_counts_are_generated_for_22_matches():
    games = ["Jeu 1", "Jeu 2", "Jeu 3", "Jeu 4", "Jeu 5", "Jeu 6", "Jeu 7"]

    assert game_match_counts_for(11, games) == {
        "Jeu 1": 4,
        "Jeu 2": 3,
        "Jeu 3": 3,
        "Jeu 4": 3,
        "Jeu 5": 3,
        "Jeu 6": 3,
        "Jeu 7": 3,
    }


def test_game_match_counts_are_generated_for_33_matches():
    games = ["Jeu 1", "Jeu 2", "Jeu 3", "Jeu 4", "Jeu 5", "Jeu 6", "Jeu 7"]

    assert game_match_counts_for(12, games) == {
        "Jeu 1": 5,
        "Jeu 2": 5,
        "Jeu 3": 5,
        "Jeu 4": 5,
        "Jeu 5": 5,
        "Jeu 6": 4,
        "Jeu 7": 4,
    }


def test_game_match_counts_are_equal_when_total_is_divisible():
    games = ["Jeu 1", "Jeu 2", "Jeu 3", "Jeu 4", "Jeu 5", "Jeu 6", "Jeu 7"]

    assert game_match_counts_for(8, games) == {
        "Jeu 1": 2,
        "Jeu 2": 2,
        "Jeu 3": 2,
        "Jeu 4": 2,
        "Jeu 5": 2,
        "Jeu 6": 2,
        "Jeu 7": 2,
    }


def test_game_match_counts_use_configured_round_count():
    games = ["Jeu 1", "Jeu 2", "Jeu 3"]

    assert game_match_counts_for(8, games, tournament_rounds=5) == {
        "Jeu 1": 4,
        "Jeu 2": 3,
        "Jeu 3": 3,
    }


def test_tournament_output_filename_contains_player_count(monkeypatch):
    monkeypatch.setattr("config.TOURNAMENT_NAME", "Tournoi jeux insolites")
    monkeypatch.setattr("config.TOURNAMENT_DATE", "2026-07-04")
    monkeypatch.setattr("config.NB_PLAYERS", 12)

    assert tournament_output_filename() == "Tournoi_jeux_insolites_12_joueurs_2026-07-04.xlsx"
