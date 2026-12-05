from collections import Counter, defaultdict

from config import DEFAULT_GAME_MATCH_COUNTS, DEFAULT_GAMES


def test_games_are_assigned(tournament):
    for rnd in tournament.rounds:
        for match in rnd.matches:
            assert match.game in DEFAULT_GAMES


def test_no_duplicate_game_in_same_round(tournament):
    for rnd in tournament.rounds:
        games = [match.game for match in rnd.matches]
        assert len(games) == len(set(games))


def test_game_global_distribution(tournament):
    counter = Counter()

    for rnd in tournament.rounds:
        for match in rnd.matches:
            counter[match.game] += 1

    assert counter == DEFAULT_GAME_MATCH_COUNTS


def test_each_player_plays_all_games(tournament):
    player_games = defaultdict(set)

    for rnd in tournament.rounds:
        for match in rnd.matches:
            for player in (
                match.team1.player1,
                match.team1.player2,
                match.team2.player1,
                match.team2.player2,
            ):
                player_games[player.id].add(match.game)

    for games in player_games.values():
        assert games == set(DEFAULT_GAMES)
