import pytest

from streamlit_config import (
    build_streamlit_config,
    configuration_to_yaml,
    generate_from_streamlit_config,
    streamlit_output_filename,
)
from validation_config import ConfigurationError


def names(count):
    return "\n".join(f"Joueur {index + 1}" for index in range(count))


def test_builds_unusual_games_configuration_with_automatic_quotas():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds="auto",
        players_text=names(8),
        games_text="Kubb\nCornhole",
    )

    assert configuration.round_count is None
    assert configuration.players == [f"Joueur {index + 1}" for index in range(8)]
    assert configuration.games == ["Kubb", "Cornhole"]
    assert configuration.game_match_counts == {
        "Kubb": 7,
        "Cornhole": 7,
    }
    assert configuration.game_rules["Kubb"]["distance"] == "Terrain 5 x 8 m"


def test_builds_unusual_games_configuration_from_catalog_selection_in_order():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(8),
        selected_games=["Mölkky", "Cornhole", "Kubb"],
    )

    assert configuration.games == ["Mölkky", "Cornhole", "Kubb"]
    assert list(configuration.game_match_counts) == ["Mölkky", "Cornhole", "Kubb"]
    assert configuration.game_rules["Mölkky"]["victory_condition"].startswith(
        "Atteindre exactement 50 points"
    )


def test_builds_unusual_games_configuration_with_custom_game():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(8),
        selected_games=["Cornhole"],
        custom_games=[
            {
                "nom": "Spikeball",
                "regle": "Faire rebondir la balle sur le filet.",
                "distance": "Terrain libre",
                "condition_victoire": "Première équipe à 21 points.",
            }
        ],
    )

    assert configuration.games == ["Cornhole", "Spikeball"]
    assert configuration.game_rules["Spikeball"]["name"] == "Spikeball"
    assert configuration.game_rules["Spikeball"]["short_rule"] == (
        "Faire rebondir la balle sur le filet."
    )
    assert configuration.game_rules["Spikeball"]["distance"] == "Terrain libre"
    assert configuration.game_rules["Spikeball"]["victory_condition"] == (
        "Première équipe à 21 points."
    )


def test_builds_unusual_games_configuration_from_ordered_mixed_games():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(8),
        ordered_games=[
            {"id": "catalog:Kubb", "type": "catalog", "nom": "Kubb"},
            {
                "id": "custom:1",
                "type": "custom",
                "nom": "Spikeball",
                "regle": "Faire rebondir la balle sur le filet.",
                "distance": "Terrain libre",
                "condition_victoire": "Première équipe à 21 points.",
            },
            {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        ],
    )

    assert configuration.games == ["Kubb", "Spikeball", "Cornhole"]
    assert list(configuration.game_match_counts) == ["Kubb", "Spikeball", "Cornhole"]
    assert configuration.game_match_counts == {
        "Kubb": 2,
        "Spikeball": 1,
        "Cornhole": 1,
    }
    assert configuration.game_rules["Spikeball"]["short_rule"].startswith(
        "Faire rebondir"
    )


def test_builds_badminton_configuration_without_games():
    configuration = build_streamlit_config(
        mode="badminton",
        name="Badminton test",
        tournament_date="2026-08-15",
        rounds=10,
        players_text=names(30),
        games_text="Ce jeu doit être ignoré",
        courts=5,
    )

    assert configuration.round_count == 10
    assert configuration.games == []
    assert configuration.game_match_counts == {}
    assert configuration.courts == 5
    assert configuration.badminton_round_strategy is None


def test_builds_badminton_configuration_with_maximum_play_time_strategy():
    configuration = build_streamlit_config(
        mode="badminton",
        name="Badminton test",
        tournament_date="2026-08-15",
        rounds="auto",
        players_text=names(22),
        courts=5,
        badminton_round_strategy="temps_de_jeu_maximal",
    )

    assert configuration.round_count == 11
    assert configuration.badminton_round_strategy == "temps_de_jeu_maximal"


