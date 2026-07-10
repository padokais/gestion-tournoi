from openpyxl import load_workbook

import tournament as tournament_cli
from excel_export import ExcelExporter
from models import Player
from strategies import get_strategy


def test_cli_generate_calls_existing_generation(monkeypatch):
    called = False

    def fake_generate():
        nonlocal called
        called = True

    monkeypatch.setattr(tournament_cli, "generate_tournament", fake_generate)

    assert tournament_cli.main(["generate"]) == 0
    assert called


def test_cli_resume_prints_tournament_state(tournament: object, tmp_path, capsys):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_first_round(output_path, tournament)

    assert tournament_cli.main(["resume", str(output_path)]) == 0

    output = capsys.readouterr().out
    assert "Nombre de joueurs" in output
    assert "Manches jouées : 1" in output
    assert "Manches restantes" in output
    assert "Partenaires déjà rencontrés" in output
    assert "Adversaires déjà rencontrés" in output
    assert "Repos par joueur" in output


def test_cli_validate_reports_valid_excel(tournament: object, tmp_path, capsys):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_first_round(output_path, tournament)

    assert tournament_cli.main(["validate", str(output_path)]) == 0

    output = capsys.readouterr().out
    assert "VALIDATION EXCEL" in output
    assert "Gagnants valides" in output
    assert "Validation Excel OK" in output


def test_cli_benchmark_runs_existing_benchmark(monkeypatch, capsys):
    monkeypatch.setattr(tournament_cli, "run_benchmark", lambda: ["result"])
    monkeypatch.setattr(tournament_cli, "print_report", lambda results: print(f"benchmark {results[0]}"))

    assert tournament_cli.main(["benchmark"]) == 0

    assert "benchmark result" in capsys.readouterr().out


def test_cli_continue_after_zero_played_rounds(tournament: object, tmp_path, capsys):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)

    assert tournament_cli.main(["continue", str(output_path)]) == 0

    continued_path = tmp_path / "tournoi_continue.xlsx"
    assert continued_path.exists()
    workbook = load_workbook(continued_path)
    assert workbook["Tournoi"].max_row == 1 + sum(len(rnd.matches) for rnd in tournament.rounds)
    assert "Manches jouées conservées : 0" in capsys.readouterr().out


def test_cli_continue_after_one_played_round_keeps_played_round(tournament: object, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    _fill_rounds(output_path, tournament, played_round_count=1)

    assert tournament_cli.main(["continue", str(output_path)]) == 0

    continued_path = tmp_path / "tournoi_continue.xlsx"
    assert continued_path.exists()
    _assert_rows_identical(output_path, continued_path, first_row=2, row_count=len(tournament.rounds[0].matches))
    _assert_winners_preserved(output_path, continued_path, first_row=2, row_count=len(tournament.rounds[0].matches))


def test_cli_continue_after_multiple_played_rounds_keeps_results_and_remaining_rounds(
    tournament: object,
    tmp_path,
):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    played_round_count = 3
    _fill_rounds(output_path, tournament, played_round_count=played_round_count)
    played_match_count = sum(len(rnd.matches) for rnd in tournament.rounds[:played_round_count])
    total_match_count = sum(len(rnd.matches) for rnd in tournament.rounds)

    assert tournament_cli.main(["continue", str(output_path)]) == 0

    continued_path = tmp_path / "tournoi_continue.xlsx"
    workbook = load_workbook(continued_path)
    assert workbook["Tournoi"].max_row == total_match_count + 1
    _assert_rows_identical(output_path, continued_path, first_row=2, row_count=played_match_count)
    _assert_winners_preserved(output_path, continued_path, first_row=2, row_count=played_match_count)
    assert workbook["Tournoi"].cell(row=played_match_count + 2, column=2).value


def test_cli_continue_adds_one_badminton_round_and_preserves_results(tmp_path, capsys):
    players = [
        Player(id=index, name=f"Joueur {index + 1}")
        for index in range(30)
    ]
    tournament = get_strategy("badminton").generate_tournament(players, courts=5)
    output_path = ExcelExporter(tmp_path / "badminton.xlsx").export(tournament)
    _fill_rounds(output_path, tournament, played_round_count=1)

    assert tournament_cli.main(["continue", str(output_path)]) == 0

    continued_path = tmp_path / "badminton_continue.xlsx"
    workbook = load_workbook(continued_path, data_only=False)
    sheet = workbook["Tournoi"]
    first_round_match_count = len(tournament.rounds[0].matches)

    assert sheet.max_row == 1 + first_round_match_count * 2
    assert sheet.cell(row=first_round_match_count + 2, column=1).value == 2
    _assert_rows_identical(
        output_path,
        continued_path,
        first_row=2,
        row_count=first_round_match_count,
    )
    _assert_winners_preserved(
        output_path,
        continued_path,
        first_row=2,
        row_count=first_round_match_count,
    )
    output = capsys.readouterr().out
    assert "Manches jouées conservées : 1" in output
    assert "Manches recalculées : 1" in output


def _fill_first_round(output_path, generated_tournament) -> None:
    _fill_rounds(output_path, generated_tournament, played_round_count=1)


def _fill_rounds(output_path, generated_tournament, played_round_count: int) -> None:
    workbook = load_workbook(output_path)
    sheet = workbook["Tournoi"]

    row_index = 2
    for rnd in generated_tournament.rounds[:played_round_count]:
        for match_index, _match in enumerate(rnd.matches):
            sheet.cell(row=row_index, column=7).value = (
                "Equipe A" if match_index % 2 == 0 else "Equipe B"
            )
            row_index += 1

    workbook.save(output_path)


def _assert_rows_identical(source_path, target_path, first_row: int, row_count: int) -> None:
    source = load_workbook(source_path, data_only=False)["Tournoi"]
    target = load_workbook(target_path, data_only=False)["Tournoi"]

    for row_index in range(first_row, first_row + row_count):
        assert [
            source.cell(row=row_index, column=column).value
            for column in range(1, 9)
        ] == [
            target.cell(row=row_index, column=column).value
            for column in range(1, 9)
        ]


def _assert_winners_preserved(source_path, target_path, first_row: int, row_count: int) -> None:
    source = load_workbook(source_path, data_only=False)["Tournoi"]
    target = load_workbook(target_path, data_only=False)["Tournoi"]

    for row_index in range(first_row, first_row + row_count):
        assert target.cell(row=row_index, column=7).value == source.cell(
            row=row_index,
            column=7,
        ).value
