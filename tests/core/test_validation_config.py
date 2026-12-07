import pytest

from config import manches_par_tournoi, matchs_par_manche
from validation_config import ConfigurationError, validate_configuration


def valid_config(player_count=12):
    players = [f"Joueur {index}" for index in range(1, player_count + 1)]
    total_matches = manches_par_tournoi(player_count) * matchs_par_manche(player_count)
    games = ["Cornhole", "Kubb", "Bibock"]
    game_match_counts = {
        "Cornhole": total_matches,
        "Kubb": 1,
        "Bibock": 1,
    }
    game_match_counts["Cornhole"] -= 2
    return {
        "players": players,
        "games": games,
        "game_match_counts": game_match_counts,
        "tournament_name": "Tournoi jeux insolites",
        "tournament_date": "2026-07-04",
        "tournament_rounds": None,
        "absences": [],
    }


def assert_invalid(config, expected_message):
    with pytest.raises(ConfigurationError) as error:
        validate_configuration(**config)

    assert "Configuration invalide" in str(error.value)
    assert expected_message in str(error.value)


def test_unknown_tournament_mode_is_rejected():
    config = valid_config()
    config["tournament_mode"] = "inconnu"

    assert_invalid(config, 'le mode de tournoi "inconnu" est inconnu')


def badminton_config(player_count=30, courts=5):
    config = valid_config(player_count=player_count)
    config["tournament_mode"] = "badminton"
    config["tournament_courts"] = courts
    return config


def test_badminton_requires_courts():
    config = badminton_config()
    config["tournament_courts"] = None

    assert_invalid(
        config,
        "le nombre de terrains est obligatoire en mode badminton.",
    )


def test_badminton_accepts_positive_court_count():
    validate_configuration(**badminton_config())


def test_badminton_does_not_require_unusual_games():
    config = badminton_config()
    config["games"] = []
    config["game_match_counts"] = {}

    validate_configuration(**config)


@pytest.mark.parametrize("courts", [0, "cinq", True])
def test_court_count_must_be_a_strictly_positive_integer(courts):
    assert_invalid(
        badminton_config(courts=courts),
        "le nombre de terrains doit être un entier strictement positif.",
    )


def test_badminton_accepts_thirty_players():
    validate_configuration(**badminton_config(player_count=30))


def test_badminton_rejects_more_than_sixty_players():
    assert_invalid(
        badminton_config(player_count=61),
        "le tournoi doit contenir au maximum 60 joueurs.",
    )


def test_jeux_insolites_keeps_its_player_limit_and_optional_courts():
    config = valid_config(player_count=28)
    config["tournament_courts"] = None

    validate_configuration(**config)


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

    assert_invalid(config, "11 matchs demandés mais 33 nécessaires.")


def test_missing_game_quotas_are_generated_automatically():
    config = valid_config()
    config["game_match_counts"] = {}

    validate_configuration(**config)


def test_limited_round_count_is_valid():
    config = valid_config()
    config["tournament_rounds"] = 5
    config["game_match_counts"] = {}

    validate_configuration(**config)


def test_invalid_round_count_is_rejected():
    config = valid_config()
    config["tournament_rounds"] = 0

    assert_invalid(config, "le nombre de manches doit être au moins 1.")


def test_non_integer_round_count_is_rejected():
    config = valid_config()
    config["tournament_rounds"] = "cinq"

    assert_invalid(config, 'le nombre de manches doit être "auto" ou un entier positif.')


def test_unknown_absent_player_is_rejected():
    config = valid_config(player_count=11)
    config["absences"] = [{"joueur": "Inconnu", "manches": [1]}]

    assert_invalid(config, 'le joueur absent "Inconnu" est inconnu.')


def test_invalid_absence_round_is_rejected():
    config = valid_config(player_count=11)
    config["absences"] = [{"joueur": "Joueur 1", "manches": [12]}]

    assert_invalid(config, "la manche 12 indiquée pour Joueur 1 n'existe pas.")


def test_forced_absences_are_allowed_to_reduce_match_count():
    config = valid_config(player_count=10)
    config["absences"] = [
        {"joueur": "Joueur 1", "manches": [1]},
        {"joueur": "Joueur 2", "manches": [1]},
        {"joueur": "Joueur 3", "manches": [1]},
    ]

    validate_configuration(**config)


def test_absences_are_rejected_when_less_than_four_players_are_available():
    config = valid_config(player_count=10)
    config["absences"] = [
        {"joueur": f"Joueur {index}", "manches": [1]}
        for index in range(1, 8)
    ]

    assert_invalid(
        config,
        "La manche 1 ne peut pas être organisée : seulement 3 joueurs sont disponibles.",
    )


def test_player_absent_for_every_round_is_rejected():
    config = valid_config(player_count=10)
    config["tournament_rounds"] = 3
    config["game_match_counts"] = {}
    config["absences"] = [{"joueur": "Joueur 1", "manches": [1, 2, 3]}]

    assert_invalid(
        config,
        "Joueur 1 est absent pendant tout le tournoi. Retirez-le plutôt de la liste des participants.",
    )


def test_too_few_players_are_rejected():
    config = valid_config(player_count=7)

    assert_invalid(config, "le tournoi doit contenir au moins 8 joueurs.")


def test_too_many_players_are_rejected():
    config = valid_config(player_count=29)

    assert_invalid(config, "le tournoi doit contenir au maximum 28 joueurs.")


@pytest.mark.parametrize("player_count", [8, 10, 11, 12, 14, 16, 28])
def test_supported_player_counts_are_valid(player_count):
    validate_configuration(**valid_config(player_count=player_count))


def test_invalid_date_is_rejected():
    config = valid_config()
    config["tournament_date"] = "04/07/2026"

    assert_invalid(config, "TOURNAMENT_DATE doit respecter le format YYYY-MM-DD.")


def test_continuous_unusual_games_accept_more_players_without_quotas():
    from validation_config import ConfigurationError, validate_configuration

    players = [f"Joueur {i}" for i in range(1, 41)]
    validate_configuration(
        players=players, games=["Kubb", "Cornhole"], game_match_counts={},
        tournament_name="Grand tournoi", tournament_date="2026-12-20",
        tournament_mode="jeux_insolites", continuous=True,
    )
    with pytest.raises(ConfigurationError, match="au maximum 28"):
        validate_configuration(
            players=players, games=["Kubb", "Cornhole"], game_match_counts={},
            tournament_name="Grand tournoi", tournament_date="2026-12-20",
            tournament_mode="jeux_insolites",
        )