def test_builds_badminton_configuration_with_minimal_duration_strategy():
    configuration = build_streamlit_config(
        mode="badminton",
        name="Badminton test",
        tournament_date="2026-08-15",
        rounds="auto",
        players_text=names(22),
        courts=5,
        badminton_round_strategy="duree_minimale",
    )

    assert configuration.round_count == 3
    assert configuration.badminton_round_strategy == "duree_minimale"
    assert configuration.badminton_matches_by_round == [5, 5, 1]


@pytest.mark.parametrize(
    ("mode", "player_count", "courts", "expected"),
    [
        ("jeux_insolites", 29, None, "au maximum 28 joueurs"),
        ("badminton", 61, 5, "au maximum 60 joueurs"),
    ],
)
def test_streamlit_configuration_enforces_player_limits(
    mode,
    player_count,
    courts,
    expected,
):
    with pytest.raises(ConfigurationError, match=expected):
        build_streamlit_config(
            mode=mode,
            name="Tournoi test",
            tournament_date="2026-08-15",
            rounds="auto",
            players_text=names(player_count),
            games_text="Kubb",
            courts=courts,
        )


def test_streamlit_configuration_rejects_duplicates_and_empty_names():
    with pytest.raises(ConfigurationError) as error:
        build_streamlit_config(
            mode="badminton",
            name="Badminton test",
            tournament_date="2026-08-15",
            rounds="auto",
            players_text=(
                "Alice\nBob\nClaire\nDavid\nEmma\nFarid\nGina\n\nAlice"
            ),
            courts=2,
        )

    assert 'le joueur "Alice" est présent plusieurs fois' in str(error.value)
    assert "les noms des joueurs ne doivent pas être vides" in str(error.value)


def test_generates_tournament_from_streamlit_configuration():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi personnalisé",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(8),
        games_text="Kubb\nCornhole",
    )

    tournament = generate_from_streamlit_config(configuration)

    assert tournament.name == "Tournoi personnalisé"
    assert tournament.date == "2026-08-15"
    assert tournament.game_order == ["Kubb", "Cornhole"]
    assert len(tournament.rounds) == 2
    assert {
        match.game
        for rnd in tournament.rounds
        for match in rnd.matches
    } == {"Kubb", "Cornhole"}
    assert tournament.game_rules["Kubb"]["name"] == "Kubb"


def test_generates_tournament_with_streamlit_absence():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi personnalisé",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(10),
        selected_games=["Kubb", "Cornhole"],
        absences=[{"joueur": "Joueur 1", "manches": [1]}],
    )

    tournament = generate_from_streamlit_config(configuration)

    assert configuration.absences == [{"joueur": "Joueur 1", "manches": [1]}]
    assert "Joueur 1" not in [
        player.name
        for player in tournament.rounds[0].resting_players
    ]
    assert "Joueur 1" in [
        player.name
        for player in tournament.rounds[0].absent_players
    ]


def test_generates_badminton_tournament_with_planned_first_round_size():
    configuration = build_streamlit_config(
        mode="badminton",
        name="Badminton test",
        tournament_date="2026-08-15",
        rounds="auto",
        players_text=names(22),
        courts=5,
        badminton_round_strategy="duree_minimale",
    )

    tournament = generate_from_streamlit_config(configuration)

    assert tournament.match_counts_by_round == [5, 5, 1]
    assert len(tournament.rounds[0].matches) == 5


def test_exports_current_configuration_as_yaml():
    configuration = build_streamlit_config(
        mode="badminton",
        name="Badminton test",
        tournament_date="2026-08-15",
        rounds="auto",
        players_text=names(8),
        courts=2,
    )

    yaml_content = configuration_to_yaml(configuration)

    assert "mode: badminton" in yaml_content
    assert "terrains: 2" in yaml_content
    assert "manches: 1" in yaml_content
    assert "jeux:" not in yaml_content
    assert streamlit_output_filename(configuration) == (
        "Badminton_test_8_joueurs_2026-08-15.xlsx"
    )


