"""Context-rich assertions shared by functional Excel export tests."""

from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


def _fail(context: str, field: str, expected, actual) -> None:
    if actual != expected:
        raise AssertionError(
            f"{context} : {field} attendu {expected!r}, valeur trouvée {actual!r}."
        )


def _metadata(sheet) -> dict:
    return {
        sheet.cell(row=row, column=5).value: sheet.cell(row=row, column=6).value
        for row in range(1, sheet.max_row + 1)
        if sheet.cell(row=row, column=5).value
    }


def assert_excel_matches_tournament(
    workbook_path: str | Path,
    tournament,
    expected_ranking: list[dict],
    expected_configuration,
) -> None:
    """Compare the exported workbook with its Python source, with useful errors."""
    workbook = load_workbook(workbook_path, data_only=False)
    _fail("Classeur", "feuilles", [
        "Paramètres", "Tournoi", "Calculs", "Classement", "Statistiques", "Règles"
    ], workbook.sheetnames)
    _fail("Classeur", "état de Calculs", "hidden", workbook["Calculs"].sheet_state)
    _fail("Classeur", "état de Statistiques", "hidden", workbook["Statistiques"].sheet_state)

    parameters = workbook["Paramètres"]
    metadata = _metadata(parameters)
    for label, expected in (
        ("Tournoi", expected_configuration.name),
        ("Date", expected_configuration.date),
        ("Nombre de joueurs", len(tournament.players)),
        ("Nombre de manches", len(tournament.rounds)),
    ):
        _fail("Feuille Paramètres", label, expected, metadata.get(label))
    if tournament.mode == "badminton":
        _fail("Feuille Paramètres", "Mode", "badminton", metadata.get("Mode"))
        _fail("Feuille Paramètres", "Terrains", tournament.courts, metadata.get("Terrains"))

    exported_players = [parameters.cell(row=row, column=1).value for row in range(2, len(tournament.players) + 2)]
    _fail("Feuille Paramètres", "joueurs", [p.name for p in tournament.players], exported_players)
    exported_games = [parameters.cell(row=row, column=3).value for row in range(2, len(tournament.game_order) + 2)]
    _fail("Feuille Paramètres", "ordre des jeux", tournament.game_order, exported_games)
    if tournament.game_order:
        quotas = Counter(match.game for rnd in tournament.rounds for match in rnd.matches)
        exported_quotas = {
            parameters.cell(row=row, column=3).value: parameters.cell(row=row, column=4).value
            for row in range(2, len(tournament.game_order) + 2)
        }
        _fail("Feuille Paramètres", "quotas", dict(quotas), exported_quotas)

    planning = workbook["Tournoi"]
    player_rows = {player.name: index for index, player in enumerate(tournament.players, start=2)}
    game_rows = {game: index for index, game in enumerate(tournament.game_order, start=2)}

    def player_value(player):
        return f"=Paramètres!$A${player_rows[player.name]}"

    row_index = 2
    for rnd in tournament.rounds:
        expected_rest = ", ".join(player.name for player in rnd.resting_players) or None
        expected_absent = ", ".join(player.name for player in rnd.absent_players) or None
        for match_index, match in enumerate(rnd.matches, start=1):
            context = f"Manche {rnd.number}, {'terrain' if tournament.mode == 'badminton' else 'match'} {match_index}"
            exported_round = rnd.number if match_index == 1 else None
            expected_place = (
                f"Terrain {match.court or match_index}"
                if tournament.mode == "badminton"
                else f"=Paramètres!$C${game_rows[match.game]}"
            )
            expected_winner = None if match.winner is None else f"Equipe {'A' if match.winner == 1 else 'B'}"
            actual = [planning.cell(row=row_index, column=column).value for column in range(1, 10)]
            expected = [
                exported_round, expected_place,
                player_value(match.team1.player1), player_value(match.team1.player2),
                player_value(match.team2.player1), player_value(match.team2.player2),
                expected_winner, expected_rest, expected_absent,
            ]
            for field, wanted, found in zip(planning[1], expected, actual):
                _fail(context, str(field.value), wanted, found)
            row_index += 1

    ranking = workbook["Classement"]
    headers = [cell.value for cell in ranking[1]]
    for offset, expected_row in enumerate(expected_ranking, start=2):
        for header in headers:
            if header in expected_row:
                _fail(
                    f"Classement, {expected_row.get('Joueur', 'ligne ' + str(offset - 1))}",
                    header,
                    expected_row[header],
                    ranking.cell(row=offset, column=headers.index(header) + 1).value,
                )
    expected_colors = {2: "00FFD966", 3: "00D9E1F2", 4: "00F4B183", ranking.max_row: "00F4CCCC"}
    for row, color in expected_colors.items():
        _fail("Classement", f"couleur ligne {row}", color, ranking.cell(row=row, column=1).fill.fgColor.rgb)

    _fail("Feuille Tournoi", "volet figé", "A2", planning.freeze_panes)
    if any(len(rnd.matches) > 1 for rnd in tournament.rounds):
        assert planning.merged_cells.ranges, "Feuille Tournoi : fusions de manches absentes."
    assert planning.column_dimensions["C"].width > 0, "Feuille Tournoi : largeur C absente."

    rule_text = "\n".join(
        str(cell.value)
        for row in workbook["Règles"].iter_rows()
        for cell in row
        if cell.value is not None
    )
    if tournament.mode == "badminton":
        assert "se joue en double" in rule_text.lower(), "Feuille Règles : règles badminton absentes."
        for game in ("Cornhole", "Mölkky", "Kubb"):
            assert game not in rule_text, f"Feuille Règles : jeu non sélectionné trouvé ({game})."
    else:
        for game in tournament.game_order:
            assert game in rule_text, f"Feuille Règles : règle absente pour {game}."
