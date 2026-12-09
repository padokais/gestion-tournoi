"""
Jeux insolites, côté interface : validation d'une manche, absences en cours
de tournoi, classement et export Excel.
"""

from collections import Counter
from pathlib import Path

from base_workflow import played_tournament, tournament_state, validate_current_round  # noqa: F401 (réexportés pour l'interface)
from dynamic_tournament import generate_remaining_rounds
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


def paused_players(tournament: Tournament, played_round_count: int) -> list[str]:
    """Joueurs absents de la prochaine manche à jouer."""
    if played_round_count >= len(tournament.rounds):
        return []
    return [player.name for player in tournament.rounds[played_round_count].absent_players]


def replan_with_paused_players(
    tournament: Tournament,
    played_round_count: int,
    paused_names: list[str],
) -> None:
    """
    Met des joueurs en pause pour toutes les manches restantes et recalcule
    ces manches (équipes, adversaires, jeux) sans toucher aux manches jouées.
    """
    total_rounds = len(tournament.rounds)
    upcoming = range(played_round_count + 1, total_rounds + 1)
    absences = [
        {"joueur": absence["joueur"], "manches": [r for r in absence.get("manches", []) if r <= played_round_count]}
        for absence in (tournament.absences or [])
    ]
    absences = [absence for absence in absences if absence["manches"]]
    absences += [{"joueur": name, "manches": list(upcoming)} for name in paused_names]
    if len(tournament.players) - len(paused_names) < 4:
        raise ValueError("Il faut au moins 4 joueurs présents pour continuer.")
    games = list(dict.fromkeys(m.game for rnd in tournament.rounds for m in rnd.matches if m.game))
    game_counts = Counter(m.game for rnd in tournament.rounds for m in rnd.matches if m.game)
    remaining = generate_remaining_rounds(
        tournament,
        tournament_state(tournament, played_round_count),
        absences=absences,
        games=games or None,
        game_match_counts=dict(game_counts),
        replan=True,
    )
    tournament.rounds[played_round_count:] = remaining
    tournament.absences = absences
