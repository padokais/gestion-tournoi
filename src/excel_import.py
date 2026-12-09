"""
Relecture d'un classeur Excel exporté par l'application : reconstruit le
tournoi et les résultats déjà saisis pour reprendre la suite.
"""

import re
from pathlib import Path

from openpyxl import load_workbook

from dynamic_tournament import TournamentState, state_from_tournament
from models import Match, Player, Round, Team, Tournament
from type_utils import is_int


CELL_REFERENCE_RE = re.compile(r"^=([^!]+)!\$?([A-Z]+)\$?([0-9]+)$")
COURT_RE = re.compile(r"^Terrain\s+([0-9]+)$")
WINNERS = {
    "Equipe A": 1,
    "Equipe B": 2,
}


def state_from_excel(path: str | Path) -> TournamentState:
    return state_from_tournament(tournament_from_excel(path))


def tournament_from_excel(path: str | Path) -> Tournament:
    return _tournament_from_excel(path, played_rounds_only=True)


def full_tournament_from_excel(path: str | Path) -> Tournament:
    return _tournament_from_excel(path, played_rounds_only=False)


def _tournament_from_excel(path: str | Path, played_rounds_only: bool) -> Tournament:
    workbook = load_workbook(path, data_only=False)
    if "Tournoi" not in workbook.sheetnames:
        raise ValueError('Le classeur ne contient pas de feuille "Tournoi".')

    players = _read_players(workbook)
    player_by_name = {player.name: player for player in players}
    metadata = _read_tournament_metadata(workbook)
    mode, courts = _read_tournament_format(workbook, metadata)
    rounds = _read_rounds(
        workbook,
        player_by_name,
        played_rounds_only=played_rounds_only,
        mode=mode,
    )

    tournament = Tournament(
        players=players,
        rounds=rounds,
        mode=mode,
        courts=courts,
        name=metadata.get("Tournoi"),
        date=metadata.get("Date"),
    )
    tournament.absences = _absences_from_rounds(rounds)
    return tournament


def total_round_count_from_excel(path: str | Path) -> int:
    workbook = load_workbook(path, data_only=False)
    if "Tournoi" not in workbook.sheetnames:
        raise ValueError('Le classeur ne contient pas de feuille "Tournoi".')

    return len(_rows_by_round(workbook["Tournoi"]))


def _read_players(workbook) -> list[Player]:
    if "Paramètres" not in workbook.sheetnames:
        raise ValueError('Le classeur ne contient pas de feuille "Paramètres".')

    sheet = workbook["Paramètres"]
    players = []
    row_index = 2

    while True:
        value = sheet.cell(row=row_index, column=1).value
        if value in (None, ""):
            break
        players.append(Player(id=len(players), name=str(value).strip()))
        row_index += 1

    return players


def _read_tournament_metadata(workbook) -> dict:
    parameters_sheet = workbook["Paramètres"]
    return {
        parameters_sheet.cell(row=row_index, column=5).value: parameters_sheet.cell(
            row=row_index,
            column=6,
        ).value
        for row_index in range(1, parameters_sheet.max_row + 1)
    }


def _read_tournament_format(
    workbook,
    metadata: dict | None = None,
) -> tuple[str, int | None]:
    metadata = metadata or _read_tournament_metadata(workbook)
    tournament_sheet = workbook["Tournoi"]
    mode = metadata.get("Mode")
    if mode not in {"jeux_insolites", "badminton"}:
        mode = "badminton" if tournament_sheet["B1"].value == "Terrain" else "jeux_insolites"

    courts = metadata.get("Terrains")
    if mode == "badminton" and (not is_int(courts) or courts <= 0):
        courts = max(
            (len(rows) for rows in _rows_by_round(tournament_sheet).values()),
            default=0,
        )

    return mode, courts if is_int(courts) and courts > 0 else None


