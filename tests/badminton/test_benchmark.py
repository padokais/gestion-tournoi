import pytest

from benchmark import benchmark_player_count


@pytest.mark.slow
@pytest.mark.parametrize("player_count", [8, 10, 11, 12, 14, 16, 20, 24, 28])
def test_generation_benchmark_constraints(player_count):
    result = benchmark_player_count(player_count)
    min_rests, max_rests = [
        int(value)
        for value in result.rest_distribution.split("-")
    ]

    assert result.total_time < 45
    assert result.duplicated_pairs == 0
    assert result.max_opponent_repetition <= 4
    assert max_rests - min_rests <= 1
