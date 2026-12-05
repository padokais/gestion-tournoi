from pathlib import Path

from badminton_continuous import finished_tournament
from badminton_ranking import badminton_ranking_rows
from dynamic_tournament import TournamentState
from excel_export import ExcelExporter
from models import Player, Tournament
from strategies import get_strategy


def create_badminton_tournament(
    player_names: list[str],
    courts: int,
    absences: list[dict] | None = None,
) -> Tournament:
    players = [
        Player(id=index, name=name.strip())
        for index, name in enumerate(player_names)
    ]
    return get_strategy("badminton").generate_tournament(
        players,
        courts=courts,
        absences=absences,
    )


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


def generate_next_round(
    tournament: Tournament,
    played_round_count: int,
    match_count: int | None = None,
) -> None:
    if played_round_count != len(tournament.rounds):
        raise ValueError("La manche courante doit être validée avant de continuer.")

    state = tournament_state(tournament, played_round_count)
    next_round = get_strategy("badminton").generate_next_round(
        tournament,
        state,
        courts=tournament.courts,
        match_count=match_count,
    )
    tournament.rounds.append(next_round)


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
    return badminton_ranking_rows(tournament, played_round_count)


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


def export_played_tournament(
    tournament: Tournament,
    played_round_count: int,
    output_path: str | Path,
) -> Path:
    return ExcelExporter(Path(output_path)).export(
        played_tournament(tournament, played_round_count)
    )


def continuous_ranking_rows(tournament: Tournament) -> list[dict[str, str | int]]:
    rows = badminton_ranking_rows(finished_tournament(tournament))
    for row in rows:
        row.pop("Repos", None)
    return rows


def export_continuous_tournament(
    tournament: Tournament,
    output_path: str | Path,
) -> Path:
    return ExcelExporter(Path(output_path)).export(finished_tournament(tournament))