def _read_rounds(
    workbook,
    player_by_name: dict[str, Player],
    played_rounds_only: bool,
    mode: str,
) -> list[Round]:
    sheet = workbook["Tournoi"]
    rows_by_round = _rows_by_round(sheet)
    rounds = []

    for round_number in sorted(rows_by_round):
        rows = rows_by_round[round_number]
        if not rows or (played_rounds_only and not _round_is_complete(rows)):
            continue

        teams = []
        matches = []

        for row in rows:
            team_a = Team(
                _player_from_cell(workbook, row[2], player_by_name),
                _player_from_cell(workbook, row[3], player_by_name),
            )
            team_b = Team(
                _player_from_cell(workbook, row[4], player_by_name),
                _player_from_cell(workbook, row[5], player_by_name),
            )
            teams.extend([team_a, team_b])
            matches.append(
                Match(
                    team_a,
                    team_b,
                    game=(
                        "Badminton"
                        if mode == "badminton"
                        else _value_from_cell(workbook, row[1])
                    ),
                    winner=WINNERS.get(_value_from_cell(workbook, row[6])),
                    court=(
                        _court_from_cell(workbook, row[1])
                        if mode == "badminton"
                        else None
                    ),
                )
            )

        rounds.append(
            Round(
                number=round_number,
                teams=teams,
                matches=matches,
                resting_players=_resting_players_from_rows(workbook, rows, player_by_name),
                absent_players=_absent_players_from_rows(workbook, rows, player_by_name),
            )
        )

    return rounds


def _court_from_cell(workbook, cell) -> int | None:
    value = _value_from_cell(workbook, cell)
    match = COURT_RE.match(str(value))
    return int(match.group(1)) if match else None


def _absences_from_rounds(rounds: list[Round]) -> list[dict]:
    rounds_by_player: dict[str, list[int]] = {}
    for rnd in rounds:
        for player in rnd.absent_players:
            rounds_by_player.setdefault(player.name, []).append(rnd.number)

    return [
        {"joueur": player_name, "manches": round_numbers}
        for player_name, round_numbers in sorted(rounds_by_player.items())
    ]


def _rows_by_round(sheet) -> dict[int, list[tuple]]:
    rows_by_round: dict[int, list[tuple]] = {}
    current_round = None

    for row in sheet.iter_rows(min_row=2, values_only=False):
        if all(cell.value in (None, "") for cell in row[:8]):
            continue

        if row[0].value not in (None, ""):
            current_round = int(row[0].value)

        if current_round is None:
            continue

        rows_by_round.setdefault(current_round, []).append(row[:9])

    return rows_by_round


def _round_is_complete(rows: list[tuple]) -> bool:
    return all(_raw_cell_value(row[6]) in WINNERS for row in rows)


def _player_from_cell(workbook, cell, player_by_name: dict[str, Player]) -> Player:
    player_name = _value_from_cell(workbook, cell)
    try:
        return player_by_name[player_name]
    except KeyError as exc:
        raise ValueError(f'Joueur inconnu dans la feuille Tournoi : "{player_name}".') from exc


def _resting_players_from_rows(
    workbook,
    rows: list[tuple],
    player_by_name: dict[str, Player],
) -> list[Player]:
    resting_names = []

    for row in rows:
        value = _value_from_cell(workbook, row[7])
        if not value:
            continue

        for name in str(value).split(","):
            stripped_name = name.strip()
            if stripped_name and stripped_name not in resting_names:
                resting_names.append(stripped_name)

    resting_players = []
    for name in resting_names:
        try:
            resting_players.append(player_by_name[name])
        except KeyError as exc:
            raise ValueError(f'Joueur inconnu dans la colonne Repos : "{name}".') from exc

    return resting_players


def _absent_players_from_rows(
    workbook,
    rows: list[tuple],
    player_by_name: dict[str, Player],
) -> list[Player]:
    if not rows or len(rows[0]) < 9:
        return []

    absent_names = []
    for row in rows:
        value = _value_from_cell(workbook, row[8])
        if not value:
            continue

        for name in str(value).split(","):
            stripped_name = name.strip()
            if stripped_name and stripped_name not in absent_names:
                absent_names.append(stripped_name)

    absent_players = []
    for name in absent_names:
        try:
            absent_players.append(player_by_name[name])
        except KeyError as exc:
            raise ValueError(f'Joueur inconnu dans la colonne Absents : "{name}".') from exc

    return absent_players


def _value_from_cell(workbook, cell):
    value = _raw_cell_value(cell)
    if isinstance(value, str) and value.startswith("="):
        match = CELL_REFERENCE_RE.match(value)
        if not match:
            return value

        sheet_name, column, row = match.groups()
        sheet_name = sheet_name.strip("'")
        return workbook[sheet_name][f"{column}{row}"].value

    return value


def _raw_cell_value(cell):
    if cell.value is None:
        for merged_range in cell.parent.merged_cells.ranges:
            if cell.coordinate in merged_range:
                return cell.parent.cell(
                    row=merged_range.min_row,
                    column=merged_range.min_col,
                ).value

    return cell.value
