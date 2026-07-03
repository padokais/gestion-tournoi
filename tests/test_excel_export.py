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
        "Calculs",
        "Classement",
    ]

    parameters = workbook["Paramètres"]
    assert parameters["A1"].value == "Joueurs"
    assert parameters["C1"].value == "Jeux"
    assert parameters["E1"].value == "Paramètres"
    assert parameters["E2"].value == "Points victoire"
    assert parameters["F2"].value == 1
    assert parameters["E3"].value == "Points défaite"
    assert parameters["F3"].value == 0
    assert parameters["A1"].font.bold
    assert parameters["C1"].font.bold

    planning = workbook["Planning"]
    assert [cell.value for cell in planning[1]] == [
        "Manche",
        "Terrain",
        "Jeu",
        "Equipe A - Joueur 1",
        "Equipe A - Joueur 2",
        "Equipe B - Joueur 1",
        "Equipe B - Joueur 2",
    ]
    assert planning.freeze_panes == "A2"
    assert planning["C2"].value.startswith("=Paramètres!$C$")
    assert planning["D2"].value.startswith("=Paramètres!$A$")
    assert planning["E2"].value.startswith("=Paramètres!$A$")
    assert planning["F2"].value.startswith("=Paramètres!$A$")
    assert planning["G2"].value.startswith("=Paramètres!$A$")
    assert " / " not in planning["D2"].value
    assert planning["A2"].fill.fgColor.rgb != planning["A5"].fill.fgColor.rgb

    results = workbook["Résultats"]
    assert [cell.value for cell in results[1]] == [
        "Manche",
        "Terrain",
        "Jeu",
        "Equipe A - Joueur 1",
        "Equipe A - Joueur 2",
        "Equipe B - Joueur 1",
        "Equipe B - Joueur 2",
        "Vainqueur",
    ]
    assert results["C2"].value.startswith("=Paramètres!$C$")
    assert results["D2"].value.startswith("=Paramètres!$A$")
    assert results["E2"].value.startswith("=Paramètres!$A$")
    assert results["F2"].value.startswith("=Paramètres!$A$")
    assert results["G2"].value.startswith("=Paramètres!$A$")
    assert results["H2"].fill.fgColor.rgb == "00FFF2CC"
    validations = list(results.data_validations.dataValidation)
    assert len(validations) == 1
    assert validations[0].formula1 == '"Equipe A,Equipe B"'
    assert "H2:H34" in str(validations[0].sqref)

    calculations = workbook["Calculs"]
    assert [cell.value for cell in calculations[1]] == [
        "Joueur",
        "Victoires",
        "Défaites",
        "Points",
        "Indice de performance",
    ]
    assert calculations.max_row == 13
    assert calculations["A2"].value == "=Paramètres!$A$2"
    assert calculations["B2"].value == (
        '=SUMPRODUCT((Résultats!$H$2:$H$34="Equipe A")'
        '*((Résultats!$D$2:$D$34=A2)+(Résultats!$E$2:$E$34=A2)))'
        '+SUMPRODUCT((Résultats!$H$2:$H$34="Equipe B")'
        '*((Résultats!$F$2:$F$34=A2)+(Résultats!$G$2:$G$34=A2)))'
    )
    assert calculations["C2"].value == (
        '=SUMPRODUCT((Résultats!$H$2:$H$34="Equipe B")'
        '*((Résultats!$D$2:$D$34=A2)+(Résultats!$E$2:$E$34=A2)))'
        '+SUMPRODUCT((Résultats!$H$2:$H$34="Equipe A")'
        '*((Résultats!$F$2:$F$34=A2)+(Résultats!$G$2:$G$34=A2)))'
    )
    assert calculations["D2"].value == "=B2*Paramètres!$F$2+C2*Paramètres!$F$3"
    assert calculations["E2"].value == 0

    ranking = workbook["Classement"]
    assert [cell.value for cell in ranking[1]] == [
        "Rang",
        "Joueur",
        "Victoires",
        "Défaites",
        "Points",
        "Indice de performance",
    ]
    assert ranking.max_row == 13
    assert ranking["A2"].value == 1
    assert ranking["A13"].value == 12
    assert ranking["B2"].value == (
        "=INDEX(SORTBY(Calculs!$A$2:$E$13,"
        "Calculs!$D$2:$D$13,-1,"
        "Calculs!$E$2:$E$13,-1,"
        "Calculs!$B$2:$B$13,-1,"
        "Calculs!$A$2:$A$13,1),1,1)"
    )
    assert ranking["C2"].value == (
        "=INDEX(SORTBY(Calculs!$A$2:$E$13,"
        "Calculs!$D$2:$D$13,-1,"
        "Calculs!$E$2:$E$13,-1,"
        "Calculs!$B$2:$B$13,-1,"
        "Calculs!$A$2:$A$13,1),1,2)"
    )
    assert ranking["D2"].value.endswith(",1,3)")
    assert ranking["E2"].value.endswith(",1,4)")
    assert ranking["F2"].value.endswith(",1,5)")
    assert "Calculs!" in ranking["B2"].value
    assert "SORTBY" in ranking["B2"].value
