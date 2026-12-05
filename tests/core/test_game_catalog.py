from game_catalog import catalog_game_names, formatted_game_rule, game_metadata_for


def test_catalog_contains_existing_and_new_games_with_icons():
    expected_games = {
        "Cornhole",
        "Mölkky",
        "Palet breton",
        "Bibock",
        "Jeu de la grenouille",
        "Fléchettes danoises",
        "Kubb",
        "Pétanque",
        "Fléchettes classiques",
        "Tournoi de chevalier",
        "Chamboule-tout",
        "Anneaux",
        "Tir à la corde",
        "Course en sac",
        "Lancer de précision",
    }

    assert expected_games <= set(catalog_game_names())
    for game_name in expected_games:
        metadata = game_metadata_for(game_name)
        assert metadata["id"]
        assert metadata["icon"]
        assert metadata["short_rule"]
        assert metadata["distance"]
        assert metadata["victory_condition"]


def test_validated_catalog_rules_are_preserved():
    assert game_metadata_for("Cornhole")["short_rule"] == (
        "Lancer 4 sacs à tour de rôle. Les sacs restent sur la planche "
        "jusqu'à la fin de la manche. Un sac touchant le sol avant la "
        "planche vaut 0 point. Les sacs peuvent être éjectés. "
        "Trou : 3 points ; planche : 1 point. "
        "Le score de la manche est calculé par différence."
    )
    assert game_metadata_for("Cornhole")["distance"] == "8 m"
    assert game_metadata_for("Cornhole")["victory_condition"] == (
        "Atteindre ou dépasser 21 points."
    )
    assert game_metadata_for("Mölkky")["victory_condition"] == (
        "Atteindre exactement 50 points. "
        "En cas de dépassement, le score revient à 25 points."
    )
    assert game_metadata_for("Palet breton")["distance"] == "5 m"
    assert game_metadata_for("Bibock")["victory_condition"] == (
        "Atteindre ou dépasser 16 points, "
        "ou capturer tous les bocks adverses."
    )
    assert game_metadata_for("Jeu de la grenouille")["distance"] == "2,5 m"
    assert game_metadata_for("Fléchettes danoises")["distance"] == "15 m"
    assert game_metadata_for("Fléchettes danoises")["victory_condition"] == (
        "Obtenir le meilleur score total."
    )


def test_formatted_game_rule_uses_homogeneous_sections():
    formatted = formatted_game_rule("Mölkky")

    assert "🎳 Mölkky" in formatted
    assert "Objectif :" in formatted
    assert "Déroulement :" in formatted
    assert "Distance : 4 m" in formatted
    assert "Victoire : Atteindre exactement 50 points." in formatted
