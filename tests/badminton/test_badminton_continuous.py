from collections import Counter

import pytest

from badminton_continuous import (
    CONTINUOUS_ROTATION,
    cancel_match,
    create_continuous_tournament,
    estimated_level_text,
    estimated_levels,
    FINAL_PHASE_WAIT,
    extra_match_player_count,
    final_phase_options,
    final_phase_progress,
    final_round_plan,
    in_final_phase,
    leave_final_phase,
    start_final_phase,
    start_final_round,
    finished_rounds,
    free_courts,
    launch_wait_reason,
    ongoing_matches,
    propose_match,
    record_result,
    remaining_matches_to_target,
    set_target,
    start_match,
    player_levels,
    started_match_counts,
    target_options,
    target_reached,
    waiting_players,
)
from badminton_workflow import continuous_ranking_rows, export_continuous_tournament
from models import Match, Player, Round, Team, Tournament
from state_persistence import tournament_from_dict, tournament_to_dict


def _players(count: int) -> list[Player]:
    return [
        Player(id=index, name=f"Joueur {index + 1}", level=index % 3 + 1)
        for index in range(count)
    ]


def _finish_and_replace(tournament, court: int, winner: int = 1) -> None:
    record_result(tournament, ongoing_matches(tournament)[court].number, winner)
    start_match(tournament, propose_match(tournament, court))


def test_first_wave_fills_every_court_and_queues_the_others():
    tournament = create_continuous_tournament(_players(30), courts=5)

    assert tournament.rotation == CONTINUOUS_ROTATION
    assert len(tournament.rounds) == 5
    assert sorted(ongoing_matches(tournament)) == [1, 2, 3, 4, 5]
    assert free_courts(tournament) == []
    assert len(waiting_players(tournament)) == 10


def test_freed_court_gets_players_who_waited_and_finishers_go_last():
    tournament = create_continuous_tournament(_players(30), courts=5)
    waiting_ids = {player.id for player in waiting_players(tournament)}
    first_match = ongoing_matches(tournament)[3]
    finisher_ids = set(first_match.matches[0].team1.ids() + first_match.matches[0].team2.ids())

    record_result(tournament, first_match.number, 2)
    assert free_courts(tournament) == [3]
    proposal = propose_match(tournament, 3)
    proposed_ids = set(proposal.team1.ids() + proposal.team2.ids())

    assert proposal.court == 3
    assert proposed_ids <= waiting_ids
    assert set(player.id for player in waiting_players(tournament)[-4:]) == finisher_ids


def test_match_counts_stay_balanced_over_a_long_session():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for step in range(60):
        _finish_and_replace(tournament, step % 5 + 1, winner=step % 2 + 1)

    counts = started_match_counts(tournament)
    assert max(counts.values()) - min(counts[player.id] for player in tournament.players) <= 1


def test_partners_are_rarely_repeated():
    import random

    random.seed(0)  # le tirage du 1er tour utilise le hasard global
    tournament = create_continuous_tournament(_players(30), courts=5)
    for step in range(25):
        _finish_and_replace(tournament, step % 5 + 1)

    partners = Counter(
        team.ids()
        for rnd in tournament.rounds
        for team in (rnd.matches[0].team1, rnd.matches[0].team2)
    )
    # Les niveaux égaux passent avant : une paire peut, rarement, se reformer.
    assert max(partners.values()) <= 2
    assert sum(count - 1 for count in partners.values()) <= 2


def test_each_team_pairs_a_winner_with_a_loser():
    tournament = create_continuous_tournament(_players(8), courts=2)
    winners = set()
    for court, rnd in list(ongoing_matches(tournament).items()):
        record_result(tournament, rnd.number, court % 2 + 1)
        winning_team = rnd.matches[0].team1 if court % 2 == 0 else rnd.matches[0].team2
        winners |= set(winning_team.ids())

    for court in free_courts(tournament):
        proposal = propose_match(tournament, court)
        for team in (proposal.team1, proposal.team2):
            assert len(winners & set(team.ids())) == 1
        start_match(tournament, proposal)


def test_players_leaving_the_same_match_are_split_up():
    # Trois terrains libérés en même temps : 12 joueurs sortent de 3 matchs.
    # Un groupe de 4 réunit forcément 2 joueurs d'un même match, pas davantage.
    tournament = create_continuous_tournament(_players(12), courts=3)
    previous = {}
    for rnd in list(ongoing_matches(tournament).values()):
        ids = rnd.matches[0].team1.ids() + rnd.matches[0].team2.ids()
        previous.update({player_id: set(ids) for player_id in ids})
        record_result(tournament, rnd.number, 1)

    proposal = propose_match(tournament, 1)
    ids = proposal.team1.ids() + proposal.team2.ids()
    reunions = sum(1 for index, first in enumerate(ids) for second in ids[index + 1:] if second in previous[first])
    assert reunions == 1


