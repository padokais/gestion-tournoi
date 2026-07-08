import argparse
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from benchmark import print_report, run_benchmark
from dynamic_tournament import TournamentState
from excel_import import (
    WINNERS,
    _raw_cell_value,
    total_round_count_from_excel,
    tournament_from_excel,
)
from main import main as generate_tournament


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tournament.py",
        description="Interface unifiée du générateur de tournoi 2v2.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser(
        "generate",
        help="Générer un tournoi complet et son fichier Excel.",
    )
    generate_parser.set_defaults(func=command_generate)

    resume_parser = subparsers.add_parser(
        "resume",
        help="Lire un fichier Excel et résumer l'état du tournoi.",
    )
    resume_parser.add_argument("file", type=Path)
    resume_parser.set_defaults(func=command_resume)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Vérifier les manches complètes d'un fichier Excel.",
    )
    validate_parser.add_argument("file", type=Path)
    validate_parser.set_defaults(func=command_validate)

    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help="Lancer le benchmark de génération.",
    )
    benchmark_parser.set_defaults(func=command_benchmark)

    return parser


def command_generate(_args) -> int:
    generate_tournament()
    return 0


def command_resume(args) -> int:
    try:
        tournament = tournament_from_excel(args.file)
        state = TournamentState.from_tournament(tournament)
        total_rounds = total_round_count_from_excel(args.file)
    except Exception as error:
        print(f"Impossible de lire le fichier Excel : {error}")
        return 1

    print("===== REPRISE DU TOURNOI =====")
    print(f"Nombre de joueurs : {len(tournament.players)}")
    print(f"Manches jouées : {len(state.played_rounds)}")
    print(f"Manches restantes : {max(0, total_rounds - len(state.played_rounds))}")
    print(f"Partenaires déjà rencontrés : {len(state.partner_counts)}")
    print(f"Adversaires déjà rencontrés : {len(state.opponent_counts)}")
    print("Repos par joueur :")

    for player in tournament.players:
        print(f"- {player.name} : {state.rest_counts[player.id]}")

    return 0


def command_validate(args) -> int:
    ok, messages = validate_excel_file(args.file)

    print("===== VALIDATION EXCEL =====")
    for message in messages:
        print(message)

    if ok:
        print("Validation Excel OK")
        return 0

    print("Validation Excel échouée")
    return 1


def command_benchmark(_args) -> int:
    print_report(run_benchmark())
    return 0


def validate_excel_file(path: Path) -> tuple[bool, list[str]]:
    messages = []

    try:
        workbook = load_workbook(path, data_only=False)
        tournament = tournament_from_excel(path)
    except Exception as error:
        return False, [f"Fichier illisible : {error}"]

    invalid_winners = _invalid_winners(workbook)
    if invalid_winners:
        for round_number, row_index, winner in invalid_winners:
            messages.append(
                f"❌ Manche {round_number}, ligne {row_index} : gagnant invalide ({winner})"
            )
    else:
        messages.append("Gagnants valides ✅")

    active_players_ok = True
    match_players_ok = True
    rest_players_ok = True

    for rnd in tournament.rounds:
        active_ids = []
        for match in rnd.matches:
            match_ids = list(match.team1.ids()) + list(match.team2.ids())
            active_ids.extend(match_ids)
            if len(match_ids) != len(set(match_ids)):
                messages.append(f"❌ Manche {rnd.number} : joueur en double dans un match")
                match_players_ok = False

        counter = Counter(active_ids)
        duplicated_ids = [player_id for player_id, count in counter.items() if count > 1]
        if duplicated_ids:
            messages.append(f"❌ Manche {rnd.number} : joueur actif plusieurs fois")
            active_players_ok = False

        resting_ids = [player.id for player in rnd.resting_players]
        if len(resting_ids) != len(set(resting_ids)) or set(resting_ids) & set(active_ids):
            messages.append(f"❌ Manche {rnd.number} : repos incohérents")
            rest_players_ok = False

    if match_players_ok:
        messages.append("Aucun joueur en double dans un match ✅")
    if active_players_ok:
        messages.append("Aucun joueur actif deux fois dans une manche ✅")
    if rest_players_ok:
        messages.append("Repos cohérents avec les joueurs actifs ✅")

    messages.append(f"Manches complètes analysées : {len(tournament.rounds)}")
    messages.append(
        f"Partenaires cohérents : {len(TournamentState.from_tournament(tournament).partner_counts)}"
    )
    messages.append(
        f"Adversaires cohérents : {len(TournamentState.from_tournament(tournament).opponent_counts)}"
    )

    return not invalid_winners and active_players_ok and match_players_ok and rest_players_ok, messages


def _invalid_winners(workbook) -> list[tuple[int, int, str]]:
    if "Tournoi" not in workbook.sheetnames:
        return [(0, 0, 'feuille "Tournoi" absente')]

    invalid_winners = []
    sheet = workbook["Tournoi"]
    current_round = None

    for row in sheet.iter_rows(min_row=2, values_only=False):
        if all(cell.value in (None, "") for cell in row[:8]):
            continue

        if row[0].value not in (None, ""):
            current_round = int(row[0].value)

        winner = _raw_cell_value(row[6])
        if winner not in (None, "") and winner not in WINNERS:
            invalid_winners.append((current_round or 0, row[6].row, str(winner)))

    return invalid_winners


if __name__ == "__main__":
    raise SystemExit(main())
