from pathlib import Path

from dynamic_tournament import TournamentState
from excel_export import ExcelExporter
from models import Tournament
from unusual_games_ranking import unusual_games_ranking_rows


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


def ranking_rows(
    tournament: Tournament,
    played_round_count: int,
) -> list[dict[str, str | int]]:
    return unusual_games_ranking_rows(tournament, played_round_count)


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
    )


def export_tournament_with_results(
    tournament: Tournament,
    output_path: str | Path,
) -> Path:
    return ExcelExporter(Path(output_path), static_rankings=True).export(tournament)