def test_small_tournaments_wait_for_every_match_to_finish():
    tournament = create_continuous_tournament(_players(16), courts=4)
    for rnd in list(ongoing_matches(tournament).values())[:-1]:
        record_result(tournament, rnd.number, 1)
        assert launch_wait_reason(tournament) == "en attente de la fin des autres matchs"
    last = next(iter(ongoing_matches(tournament).values()))
    record_result(tournament, last.number, 1)
    assert launch_wait_reason(tournament) is None


def test_bigger_tournaments_wait_for_ten_ready_players():
    tournament = create_continuous_tournament(_players(24), courts=5)
    assert len(waiting_players(tournament)) == 4
    first = next(iter(ongoing_matches(tournament).values()))
    record_result(tournament, first.number, 1)
    assert launch_wait_reason(tournament) == "en attente : 8/10 joueurs prêts"
    second = next(iter(ongoing_matches(tournament).values()))
    record_result(tournament, second.number, 1)
    assert launch_wait_reason(tournament) is None


def _simulated_day(player_count: int, courts: int, target: int = 8):
    """Tournoi complet jusqu'à l'objectif ; les terrains attendent si le brassage l'exige."""
    import random

    rng = random.Random(player_count)
    random.seed(player_count)  # le tirage du 1er tour utilise le hasard global
    tournament = create_continuous_tournament(_players(player_count), courts=courts)
    set_target(tournament, target)
    launched = []
    while not target_reached(tournament):
        # Les matchs durent à peu près autant : l'un des deux plus anciens se termine.
        oldest = sorted(ongoing_matches(tournament).values(), key=lambda rnd: rnd.number)[:2]
        if oldest:
            record_result(tournament, rng.choice(oldest).number, rng.choice([1, 2]))
        for court in free_courts(tournament):
            if ongoing_matches(tournament) and launch_wait_reason(tournament) is not None:
                break
            proposal = propose_match(tournament, court)
            if proposal is not None:
                launched.append(start_match(tournament, proposal))
    return tournament, launched


@pytest.mark.parametrize("player_count, courts", [(16, 4), (20, 5), (24, 5), (28, 5), (36, 5)])
def test_players_are_well_mixed_over_a_whole_day(player_count, courts):
    tournament, launched = _simulated_day(player_count, courts)
    counts = started_match_counts(tournament)
    assert {counts[player.id] for player in tournament.players} == {8}

    previous: dict[int, set[int]] = {}
    reunions = transitions = 0
    for rnd in launched:
        ids = rnd.matches[0].team1.ids() + rnd.matches[0].team2.ids()
        for player_id in ids:
            if player_id in previous:
                transitions += 1
                reunions += bool(previous[player_id] & set(ids))
            previous[player_id] = set(ids) - {player_id}
    partners = Counter(
        team.ids() for rnd in tournament.rounds for team in (rnd.matches[0].team1, rnd.matches[0].team2)
    )
    # Les niveaux égaux passent avant le brassage : presque tous les matchs
    # à niveaux égaux, et peu de joueurs retrouvent quelqu'un de leur match précédent.
    level_ties = sum(
        sum(p.level for p in rnd.matches[0].team1.players()) == sum(p.level for p in rnd.matches[0].team2.players())
        for rnd in launched
    )
    assert level_ties / len(launched) > 0.85
    assert reunions / transitions < 0.25
    assert max(partners.values()) <= 2


