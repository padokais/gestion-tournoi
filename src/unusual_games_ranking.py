"""
Classement des jeux insolites : points, puis difficulté du parcours, force des
partenaires (la plus faible d'abord), victoires et ordre alphabétique.
"""

from badminton_ranking import badminton_player_stats as unusual_games_player_stats
from models import Tournament


UNUSUAL_GAMES_RANKING_HEADERS = [
    "Rang",
    "Joueur",
    "Matchs joués",
    "Victoires",
    "Défaites",
    "Points",
    "Difficulté du parcours",
    "Force des partenaires",
    "Repos",
]


def unusual_games_ranking_rows(
    tournament: Tournament,
    played_round_count: int | None = None,
) -> list[dict[str, int | str]]:
    rounds = (
        tournament.rounds
        if played_round_count is None
        else tournament.rounds[:played_round_count]
    )
    stats = unusual_games_player_stats(tournament, played_round_count)
    rows = [
        {
            "Joueur": player.name,
            "Matchs joués": stats[player.id]["matches"],
            "Victoires": stats[player.id]["victories"],
            "Défaites": stats[player.id]["defeats"],
            "Points": stats[player.id]["points"],
            "Difficulté du parcours": 0,
            "Force des partenaires": 0,
            "Repos": stats[player.id]["rests"],
        }
        for player in tournament.players
    ]
    row_by_player_id = {
        player.id: row
        for player, row in zip(tournament.players, rows)
    }

    for rnd in rounds:
        for match in rnd.matches:
            team1_players = match.team1.players()
            team2_players = match.team2.players()
            for player in team1_players:
                row_by_player_id[player.id]["Force des partenaires"] += sum(
                    stats[partner.id]["points"]
                    for partner in team1_players
                    if partner.id != player.id
                )
                row_by_player_id[player.id]["Difficulté du parcours"] += sum(
                    stats[opponent.id]["points"]
                    for opponent in team2_players
                )
            for player in team2_players:
                row_by_player_id[player.id]["Force des partenaires"] += sum(
                    stats[partner.id]["points"]
                    for partner in team2_players
                    if partner.id != player.id
                )
                row_by_player_id[player.id]["Difficulté du parcours"] += sum(
                    stats[opponent.id]["points"]
                    for opponent in team1_players
                )

    ranked_rows = sorted(
        rows,
        key=lambda row: (
            -int(row["Points"]),
            -int(row["Difficulté du parcours"]),
            int(row["Force des partenaires"]),
            -int(row["Victoires"]),
            str(row["Joueur"]).casefold(),
        ),
    )
    return [
        {
            "Rang": rank,
            **row,
        }
        for rank, row in enumerate(ranked_rows, start=1)
    ]


