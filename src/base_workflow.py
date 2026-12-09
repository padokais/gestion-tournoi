"""
Étapes communes aux modes par manches (badminton, jeux insolites) : valider
une manche, reconstruire l'état du tournoi et ne garder que les manches jouées.
"""

from dynamic_tournament import TournamentState
from models import Tournament


def validate_current_round(
    tournament: Tournament,
    played_round_count: int,
    winners: list[int],
) -> TournamentState:
    if played_round_count >= len(tournament.rounds):
        raise ValueError("Aucune manche en attente de validation.")

    current_round = tournament.rounds[played_round_count]
    if len(winners) != len(current_round.matches):
        raise ValueError("Un résultat doit être renseigné pour chaque match.")
    if any(winner not in (1, 2) for winner in winners):
        raise ValueError("Chaque gagnant doit être Équipe A ou Équipe B.")

    for match, winner in zip(current_round.matches, winners):
        match.winner = winner

    return tournament_state(tournament, played_round_count + 1)


def tournament_state(
    tournament: Tournament,
    played_round_count: int,
) -> TournamentState:
    return TournamentState.from_tournament(
        played_tournament(tournament, played_round_count)
    )


def played_tournament(
    tournament: Tournament,
    played_round_count: int,
) -> Tournament:
    return Tournament(
        players=list(tournament.players),
        rounds=list(tournament.rounds[:played_round_count]),
        mode=tournament.mode,
        courts=tournament.courts,
        name=tournament.name,
        date=tournament.date,
        match_counts_by_round=tournament.match_counts_by_round,
        game_rules=tournament.game_rules,
        absences=tournament.absences,
        game_order=list(tournament.game_order),
        rotation=tournament.rotation,
        paused_players=list(tournament.paused_players),
        target_matches=tournament.target_matches,
    )