def test_players_without_level_follow_their_results():
    # Paul (sans niveau) gagne avec des débutants contre des intermédiaires ; Hugo, confirmé
    # saisi, perd tout : seul l'inconnu bouge.
    players = [Player(id=0, name="Paul"), Player(id=1, name="Hugo", level=3)] + [
        Player(id=index, name=f"Joueur {index}", level=1 if index < 5 else 2) for index in range(2, 8)
    ]
    by_id = {player.id: player for player in players}
    played = [((0, 2), (5, 6), 1), ((0, 3), (6, 7), 1), ((0, 4), (5, 7), 1), ((1, 5), (6, 7), 2), ((1, 6), (5, 7), 2)]
    rounds = [
        Round(number, matches=[Match(Team(*(by_id[i] for i in team1)), Team(*(by_id[i] for i in team2)),
                                     game="Badminton", winner=winner, court=1)])
        for number, (team1, team2, winner) in enumerate(played, start=1)
    ]
    tournament = Tournament(players=players, rounds=rounds, mode="badminton", rotation=CONTINUOUS_ROTATION)

    levels = player_levels(tournament)
    assert levels[0] == 3 and levels[1] == 3
    assert [(player.name, level) for player, level in estimated_levels(tournament)] == [("Paul", 3)]
    assert estimated_level_text(3) == "↑ confirmé" and estimated_level_text(1) == "↓ débutant"
    assert estimated_level_text(2) == "intermédiaire"


def test_known_levels_give_no_estimate():
    tournament = create_continuous_tournament(_players(8), courts=2)
    assert estimated_levels(tournament) == []
    assert player_levels(tournament) == {player.id: player.level for player in tournament.players}


def test_mixed_teams_avoid_two_men_against_two_women():
    genders = ["H", "H", "F", "F"] * 3
    players = [Player(id=index, name=f"Joueur {index + 1}", level=2, gender=gender) for index, gender in enumerate(genders)]
    tournament = create_continuous_tournament(players, courts=3)
    for rnd in tournament.rounds:
        match = rnd.matches[0]
        assert {"".join(sorted(p.gender for p in team.players())) for team in (match.team1, match.team2)} != {"FF", "HH"}
    for rnd in list(ongoing_matches(tournament).values()):
        record_result(tournament, rnd.number, 1)

    proposal = propose_match(tournament, 1)
    compositions = ["".join(sorted(p.gender for p in team.players())) for team in (proposal.team1, proposal.team2)]
    assert compositions == ["FH", "FH"]


def test_paused_players_are_never_proposed():
    tournament = create_continuous_tournament(_players(30), courts=5)
    paused = [player.id for player in waiting_players(tournament)[:3]]
    tournament.paused_players = paused

    for step in range(10):
        _finish_and_replace(tournament, step % 5 + 1)

    played_ids = {
        player_id
        for rnd in tournament.rounds
        for team in (rnd.matches[0].team1, rnd.matches[0].team2)
        for player_id in team.ids()
    }
    assert not played_ids & set(paused)


def test_free_courts_receive_disjoint_proposals():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for court in (1, 2):
        record_result(tournament, ongoing_matches(tournament)[court].number, 1)

    first = propose_match(tournament, 1)
    first_ids = set(first.team1.ids() + first.team2.ids())
    second = propose_match(tournament, 2, excluded_ids=first_ids)

    assert not first_ids & set(second.team1.ids() + second.team2.ids())


def test_start_match_rejects_busy_court_and_busy_players():
    tournament = create_continuous_tournament(_players(30), courts=5)
    busy_match = ongoing_matches(tournament)[1].matches[0]
    queue = waiting_players(tournament)

    with pytest.raises(ValueError, match="n'est pas libre"):
        start_match(tournament, Match(Team(queue[0], queue[1]), Team(queue[2], queue[3]), court=1))

    record_result(tournament, ongoing_matches(tournament)[2].number, 1)
    with pytest.raises(ValueError, match="déjà sur un terrain"):
        start_match(
            tournament,
            Match(Team(busy_match.team1.player1, queue[1]), Team(queue[2], queue[3]), court=2),
        )


def test_cancel_returns_players_to_queue_and_keeps_numbers_unique():
    tournament = create_continuous_tournament(_players(30), courts=5)
    record_result(tournament, ongoing_matches(tournament)[1].number, 1)
    cancelled = ongoing_matches(tournament)[2]
    cancel_match(tournament, cancelled.number)

    assert sorted(free_courts(tournament)) == [1, 2]
    start_match(tournament, propose_match(tournament, 2))
    numbers = [rnd.number for rnd in tournament.rounds]
    assert len(numbers) == len(set(numbers))

    with pytest.raises(ValueError, match="terminé"):
        cancel_match(tournament, finished_rounds(tournament)[0].number)


def test_ranking_counts_only_finished_matches(tmp_path):
    tournament = create_continuous_tournament(_players(30), courts=5)
    record_result(tournament, ongoing_matches(tournament)[1].number, 1)

    rows = continuous_ranking_rows(tournament)
    assert sum(row["Matchs joués"] for row in rows) == 4
    assert sum(row["Victoires"] for row in rows) == 2
    assert "Repos" not in rows[0]

    output_path = export_continuous_tournament(tournament, tmp_path / "continu.xlsx")
    assert output_path.exists()


