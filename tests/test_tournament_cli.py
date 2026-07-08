from openpyxl import load_workbook

import tournament as tournament_cli
from excel_export import ExcelExporter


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


def _fill_first_round(output_path, generated_tournament) -> None:
    workbook = load_workbook(output_path)
    sheet = workbook["Tournoi"]

    row_index = 2
    for _match in generated_tournament.rounds[0].matches:
        sheet.cell(row=row_index, column=7).value = "Equipe A"
        row_index += 1

    workbook.save(output_path)
