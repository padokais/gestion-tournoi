import pytest

from validation_config import ConfigurationError, validate_configuration


def valid_config():
    players = [f"Joueur {index}" for index in range(1, 13)]
    games = ["Cornhole", "Kubb", "Bibock"]
    game_match_counts = {
        "Cornhole": 11,
        "Kubb": 11,
        "Bibock": 11,
    }
    return {
        "players": players,
        "games": games,
        "game_match_counts": game_match_counts,
        "tournament_name": "Tournoi jeux insolites",
        "tournament_date": "2026-07-04",
    }


def assert_invalid(config, expected_message):
    with pytest.raises(ConfigurationError) as error:
        validate_configuration(**config)

    assert "Configuration invalide" in str(error.value)
    assert expected_message in str(error.value)


def test_duplicate_player_is_rejected():
    config = valid_config()
    config["players"][1] = "Joueur 1"

    assert_invalid(config, 'le joueur "Joueur 1" est présent plusieurs fois.')


def test_duplicate_game_is_rejected():
    config = valid_config()
    config["games"][1] = "Cornhole"

    assert_invalid(config, 'le jeu "Cornhole" est présent plusieurs fois.')


def test_incoherent_quota_is_rejected():
    config = valid_config()
    config["game_match_counts"]["Cornhole"] = 9

    assert_invalid(config, "31 matchs demandés mais 33 nécessaires.")


def test_invalid_player_count_is_rejected():
    config = valid_config()
    config["players"].pop()

    assert_invalid(config, "le nombre de joueurs doit être un multiple de 4.")


def test_invalid_date_is_rejected():
    config = valid_config()
    config["tournament_date"] = "04/07/2026"

    assert_invalid(config, "TOURNAMENT_DATE doit respecter le format YYYY-MM-DD.")