def test_rotation_and_pauses_survive_a_save():
    tournament = create_continuous_tournament(_players(30), courts=5)
    tournament.paused_players = [4, 7]

    restored = tournament_from_dict(tournament_to_dict(tournament))

    assert restored.rotation == CONTINUOUS_ROTATION
    assert restored.paused_players == [4, 7]
    assert [player.level for player in restored.players] == [
        player.level for player in tournament.players
    ]


def test_target_finishes_everyone_on_the_same_match_count():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for step in range(17):
        _finish_and_replace(tournament, step % 5 + 1, winner=step % 2 + 1)

    target = target_options(tournament, count=1)[0]["target"]
    assert target % 2 == 0
    set_target(tournament, target)
    while not target_reached(tournament):
        for court, rnd in list(ongoing_matches(tournament).items()):
            record_result(tournament, rnd.number, 1)
        for court in free_courts(tournament):
            proposal = propose_match(tournament, court)
            if proposal is not None:
                start_match(tournament, proposal)

    counts = started_match_counts(tournament)
    assert {counts[player.id] for player in tournament.players} == {target}
    assert remaining_matches_to_target(tournament) == 0


def test_target_ignores_paused_players():
    tournament = create_continuous_tournament(_players(30), courts=5)
    tournament.paused_players = [player.id for player in waiting_players(tournament)[:2]]
    set_target(tournament, 1)
    assert remaining_matches_to_target(tournament) == 2
    assert all(
        player.id not in tournament.paused_players
        for player in waiting_players(tournament)
    )


def test_target_survives_a_save():
    tournament = create_continuous_tournament(_players(30), courts=5)
    set_target(tournament, 2)

    assert tournament_from_dict(tournament_to_dict(tournament)).target_matches == 2


def test_odd_target_uses_the_fewest_extra_matches():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for court in range(1, 6):
        record_result(tournament, ongoing_matches(tournament)[court].number, 1)
    set_target(tournament, 1)

    assert extra_match_player_count(tournament) == 2
    while not target_reached(tournament):
        for court in free_courts(tournament):
            proposal = propose_match(tournament, court)
            if proposal is not None:
                start_match(tournament, proposal)
        for rnd in list(ongoing_matches(tournament).values()):
            record_result(tournament, rnd.number, 1)

    counts = Counter(started_match_counts(tournament)[player.id] for player in tournament.players)
    assert counts == {1: 28, 2: 2}


def test_target_rejects_a_value_below_matches_already_played():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for step in range(15):
        _finish_and_replace(tournament, step % 5 + 1)

    with pytest.raises(ValueError, match="dépassé"):
        set_target(tournament, 1)


def test_target_options_only_offer_perfect_equality():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for step in range(13):
        _finish_and_replace(tournament, step % 5 + 1)

    options = target_options(tournament)
    counts = started_match_counts(tournament)
    assert len(options) == 3
    assert options[0]["target"] >= max(counts.values())
    for option in options:
        assert option["extra_players"] == 0
        assert option["target"] % 2 == 0
        missing = sum(option["target"] - counts[player.id] for player in tournament.players)
        assert option["remaining_matches"] * 4 == missing


def test_target_options_announce_extra_players_when_equality_is_impossible():
    tournament = create_continuous_tournament(_players(30), courts=5)
    for court in range(1, 6):
        record_result(tournament, ongoing_matches(tournament)[court].number, 1)
    played = started_match_counts(tournament)
    # 28 joueurs actifs : le total manquant reste impair de 2 pour tout objectif.
    tournament.paused_players = [
        player.id for player in tournament.players if played[player.id] == 1
    ][:2]

    options = target_options(tournament)

    assert [option["target"] for option in options] == [1, 2, 3]
    assert all(option["extra_players"] == 2 for option in options)
    assert options[0]["remaining_matches"] == 3


def test_match_durations_give_an_end_estimate(monkeypatch):
    import badminton_continuous
    from badminton_continuous import average_match_minutes, estimated_minutes

    clock = iter(range(0, 100_000, 600))  # chaque appel avance de 10 minutes
    monkeypatch.setattr(badminton_continuous.time, "time", lambda: next(clock))
    tournament = create_continuous_tournament(_players(30), courts=5)
    assert average_match_minutes(tournament) is None
    assert estimated_minutes(tournament, 10) is None

    _finish_and_replace(tournament, 1)
    assert average_match_minutes(tournament) == 10
    assert estimated_minutes(tournament, 12) == 30  # 3 vagues de 5 terrains

    first = finished_rounds(tournament)[0]
    record_result(tournament, first.number, 2)  # correction : la durée ne change pas
    assert average_match_minutes(tournament) == 10
    restored = tournament_from_dict(tournament_to_dict(tournament))
    assert average_match_minutes(restored) == 10


