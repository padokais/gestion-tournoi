from config import (
    DEFAULT_GAME_MATCH_COUNTS,
    DEFAULT_GAMES,
    DEFAULT_PLAYERS,
    DEFAULT_TOURNAMENT_DATE,
    DEFAULT_TOURNAMENT_NAME,
    joueurs_actifs_par_manche,
    joueurs_au_repos_par_manche,
    load_tournament_config,
    manches_par_tournoi,
    matchs_par_manche,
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
  - nom: Kubb
    matchs: 7
  - nom: Cornhole
    matchs: 7
""",
        encoding="utf-8",
    )

    loaded_config = load_tournament_config(config_path)

    assert loaded_config["tournament_name"] == "Tournoi test"
    assert loaded_config["tournament_date"] == "2026-08-15"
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


def test_load_tournament_config_falls_back_to_defaults(tmp_path):
    loaded_config = load_tournament_config(tmp_path / "missing.yaml")

    assert loaded_config["tournament_name"] == DEFAULT_TOURNAMENT_NAME
    assert loaded_config["tournament_date"] == DEFAULT_TOURNAMENT_DATE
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
