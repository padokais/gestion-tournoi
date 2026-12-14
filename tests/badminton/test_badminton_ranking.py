from badminton_ranking import BADMINTON_RANKING_HEADERS, badminton_ranking_rows
from models import Match, Player, Round, Team, Tournament


def test_badminton_ranking_uses_tiebreakers_in_expected_order():
    players = [
        Player(id=index, name=name)
        for index, name in enumerate(["Alice", "Bob", "Claire", "David"])
    ]
    tournament = Tournament(
        players=players,
        mode="badminton",
        courts=1,
        rounds=[
            Round(
                number=1,
                teams=[Team(players[0], players[1]), Team(players[2], players[3])],
                matches=[
                    Match(
                        Team(players[0], players[1]),
                        Team(players[2], players[3]),
                        game="Badminton",
                        winner=1,
                        court=1,
                    )
                ],
            ),
            Round(
                number=2,
                teams=[Team(players[0], players[2]), Team(players[1], players[3])],
                matches=[
                    Match(
                        Team(players[0], players[2]),
                        Team(players[1], players[3]),
                        game="Badminton",
                        winner=2,
                        court=1,
                    )
                ],
            ),
        ],
    )

    rows = badminton_ranking_rows(tournament)

    assert list(rows[0]) == BADMINTON_RANKING_HEADERS
    assert [row["Joueur"] for row in rows] == ["Bob", "Alice", "David", "Claire"]
    assert rows[0]["Victoires"] == 2
    assert rows[1]["Victoires"] == 1
    assert rows[1]["Difficulté du parcours"] == 50.0  # adversaires : 4 victoires en 8 matchs
    assert rows[2]["Force des partenaires"] == 50.0  # partenaires : 2 victoires en 4 matchs
    assert rows[3]["Défaites"] == 2


def test_badminton_ranking_counts_matches_and_rests():
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(5)
    ]
    tournament = Tournament(
        players=players,
        mode="badminton",
        courts=1,
        rounds=[
            Round(
                number=1,
                teams=[Team(players[0], players[1]), Team(players[2], players[3])],
                matches=[
                    Match(
                        Team(players[0], players[1]),
                        Team(players[2], players[3]),
                        game="Badminton",
                        winner=1,
                        court=1,
                    )
                ],
                resting_players=[players[4]],
            )
        ],
    )

    rows = badminton_ranking_rows(tournament)
    row_by_name = {row["Joueur"]: row for row in rows}

    assert row_by_name["Joueur 1"]["Matchs joués"] == 1
    assert row_by_name["Joueur 1"]["Victoires"] == 1
    assert row_by_name["Joueur 5"]["Matchs joués"] == 0
    assert row_by_name["Joueur 5"]["Repos"] == 1
