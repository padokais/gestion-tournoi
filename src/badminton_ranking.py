"""
Classement du badminton : victoires, puis difficulté du parcours (taux de
victoires moyen des adversaires rencontrés), force des partenaires (idem pour
les partenaires), défaites et ordre alphabétique.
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
    # Victoires et matchs cumulés des adversaires (et des partenaires) rencontrés :
    # le rapport donne leur taux de victoires moyen, comparable d'un joueur à l'autre.
    faced = {player.id: {"opponents": [0, 0], "partners": [0, 0]} for player in tournament.players}

    def meet(player, others, kind: str) -> None:
        for other in others:
            faced[player.id][kind][0] += stats[other.id]["victories"]
            faced[player.id][kind][1] += stats[other.id]["matches"]

    for rnd in rounds:
        for match in rnd.matches:
            for team, opponents in ((match.team1, match.team2), (match.team2, match.team1)):
                for player in team.players():
                    meet(player, opponents.players(), "opponents")
                    meet(player, [partner for partner in team.players() if partner.id != player.id], "partners")

    for player, row in zip(tournament.players, rows):
        row["Difficulté du parcours"] = _win_rate(*faced[player.id]["opponents"])
        row["Force des partenaires"] = _win_rate(*faced[player.id]["partners"])

    ranked_rows = sorted(
        rows,
        key=lambda row: (
            -int(row["Victoires"]),
            -float(row["Difficulté du parcours"]),
            float(row["Force des partenaires"]),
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


def _win_rate(victories: int, matches: int) -> float:
    """Pourcentage de victoires, à une décimale (0 sans match)."""
    return round(100 * victories / matches, 1) if matches else 0.0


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
