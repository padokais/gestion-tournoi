import json

from openpyxl import load_workbook
import pytest

from badminton_continuous import create_continuous_tournament, record_result, start_match, waiting_players
from badminton_workflow import (
    create_badminton_tournament,
    export_played_tournament,
    generate_next_round,
    ranking_rows,
    validate_current_round,
)
from dynamic_tournament import count_partners, count_rests
from models import Player, Team
from state_persistence import tournament_from_dict, tournament_to_dict
from two_vs_one import (
    add_two_vs_one_to_round,
    continuous_two_vs_one_players,
    remove_two_vs_one_from_round,
    round_free_slot,
    solo_counts,
    suggested_solo,
    two_vs_one_match,
)
from unusual_games_workflow import ranking_rows as unusual_ranking_rows


def _eleven_players_three_courts():
    return create_badminton_tournament([f"Joueur {i}" for i in range(1, 12)], courts=3)


def test_solo_team_behaves_like_a_one_player_team():
    solo = Team(Player(5, "Eva"))
    assert solo.is_solo and solo.ids() == (5,) and str(solo) == "Eva"
    pair = Team(Player(9, "Zoé"), Player(2, "Bob"))
    assert pair.ids() == (2, 9) and not pair.is_solo


def test_badminton_round_with_three_resting_players_offers_the_free_court():
    tournament = _eleven_players_three_courts()
    rnd = tournament.rounds[0]
    assert len(rnd.matches) == 2 and len(rnd.resting_players) == 3
    assert round_free_slot(tournament, rnd) == (3, None)

    trio = list(rnd.resting_players)
    solo = suggested_solo(tournament, trio)
    match = add_two_vs_one_to_round(tournament, rnd, solo.id)

    assert match.court == 3 and match.team2 == Team(solo)
    assert rnd.resting_players == [] and len(rnd.matches) == 3
    assert round_free_slot(tournament, rnd) is None  # un seul 2 contre 1 par manche
    # Pour la rotation, les trois comptent comme « sortis » ; le joueur seul n'a pas de partenaire.
    assert all(count_rests(tournament)[player.id] == 1 for player in trio)
    assert (solo.id,) not in count_partners(tournament)


def test_two_vs_one_result_counts_for_the_three_players():
    tournament = _eleven_players_three_courts()
    rnd = tournament.rounds[0]
    solo = rnd.resting_players[0]
    add_two_vs_one_to_round(tournament, rnd, solo.id)

    validate_current_round(tournament, 0, [1, 2, 2])  # le joueur seul gagne
    rows = {row["Joueur"]: row for row in ranking_rows(tournament, 1)}

    assert sum(row["Matchs joués"] for row in rows.values()) == 11
    assert rows[solo.name]["Victoires"] == 1
    assert all(rows[player.name]["Défaites"] == 1 for player in rnd.matches[2].team1.players())


def test_next_round_rotates_after_a_two_vs_one():
    tournament = _eleven_players_three_courts()
    first = tournament.rounds[0]
    trio_ids = {player.id for player in first.resting_players}
    add_two_vs_one_to_round(tournament, first, first.resting_players[0].id)
    validate_current_round(tournament, 0, [1, 1, 1])

    generate_next_round(tournament, played_round_count=1)

    resting_ids = {player.id for player in tournament.rounds[1].resting_players}
    assert len(resting_ids) == 3 and not resting_ids & trio_ids


def test_two_vs_one_can_be_cancelled_before_validation():
    tournament = _eleven_players_three_courts()
    rnd = tournament.rounds[0]
    trio = sorted(rnd.resting_players, key=lambda player: player.id)
    add_two_vs_one_to_round(tournament, rnd, trio[0].id)

    remove_two_vs_one_from_round(rnd)

    assert rnd.resting_players == trio and len(rnd.matches) == 2 and len(rnd.teams) == 4


def test_no_offer_without_free_court_or_with_other_rest_counts():
    full = create_badminton_tournament([f"Joueur {i}" for i in range(1, 12)], courts=2)
    assert round_free_slot(full, full.rounds[0]) is None
    ten = create_badminton_tournament([f"Joueur {i}" for i in range(1, 11)], courts=3)
    assert round_free_slot(ten, ten.rounds[0]) is None


def test_suggested_solo_rotates_between_players():
    tournament = _eleven_players_three_courts()
    trio = list(tournament.rounds[0].resting_players)
    add_two_vs_one_to_round(tournament, tournament.rounds[0], trio[0].id)
    assert solo_counts(tournament)[trio[0].id] == 1
    assert suggested_solo(tournament, trio) == trio[1]


def test_two_vs_one_with_wrong_players_is_refused():
    players = [Player(i, f"J{i}") for i in range(4)]
    with pytest.raises(ValueError):
        two_vs_one_match(players, 0)
    with pytest.raises(ValueError):
        two_vs_one_match(players[:3], 99)


def test_two_vs_one_survives_save_and_excel_export(tmp_path):
    tournament = _eleven_players_three_courts()
    rnd = tournament.rounds[0]
    solo = rnd.resting_players[1]
    add_two_vs_one_to_round(tournament, rnd, solo.id)
    validate_current_round(tournament, 0, [1, 2, 1])

    restored = tournament_from_dict(json.loads(json.dumps(tournament_to_dict(tournament))))
    assert restored.rounds[0].matches[2].team2 == Team(solo)

    path = export_played_tournament(tournament, tmp_path / "deux_contre_un.xlsx")
    assert load_workbook(path)  # le fichier s'ouvre


def test_unusual_games_round_uses_a_free_workshop():
    from game_allocator import GameAllocator
    from planning_generator import PlanningGenerator

    players = [Player(i, f"Joueur {i}") for i in range(11)]
    games = ["Kubb", "Mölkky", "Palet", "Cornhole"]
    tournament = PlanningGenerator(
        players, round_count=2, game_allocator=GameAllocator(games, {game: 1 for game in games}),
    ).generate_tournament()
    tournament.game_order = games
    rnd = tournament.rounds[0]
    assert len(rnd.resting_players) == 3

    court, game = round_free_slot(tournament, rnd)
    assert court is None and game in games and game not in {match.game for match in rnd.matches[:2]}
    add_two_vs_one_to_round(tournament, rnd, rnd.resting_players[0].id)

    from unusual_games_workflow import validate_current_round as validate_unusual

    validate_unusual(tournament, 0, [1, 2, 2])
    assert sum(row["Matchs joués"] for row in unusual_ranking_rows(tournament, 1)) == 11


def test_continuous_rotation_offers_two_vs_one_for_three_waiting_players():
    players = [Player(i, f"Joueur {i}") for i in range(11)]
    tournament = create_continuous_tournament(players, courts=3)
    from badminton_continuous import free_courts, propose_match

    # Les deux premiers matchs démarrent tout seuls : il reste trois joueurs et le terrain 3.
    assert free_courts(tournament) == [3]
    trio = continuous_two_vs_one_players(tournament)
    assert trio is not None and len(trio) == 3
    assert propose_match(tournament, 3) is None

    rnd = start_match(tournament, two_vs_one_match(trio, trio[2].id, court=3))
    assert waiting_players(tournament) == []
    record_result(tournament, rnd.number, 2)
    assert len(waiting_players(tournament)) == 3

    tournament.target_matches = 1  # objectif atteint par ces trois joueurs : pas de nouveau 2 contre 1
    assert continuous_two_vs_one_players(tournament) is None
