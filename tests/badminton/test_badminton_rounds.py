import pytest

from badminton_rounds import (
    MAXIMUM_PLAY_TIME,
    MINIMAL_DURATION,
    badminton_round_plan,
)


def test_minimal_duration_for_22_players_and_5_courts():
    plan = badminton_round_plan(22, 5, MINIMAL_DURATION)

    assert plan.round_count == 3
    assert plan.matches_per_player == 2
    assert plan.rests_per_player == 1
    assert plan.total_matches == 11
    assert plan.matches_by_round == [5, 5, 1]
    assert plan.unused_court_slots == 4


def test_maximum_play_time_for_22_players_and_5_courts():
    plan = badminton_round_plan(22, 5, MAXIMUM_PLAY_TIME)

    assert plan.round_count == 11
    assert plan.matches_per_player == 10
    assert plan.rests_per_player == 1
    assert plan.total_matches == 55
    assert set(plan.matches_by_round) == {5}
    assert plan.unused_court_slots == 0


@pytest.mark.parametrize(
    ("player_count", "court_count", "expected_rounds", "expected_matches"),
    [
        (8, 2, 1, 1),
        (12, 3, 1, 1),
        (16, 4, 1, 1),
        (20, 5, 1, 1),
    ],
)
def test_maximum_play_time_for_multiple_of_4(
    player_count,
    court_count,
    expected_rounds,
    expected_matches,
):
    plan = badminton_round_plan(player_count, court_count, MAXIMUM_PLAY_TIME)

    assert plan.round_count == expected_rounds
    assert plan.matches_per_player == expected_matches
    assert plan.rests_per_player == 0


def test_automatic_rounds_for_non_multiple_of_4():
    plan = badminton_round_plan(30, 5, MAXIMUM_PLAY_TIME)

    assert plan.round_count == 3
    assert plan.matches_per_player == 2
    assert plan.rests_per_player == 1
    assert plan.total_matches == 15


def test_more_courts_than_possible_matches_are_counted_as_unused():
    plan = badminton_round_plan(8, 5, MINIMAL_DURATION)

    assert plan.round_count == 1
    assert plan.total_matches == 2
    assert plan.matches_by_round == [2]
    assert plan.unused_court_slots == 3
