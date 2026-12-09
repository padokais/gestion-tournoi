import json

import pytest

from badminton_workflow import (
    generate_next_round,
    ranking_rows as badminton_ranking_rows,
    validate_current_round as validate_badminton_round,
)
from state_persistence import (
    StatePersistenceError,
    UnknownStateSchemaError,
    load_streamlit_state,
    load_streamlit_state_bytes,
    save_streamlit_state,
    state_summary_from_dict,
    streamlit_state_from_dict,
    streamlit_state_to_dict,
    unique_state_path,
)
from streamlit_config import build_streamlit_config, generate_from_streamlit_config
from unusual_games_workflow import (
    ranking_rows as unusual_games_ranking_rows,
    tournament_state as unusual_games_tournament_state,
    validate_current_round as validate_unusual_games_round,
)


def names(count):
    return "\n".join(f"Joueur {index + 1}" for index in range(count))


def unusual_configuration():
    return build_streamlit_config(
        mode="jeux_insolites",
        name="Tournoi persistant",
        tournament_date="2026-08-15",
        rounds=3,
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
        absences=[{"joueur": "Joueur 8", "manches": [3]}],
    )


def badminton_configuration():
    return build_streamlit_config(
        mode="badminton",
        name="Bad persistant",
        tournament_date="2026-08-15",
        rounds=2,
        players_text=names(10),
        courts=2,
        absences=[{"joueur": "Joueur 10", "manches": [2]}],
    )


def test_serializes_and_restores_unusual_games_after_multiple_rounds():
    configuration = unusual_configuration()
    tournament = generate_from_streamlit_config(configuration)
    validate_unusual_games_round(tournament, 0, [1, 2])
    state = validate_unusual_games_round(tournament, 1, [2, 1])
    ranking = unusual_games_ranking_rows(tournament, 2)

    payload = streamlit_state_to_dict(
        tournament=tournament,
        configuration=configuration,
        tournament_state=state,
        played_rounds=state.played_rounds,
        ranking=ranking,
        current_round=2,
        state_id="state-1",
    )
    restored = streamlit_state_from_dict(payload)

    assert restored["configuration"] == configuration
    assert restored["tournament"].mode == "jeux_insolites"
    assert restored["tournament"].absences == [{"joueur": "Joueur 8", "manches": [3]}]
    assert restored["tournament"].game_order == ["Kubb", "Spikeball", "Cornhole"]
    assert restored["tournament"].rounds[0].matches[0].winner == 1
    assert restored["tournament"].rounds[1].matches[0].winner == 2
    assert restored["ranking"] == ranking
    assert restored["tournament_state"].known_results == {(1, 1): 1, (1, 2): 2, (2, 1): 2, (2, 2): 1}
    assert restored["current_round"] == 2


def test_serializes_and_restores_badminton_with_results_and_rests():
    configuration = badminton_configuration()
    tournament = generate_from_streamlit_config(configuration)
    state = validate_badminton_round(tournament, 0, [1, 2])
    generate_next_round(tournament, 1)
    ranking = badminton_ranking_rows(tournament, 1)

    payload = streamlit_state_to_dict(
        tournament=tournament,
        configuration=configuration,
        tournament_state=state,
        played_rounds=state.played_rounds,
        ranking=ranking,
        current_round=1,
        state_id="state-2",
    )
    restored = streamlit_state_from_dict(payload)

    assert restored["tournament"].mode == "badminton"
    assert restored["tournament"].courts == 2
    assert restored["tournament"].absences == [{"joueur": "Joueur 10", "manches": [2]}]
    assert len(restored["played_rounds"]) == 1
    assert restored["played_rounds"][0].matches[0].winner == 1
    assert restored["ranking"] == ranking
    assert restored["tournament_state"].rest_counts == state.rest_counts
    assert restored["tournament_state"].partner_counts == state.partner_counts
    assert restored["tournament_state"].opponent_counts == state.opponent_counts


def test_save_creates_state_directory_and_loads_file(tmp_path):
    configuration = unusual_configuration()
    tournament = generate_from_streamlit_config(configuration)
    state = unusual_games_tournament_state(tournament, 0)
    ranking = unusual_games_ranking_rows(tournament, 0)

    output_path = save_streamlit_state(
        tournament=tournament,
        configuration=configuration,
        tournament_state=state,
        played_rounds=[],
        ranking=ranking,
        current_round=0,
        state_id="state-3",
        state_directory=tmp_path / "state",
    )
    restored = load_streamlit_state(output_path)

    assert output_path.parent == tmp_path / "state"
    assert output_path.exists()
    assert restored["configuration"] == configuration
    assert restored["ranking"] == ranking


def test_unique_state_path_does_not_overwrite_existing_file(tmp_path):
    configuration = unusual_configuration()
    first_path = unique_state_path(configuration, tmp_path)
    first_path.write_text("{}", encoding="utf-8")

    second_path = unique_state_path(configuration, tmp_path)

    assert second_path != first_path
    assert second_path.name.endswith("_2.json")


def test_state_summary_reads_metadata_without_full_restore(tmp_path):
    configuration = unusual_configuration()
    tournament = generate_from_streamlit_config(configuration)
    state = unusual_games_tournament_state(tournament, 0)
    path = save_streamlit_state(
        tournament=tournament,
        configuration=configuration,
        tournament_state=state,
        played_rounds=[],
        ranking=unusual_games_ranking_rows(tournament, 0),
        current_round=0,
        state_id="state-4",
        state_directory=tmp_path,
    )

    summary = state_summary_from_dict(json.loads(path.read_text(encoding="utf-8")))

    assert summary["name"] == "Tournoi persistant"
    assert summary["mode"] == "jeux_insolites"
    assert summary["player_count"] == 8
    assert summary["completed_rounds"] == 0


def test_invalid_json_raises_readable_error():
    with pytest.raises(StatePersistenceError, match="JSON est invalide"):
        load_streamlit_state_bytes(b"{not-json")


def test_unknown_schema_version_raises_specific_error():
    with pytest.raises(UnknownStateSchemaError, match="Version de sauvegarde inconnue"):
        streamlit_state_from_dict({"schema_version": 999})


def test_incomplete_or_incoherent_state_raises_readable_error():
    configuration = unusual_configuration()
    tournament = generate_from_streamlit_config(configuration)
    state = unusual_games_tournament_state(tournament, 0)
    payload = streamlit_state_to_dict(
        tournament=tournament,
        configuration=configuration,
        tournament_state=state,
        played_rounds=[],
        ranking=unusual_games_ranking_rows(tournament, 0),
        current_round=0,
    )
    payload["tournament"]["players"].pop()

    with pytest.raises(StatePersistenceError, match="joueur manquant"):
        streamlit_state_from_dict(json.loads(json.dumps(payload)))