def test_player_history_lists_partners_opponents_and_results():
    from continuous_ui import player_history_rows

    tournament = create_continuous_tournament(_players(30), courts=5)
    first = ongoing_matches(tournament)[1]
    player = first.matches[0].team1.player1
    record_result(tournament, first.number, 1)

    rows = player_history_rows(tournament, player.id)
    assert rows[0]["Résultat"] == "Gagné"
    assert rows[0]["Partenaire"] == first.matches[0].team1.player2.name
    assert rows[0]["Lieu"] == "Terrain 1"


def _play_to_equality(player_count: int, courts: int, target: int):
    import random

    random.seed(player_count)
    rng = random.Random(player_count)
    tournament = create_continuous_tournament(_players(player_count), courts=courts)
    set_target(tournament, target)
    while not target_reached(tournament):
        for rnd in list(ongoing_matches(tournament).values()):
            record_result(tournament, rnd.number, rng.choice([1, 2]))
        for court in free_courts(tournament):
            proposal = propose_match(tournament, court)
            if proposal is not None:
                start_match(tournament, proposal)
    return tournament


def test_final_round_groups_neighbours_in_the_ranking(monkeypatch):
    import badminton_continuous

    tournament = _play_to_equality(20, courts=5, target=2)
    order = [player.name for player in reversed(tournament.players)]
    monkeypatch.setattr(badminton_continuous, "_ranking_names", lambda _tournament: order)
    rounds = start_final_phase(tournament, 1)
    rank = {name: index + 1 for index, name in enumerate(order)}
    teams = [
        tuple(sorted(rank[player.name] for player in team.players()) for team in (match.team1, match.team2))
        for match in (rnd.matches[0] for rnd in rounds)
    ]
    # 20 joueurs : deux groupes de 8 (1+8 contre 2+7, 3+6 contre 4+5) puis un reste de 4.
    assert teams == [
        ([1, 8], [2, 7]), ([3, 6], [4, 5]),
        ([9, 16], [10, 15]), ([11, 14], [12, 13]),
        ([17, 20], [18, 19]),
    ]
    assert [rnd.matches[0].court for rnd in rounds] == [1, 2, 3, 4, 5]


def test_final_phase_plays_whole_rounds_until_equality():
    tournament = _play_to_equality(28, courts=5, target=4)
    assert [option["matches"] for option in final_phase_options(tournament)] == [1, 2, 3, 4, 5]
    rounds = start_final_phase(tournament, 5)
    assert in_final_phase(tournament) and len(rounds) == 5
    assert final_phase_progress(tournament) == (1, 7)

    record_result(tournament, rounds[0].number, 1)
    # Les groupes dépendent du classement : on attend la fin de toute la manche.
    assert launch_wait_reason(tournament) == FINAL_PHASE_WAIT
    assert propose_match(tournament, rounds[0].matches[0].court) is None
    assert final_round_plan(tournament) == []

    while not target_reached(tournament):
        for rnd in list(ongoing_matches(tournament).values()):
            record_result(tournament, rnd.number, 1)
        start_final_round(tournament)
    assert set(started_match_counts(tournament).values()) == {9}
    assert final_phase_progress(tournament) == (7, 7)
    assert tournament.closed  # la phase finale termine le tournoi

    leave_final_phase(tournament)
    assert not in_final_phase(tournament) and tournament.target_matches is None


def test_final_phase_only_offers_equal_endings():
    # 26 joueurs : un match de plus chacun ferait 26 places, pas un multiple de 4.
    tournament = _play_to_equality(26, courts=5, target=2)
    assert [option["matches"] for option in final_phase_options(tournament)] == [2, 4]


def test_final_phase_is_saved():
    tournament = _play_to_equality(8, courts=2, target=1)
    start_final_phase(tournament, 2)
    tournament.closed = True
    restored = tournament_from_dict(tournament_to_dict(tournament))
    assert (restored.final_phase_from, restored.final_phase_first_match, restored.closed) == (1, 3, True)
    assert in_final_phase(restored)