def test_exports_unusual_games_configuration_with_rules_and_absences_as_yaml():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(10),
        selected_games=["Cornhole"],
        custom_games=[
            {
                "nom": "Spikeball",
                "regle": "Faire rebondir la balle sur le filet.",
                "distance": "Terrain libre",
                "condition_victoire": "Première équipe à 21 points.",
            }
        ],
        absences=[{"joueur": "Joueur 2", "manches": [1]}],
    )

    yaml_content = configuration_to_yaml(configuration)

    assert "nom: Cornhole" in yaml_content
    assert "nom: Spikeball" in yaml_content
    assert "Faire rebondir la balle" in yaml_content
    assert "condition_victoire: Première équipe à 21 points." in yaml_content
    assert "contraintes:" in yaml_content
    assert "joueur: Joueur 2" in yaml_content


def test_exports_unusual_games_yaml_preserves_ordered_games():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(8),
        ordered_games=[
            {"id": "catalog:Kubb", "type": "catalog", "nom": "Kubb"},
            {
                "id": "custom:1",
                "type": "custom",
                "nom": "Spikeball",
                "regle": "Faire rebondir la balle sur le filet.",
            },
            {"id": "catalog:Cornhole", "type": "catalog", "nom": "Cornhole"},
        ],
    )

    yaml_content = configuration_to_yaml(configuration)

    assert yaml_content.index("nom: Kubb") < yaml_content.index("nom: Spikeball")
    assert yaml_content.index("nom: Spikeball") < yaml_content.index("nom: Cornhole")


def test_exports_custom_game_icon_and_flow_as_yaml():
    configuration = build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi test",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(8),
        ordered_games=[
            {
                "id": "custom:1",
                "type": "custom",
                "icone": "⚪",
                "nom": "Pétanque maison",
                "regle": "Placer les boules au plus près.",
                "deroulement": "Chaque équipe lance ses boules à tour de rôle.",
                "distance": "Selon le terrain",
                "condition_victoire": "Meilleur score.",
            },
        ],
    )

    yaml_content = configuration_to_yaml(configuration)

    assert "icone: ⚪" in yaml_content
    assert "deroulement: Chaque équipe lance ses boules à tour de rôle." in yaml_content
    assert "condition_victoire: Meilleur score." in yaml_content


def test_player_genders_are_read_saved_and_exported():
    from state_persistence import configuration_from_dict, configuration_to_dict, player_from_dict, player_to_dict

    players_text = "David;confirmé;H\nEmma;F\nZoé;débutant\nAlex\n" + names(4)
    configuration = build_streamlit_config(
        mode="badminton",
        name="Mixte",
        tournament_date="2026-12-13",
        rounds=None,
        players_text=players_text,
        courts=2,
        badminton_rotation="continue",
    )
    assert configuration.players[:4] == ["David", "Emma", "Zoé", "Alex"]
    assert configuration.player_levels == {"David": 3, "Zoé": 1}
    assert configuration.player_genders == {"David": "H", "Emma": "F"}
    assert configuration_from_dict(configuration_to_dict(configuration)) == configuration
    assert "David;confirmé;H" in configuration_to_yaml(configuration)
    assert "Emma;F" in configuration_to_yaml(configuration)

    tournament = generate_from_streamlit_config(configuration)
    david = next(player for player in tournament.players if player.name == "David")
    assert david.gender == "H" and player_from_dict(player_to_dict(david)) == david


def test_unknown_level_can_be_written_in_the_list():
    from streamlit_config import parse_players

    names_, levels, genders = parse_players("Hugo;inconnu;H\nPaul;Inconnu\nZoé;débutant")
    assert names_ == ["Hugo", "Paul", "Zoé"]
    assert levels == {"Zoé": 1} and genders == {"Hugo": "H"}
