"""
Classement du badminton : victoires, puis difficulté du parcours (victoires des
adversaires), force des partenaires, défaites et ordre alphabétique.
"""

from collections import Counter

from models import Tournament


BADMINTON_RANKING_HEADERS = [
    "Rang",
    "Joueur",
    "Matchs joués",
    "Victoires",
    "Défaites",
    "Difficulté du parcours",
    "Force des partenaires",
    "Repos",
]


def badminton_ranking_rows(
    tournament: Tournament,
    played_round_count: int | None = None,
) -> list[dict[str, int | str]]:
    rounds = (
        tournament.rounds
        if played_round_count is None
        else tournament.rounds[:played_round_count]
    )
    stats = badminton_player_stats(tournament, played_round_count)

    rows = [
        {
            "Joueur": player.name,
            "Matchs joués": stats[player.id]["matches"],
            "Victoires": stats[player.id]["victories"],
            "Défaites": stats[player.id]["defeats"],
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
            -int(row["Victoires"]),
            -int(row["Difficulté du parcours"]),
            int(row["Force des partenaires"]),
            int(row["Défaites"]),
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


def badminton_player_stats(
    tournament: Tournament,
    played_round_count: int | None = None,
) -> dict[int, dict[str, int]]:
    rounds = (
        tournament.rounds
        if played_round_count is None
        else tournament.rounds[:played_round_count]
    )
    stats = {
        player.id: {
            "matches": 0,
            "victories": 0,
            "defeats": 0,
            "points": 0,
            "rests": 0,
        }
        for player in tournament.players
    }
    active_counts: Counter[int] = Counter()

    for rnd in rounds:
        for player in rnd.resting_players:
            stats[player.id]["rests"] += 1

        for match in rnd.matches:
            for player in match.team1.players() + match.team2.players():
                active_counts[player.id] += 1

            if match.winner not in (1, 2):
                continue

            winning_team = match.team1 if match.winner == 1 else match.team2
            losing_team = match.team2 if match.winner == 1 else match.team1
            for player in winning_team.players():
                stats[player.id]["victories"] += 1
                stats[player.id]["points"] += 1
            for player in losing_team.players():
                stats[player.id]["defeats"] += 1

    for player_id, match_count in active_counts.items():
        stats[player_id]["matches"] = match_count

    return stats
