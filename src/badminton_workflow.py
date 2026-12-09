"""
Badminton, côté interface : création du tournoi, validation d'une manche,
manche suivante, classements et export Excel (manches et rotation continue).
"""

from pathlib import Path

from badminton_continuous import finished_tournament
from badminton_ranking import badminton_ranking_rows
from base_workflow import played_tournament, tournament_state, validate_current_round  # noqa: F401 (réexportés pour l'interface)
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


def ranking_rows(
    tournament: Tournament,
    played_round_count: int,
) -> list[dict[str, str | int]]:
    return badminton_ranking_rows(tournament, played_round_count)


def export_played_tournament(
    tournament: Tournament,
    output_path: str | Path,
) -> Path:
    # Exporte toutes les manches (planning complet) ; le classement Excel utilise
    # des formules qui ne comptent que les lignes avec un gagnant renseigné.
    return ExcelExporter(Path(output_path)).export(tournament)


def continuous_ranking_rows(tournament: Tournament) -> list[dict[str, str | int]]:
    if tournament.mode == "jeux_insolites":
        from unusual_games_ranking import unusual_games_ranking_rows

        rows = unusual_games_ranking_rows(finished_tournament(tournament))
    else:
        rows = badminton_ranking_rows(finished_tournament(tournament))
    for row in rows:
        row.pop("Repos", None)
    return rows


def export_continuous_tournament(
    tournament: Tournament,
    output_path: str | Path,
) -> Path:
    return ExcelExporter(Path(output_path)).export(finished_tournament(tournament))
