from excel_export import ExcelExporter
from openpyxl import load_workbook


def test_excel_file_is_created(tournament, tmp_path):
    output_path = tmp_path / "tournoi.xlsx"

    exported_path = ExcelExporter(output_path).export(tournament)

    assert exported_path == output_path
    assert output_path.exists()


def test_excel_workbook_layout(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    workbook = load_workbook(output_path)

    assert workbook.sheetnames == [
        "Paramètres",
        "Planning",
        "Résultats",
        "Classement",
    ]

    parameters = workbook["Paramètres"]
    assert parameters["A1"].value == "Joueurs"
    assert parameters["C1"].value == "Jeux"
    assert parameters["A1"].font.bold
    assert parameters["C1"].font.bold

    planning = workbook["Planning"]
    assert [cell.value for cell in planning[1]] == [
        "Manche",
        "Terrain",
        "Jeu",
        "Equipe A",
        "Equipe B",
    ]
    assert planning.freeze_panes == "A2"
    assert " / " in planning["D2"].value
    assert planning["A2"].fill.fgColor.rgb != planning["A5"].fill.fgColor.rgb

    results = workbook["Résultats"]
    assert [cell.value for cell in results[1]] == [
        "Manche",
        "Terrain",
        "Jeu",
        "Equipe A",
        "Equipe B",
        "Vainqueur",
    ]
    assert results["F2"].fill.fgColor.rgb == "00FFF2CC"
    validations = list(results.data_validations.dataValidation)
    assert len(validations) == 1
    assert validations[0].formula1 == '"Equipe A,Equipe B"'
    assert "F2:F34" in str(validations[0].sqref)

    ranking = workbook["Classement"]
    assert [cell.value for cell in ranking[1]] == [
        "Joueur",
        "Victoires",
        "Défaites",
        "Points",
    ]
    assert ranking.max_row == 13
    assert ranking["A2"].value == tournament.players[0].name
