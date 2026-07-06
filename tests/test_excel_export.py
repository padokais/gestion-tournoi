from config import GAMES, GAME_MATCH_COUNTS, PLAYERS, TOURNAMENT_DATE, TOURNAMENT_NAME, TOURNAMENT_OUTPUT
from excel_export import ExcelExporter
from openpyxl import load_workbook


def test_excel_file_is_created(tournament, tmp_path):
    output_path = tmp_path / "tournoi.xlsx"

    exported_path = ExcelExporter(output_path).export(tournament)

    assert exported_path == output_path
    assert output_path.exists()


def test_default_excel_file_uses_tournament_name(tournament, monkeypatch, tmp_path):
    output_path = tmp_path / TOURNAMENT_OUTPUT.name

    monkeypatch.setattr("excel_export.TOURNAMENT_OUTPUT", output_path)

    exported_path = ExcelExporter().export(tournament)

    assert exported_path == output_path
    assert output_path.exists()


def test_excel_export_creates_output_directory(tournament, tmp_path):
    output_path = tmp_path / "missing-output" / "tournoi.xlsx"

    exported_path = ExcelExporter(output_path).export(tournament)

    assert exported_path == output_path
    assert output_path.exists()
    assert output_path.parent.exists()


def assert_sortby_tiebreakers(formula: str) -> None:
    assert "SORTBY" in formula
    assert "Calculs!$D$2:$D$13,-1" in formula
    assert "Calculs!$E$2:$E$13,-1" in formula
    assert "Calculs!$F$2:$F$13,1" in formula
    assert "Calculs!$B$2:$B$13,-1" in formula
    assert "Calculs!$A$2:$A$13,1" in formula


