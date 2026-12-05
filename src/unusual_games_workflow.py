from pathlib import Path

from base_workflow import played_tournament, tournament_state, validate_current_round
from excel_export import ExcelExporter
from models import Tournament
from unusual_games_ranking import unusual_games_ranking_rows


def ranking_rows(
    tournament: Tournament,
    played_round_count: int,
) -> list[dict[str, str | int]]:
    return unusual_games_ranking_rows(tournament, played_round_count)


def export_tournament_with_results(
    tournament: Tournament,
    output_path: str | Path,
) -> Path:
    return ExcelExporter(Path(output_path), static_rankings=True).export(tournament)