def test_excel_workbook_layout(tournament, tmp_path):
    output_path = ExcelExporter(tmp_path / "tournoi.xlsx").export(tournament)
    workbook = load_workbook(output_path)

    assert workbook.sheetnames == [
        "Paramètres",
        "Tournoi",
        "Calculs",
        "Classement",
        "Statistiques",
    ]
    assert "Planning" not in workbook.sheetnames
    assert "Résultats" not in workbook.sheetnames

    parameters = workbook["Paramètres"]
    assert parameters["A1"].value == "Joueurs"
    assert parameters["C1"].value == "Jeux"
    assert parameters["D1"].value == "Matchs souhaités"
    assert parameters["E1"].value == "Paramètres"
    assert parameters["E2"].value == "Points victoire"
    assert parameters["F2"].value == 1
    assert parameters["E3"].value == "Points défaite"
    assert parameters["F3"].value == 0
    assert parameters["E5"].value == "Contrôle des matchs"
    assert parameters["E6"].value == "Matchs totaux du tournoi"
    assert parameters["F6"].value == "=COUNTA(Tournoi!$B:$B)-1"
    assert parameters["E7"].value == "Matchs souhaités renseignés"
    assert parameters["F7"].value == "=SUM($D$2:$D$8)"
    assert parameters["E8"].value == "Écart"
    assert parameters["F8"].value == "=F7-F6"
    assert parameters["E10"].value == "Tournoi"
    assert parameters["F10"].value == TOURNAMENT_NAME
    assert parameters["E11"].value == "Date"
    assert parameters["F11"].value == TOURNAMENT_DATE
    assert parameters["A1"].font.bold
    assert parameters["C1"].font.bold
    assert parameters["E5"].font.bold
    assert len(parameters.conditional_formatting) == 1
    for row_index, player_name in enumerate(PLAYERS, start=2):
        assert parameters.cell(row=row_index, column=1).value == player_name
    for row_index, game in enumerate(GAMES, start=2):
        assert parameters.cell(row=row_index, column=3).value == game
        assert parameters.cell(row=row_index, column=4).value == GAME_MATCH_COUNTS[game]

    tournament_sheet = workbook["Tournoi"]
    assert [cell.value for cell in tournament_sheet[1]] == [
        "Manche",
        "Jeu",
        "Equipe A - Joueur 1",
        "Equipe A - Joueur 2",
        "Equipe B - Joueur 1",
        "Equipe B - Joueur 2",
        "Équipe gagnante",
        "Repos",
    ]
    assert "Terrain" not in [cell.value for cell in tournament_sheet[1]]
    assert tournament_sheet.freeze_panes == "A2"
    assert tournament_sheet["B2"].value.startswith("=Paramètres!$C$")
    assert tournament_sheet["C2"].value.startswith("=Paramètres!$A$")
    assert tournament_sheet["D2"].value.startswith("=Paramètres!$A$")
    assert tournament_sheet["E2"].value.startswith("=Paramètres!$A$")
    assert tournament_sheet["F2"].value.startswith("=Paramètres!$A$")
    assert tournament_sheet["H2"].value in (None, "")
    assert " / " not in tournament_sheet["C2"].value
    assert tournament_sheet["A2"].fill.fgColor.rgb != tournament_sheet["A5"].fill.fgColor.rgb
    assert tournament_sheet["G2"].fill.fgColor.rgb == "00FFF2CC"
    assert "A2:A4" in [str(merged_range) for merged_range in tournament_sheet.merged_cells.ranges]
    assert "A5:A7" in [str(merged_range) for merged_range in tournament_sheet.merged_cells.ranges]
    assert tournament_sheet["A2"].alignment.horizontal == "center"
    assert tournament_sheet["A2"].alignment.vertical == "center"
    validations = list(tournament_sheet.data_validations.dataValidation)
    assert len(validations) == 1
    assert validations[0].formula1 == '"Equipe A,Equipe B"'
    assert "G2:G34" in str(validations[0].sqref)

    calculations = workbook["Calculs"]
    assert calculations.sheet_state == "hidden"
    assert [cell.value for cell in calculations[1]] == [
        "Joueur",
        "Victoires",
        "Défaites",
        "Points",
        "Difficulté du parcours",
        "Force des partenaires",
    ]
    assert calculations.max_row == 13
    assert calculations["A2"].value == "=Paramètres!$A$2"
    assert calculations["B2"].value == (
        '=SUMPRODUCT((Tournoi!$G$2:$G$34="Equipe A")'
        '*((Tournoi!$C$2:$C$34=A2)+(Tournoi!$D$2:$D$34=A2)))'
        '+SUMPRODUCT((Tournoi!$G$2:$G$34="Equipe B")'
        '*((Tournoi!$E$2:$E$34=A2)+(Tournoi!$F$2:$F$34=A2)))'
    )
    assert calculations["C2"].value == (
        '=SUMPRODUCT((Tournoi!$G$2:$G$34="Equipe B")'
        '*((Tournoi!$C$2:$C$34=A2)+(Tournoi!$D$2:$D$34=A2)))'
        '+SUMPRODUCT((Tournoi!$G$2:$G$34="Equipe A")'
        '*((Tournoi!$E$2:$E$34=A2)+(Tournoi!$F$2:$F$34=A2)))'
    )
    assert "Résultats!" not in calculations["B2"].value
    assert "Résultats!" not in calculations["C2"].value
    assert calculations["D2"].value == "=B2*Paramètres!$F$2+C2*Paramètres!$F$3"
    assert calculations["E2"].value == (
        "=SUMPRODUCT(((Tournoi!$C$2:$C$34=A2)+(Tournoi!$D$2:$D$34=A2))"
        "*(XLOOKUP(Tournoi!$E$2:$E$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13)"
        "+XLOOKUP(Tournoi!$F$2:$F$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13)))"
        "+SUMPRODUCT(((Tournoi!$E$2:$E$34=A2)+(Tournoi!$F$2:$F$34=A2))"
        "*(XLOOKUP(Tournoi!$C$2:$C$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13)"
        "+XLOOKUP(Tournoi!$D$2:$D$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13)))"
    )
    assert "XLOOKUP" in calculations["E2"].value
    assert "Tournoi!" in calculations["E2"].value
    assert "Calculs!$D$2:$D$13" in calculations["E2"].value
    for row_index in range(2, 14):
        buchholz_formula = calculations[f"E{row_index}"].value
        assert isinstance(buchholz_formula, str)
        assert buchholz_formula.startswith("=SUMPRODUCT")
        assert "XLOOKUP" in buchholz_formula
        assert "Tournoi!" in buchholz_formula
        assert "Calculs!$D$2:$D$13" in buchholz_formula
    assert calculations["F2"].value == (
        "=SUMPRODUCT((Tournoi!$C$2:$C$34=A2)"
        "*XLOOKUP(Tournoi!$D$2:$D$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13))"
        "+SUMPRODUCT((Tournoi!$D$2:$D$34=A2)"
        "*XLOOKUP(Tournoi!$C$2:$C$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13))"
        "+SUMPRODUCT((Tournoi!$E$2:$E$34=A2)"
        "*XLOOKUP(Tournoi!$F$2:$F$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13))"
        "+SUMPRODUCT((Tournoi!$F$2:$F$34=A2)"
        "*XLOOKUP(Tournoi!$E$2:$E$34,Calculs!$A$2:$A$13,Calculs!$D$2:$D$13))"
    )
    assert "XLOOKUP" in calculations["F2"].value
    assert "Tournoi!" in calculations["F2"].value
    assert "Calculs!$D$2:$D$13" in calculations["F2"].value
    for row_index in range(2, 14):
        partner_formula = calculations[f"F{row_index}"].value
        assert isinstance(partner_formula, str)
        assert partner_formula.startswith("=SUMPRODUCT")
        assert "XLOOKUP" in partner_formula
        assert "Tournoi!" in partner_formula
        assert "Calculs!$D$2:$D$13" in partner_formula
    assert calculations.column_dimensions["A"].width == 18
    assert calculations.column_dimensions["B"].width == 10
    assert calculations.column_dimensions["C"].width == 10
    assert calculations.column_dimensions["D"].width == 10
    assert calculations.column_dimensions["E"].width == 24
    assert calculations.column_dimensions["F"].width == 24

    ranking = workbook["Classement"]
    assert ranking.freeze_panes == "A2"
    assert [cell.value for cell in ranking[1]] == [
        "Rang",
        "Joueur",
        "Victoires",
        "Défaites",
        "Points",
        "Difficulté du parcours",
        "Force des partenaires",
    ]
    assert ranking.max_row == 17
    assert ranking["A2"].value == 1
    assert ranking["A13"].value == 12
    assert ranking.column_dimensions["A"].width == 8
    assert ranking.column_dimensions["B"].width == 18
    assert ranking.column_dimensions["C"].width == 10
    assert ranking.column_dimensions["D"].width == 10
    assert ranking.column_dimensions["E"].width == 10
    assert ranking.column_dimensions["F"].width == 24
    assert ranking.column_dimensions["G"].width == 24
    assert ranking["B2"].value == (
        "=INDEX(SORTBY(Calculs!$A$2:$F$13,"
        "Calculs!$D$2:$D$13,-1,"
        "Calculs!$E$2:$E$13,-1,"
        "Calculs!$F$2:$F$13,1,"
        "Calculs!$B$2:$B$13,-1,"
        "Calculs!$A$2:$A$13,1),1,1)"
    )
    assert ranking["C2"].value == (
        "=INDEX(SORTBY(Calculs!$A$2:$F$13,"
        "Calculs!$D$2:$D$13,-1,"
        "Calculs!$E$2:$E$13,-1,"
        "Calculs!$F$2:$F$13,1,"
        "Calculs!$B$2:$B$13,-1,"
        "Calculs!$A$2:$A$13,1),1,2)"
    )
    assert ranking["D2"].value.endswith(",1,3)")
    assert ranking["E2"].value.endswith(",1,4)")
    assert ranking["F2"].value.endswith(",1,5)")
    assert ranking["G2"].value.endswith(",1,6)")
    assert "Calculs!" in ranking["B2"].value
    assert "SORTBY" in ranking["B2"].value
    for column in ("B", "C", "D", "E", "F", "G"):
        assert_sortby_tiebreakers(ranking[f"{column}2"].value)
    assert ranking["A2"].fill.fgColor.rgb == "00FFD966"
    assert ranking["G2"].fill.fgColor.rgb == "00FFD966"
    assert ranking["A3"].fill.fgColor.rgb == "00D9E1F2"
    assert ranking["G3"].fill.fgColor.rgb == "00D9E1F2"
    assert ranking["A4"].fill.fgColor.rgb == "00F4B183"
    assert ranking["G4"].fill.fgColor.rgb == "00F4B183"
    assert ranking["A13"].fill.fgColor.rgb == "00F4CCCC"
    assert ranking["G13"].fill.fgColor.rgb == "00F4CCCC"
    assert ranking["A15"].value == "Critères de départage"
    assert ranking["A16"].value == (
        "Difficulté du parcours : somme des points obtenus par les adversaires rencontrés."
    )
    assert ranking["A17"].value == (
        "Force des partenaires : somme des points obtenus par les partenaires rencontrés. "
        "En cas d'égalité, une valeur plus basse est meilleure."
    )
    assert ranking["A15"].font.bold

    statistics = workbook["Statistiques"]
    assert statistics.sheet_state == "hidden"
    assert [cell.value for cell in statistics[1][:6]] == [
        "Joueur",
        "Matchs joués",
        "Victoires",
        "Défaites",
        "Taux de victoire",
        "Jeux différents joués",
    ]
    assert statistics["A2"].value == "=Calculs!A2"
    assert statistics["B2"].value == "=COUNTIF(Tournoi!$C$2:$F$34,A2)"
    assert statistics["C2"].value == "=Calculs!B2"
    assert statistics["D2"].value == "=Calculs!C2"
    assert statistics["E2"].value == "=IF(B2=0,0,C2/B2)"
    assert statistics["F2"].value == (
        "=COUNTA(UNIQUE(FILTER(Tournoi!$B$2:$B$34,"
        "(Tournoi!$C$2:$C$34=A2)"
        "+(Tournoi!$D$2:$D$34=A2)"
        "+(Tournoi!$E$2:$E$34=A2)"
        "+(Tournoi!$F$2:$F$34=A2))))"
    )
    assert [cell.value for cell in statistics[18][:4]] == [
        "Jeu",
        "Nombre de matchs",
        "Victoires Equipe A",
        "Victoires Equipe B",
    ]
    assert statistics["A19"].value == "=Paramètres!$C$2"
    assert statistics["B19"].value == "=COUNTIF(Tournoi!$B$2:$B$34,A19)"
    assert statistics["C19"].value == (
        '=COUNTIFS(Tournoi!$B$2:$B$34,A19,Tournoi!$G$2:$G$34,"Equipe A")'
    )
    assert statistics["D19"].value == (
        '=COUNTIFS(Tournoi!$B$2:$B$34,A19,Tournoi!$G$2:$G$34,"Equipe B")'
    )
    assert statistics.column_dimensions["A"].width == 18
    assert statistics.column_dimensions["B"].width == 14
    assert statistics.column_dimensions["C"].width == 10
    assert statistics.column_dimensions["D"].width == 16
    assert statistics.column_dimensions["E"].width == 16
    assert statistics.column_dimensions["F"].width == 20
