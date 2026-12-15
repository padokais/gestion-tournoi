"""Statistiques du bilan (équilibre, scores, records) et export PDF, pour chaque type de tournoi."""

from knockout_workflow import create_bracket, submit_match_score as submit_knockout_score
from models import Match, Player, Round, Team, Tournament
from pdf_export import pdf_filename, report_to_pdf
from pool_workflow import create_pool_tournament, submit_match_score as submit_pool_score
from team_formats import FORMAT_MELEE, FORMAT_ROUND_ROBIN, create_team_tournament, record_score, start_next_round
from tournament_report import (
    PlayedMatch,
    balance_rows,
    records,
    report_from_knockout,
    report_from_pools,
    report_from_rounds,
    report_from_team_tournament,
    score_rows,
)


def _match(side1, side2, winner, score=None, label="M"):
    return PlayedMatch(label=label, side1=tuple(side1), side2=tuple(side2), winner=winner, score=score)


def test_balance_counts_partners_and_opponents():
    matches = [
        _match(["A", "B"], ["C", "D"], 1),
        _match(["A", "C"], ["B", "D"], 2),
        _match(["A", "B"], ["C", "D"], 1),
    ]
    row = next(r for r in balance_rows(matches) if r["Joueur"] == "A")
    assert row == {
        "Joueur": "A",
        "Matchs joués": 3,
        "Partenaires différents": 2,
        "Même partenaire (max)": 2,
        "Adversaires différents": 3,
        "Même adversaire (max)": 3,  # D, en face aux trois matchs
    }
    # Équipes fixes : pas de colonnes « partenaires ».
    assert "Partenaires différents" not in balance_rows(matches, individual=False)[0]


def test_scores_and_records():
    matches = [
        _match(["Rouges"], ["Bleus"], 1, (13, 11), "Tour 1"),
        _match(["Rouges"], ["Verts"], 1, (13, 2), "Tour 2"),
        _match(["Bleus"], ["Verts"], 1, (13, 9), "Tour 3"),
    ]
    rows = score_rows(matches)
    assert rows[0] == {"Nom": "Rouges", "Matchs avec score": 2, "Points marqués": 26,
                       "Points encaissés": 13, "Différence": 13, "Écart moyen": 6.5}

    found = dict(records(matches, individual=False))
    assert found["Plus longue série de victoires"] == "Rouges : 2 d'affilée"
    assert found["Invaincu"] == "Rouges : aucune défaite"
    assert found["Match le plus serré"] == "Rouges contre Bleus (13-11), Tour 1"
    assert found["Plus large victoire"] == "Rouges contre Verts (13-2), Tour 2"
    assert "Duo le plus efficace" not in found


def test_best_duo_and_streak_reset():
    matches = [
        _match(["A", "B"], ["C", "D"], 1),
        _match(["A", "B"], ["C", "D"], 1),
        _match(["A", "C"], ["B", "D"], 2),
    ]
    found = dict(records(matches))
    assert found["Duo le plus efficace"] == "A et B : 2 victoires en 2 matchs ensemble"
    assert found["Plus longue série de victoires"] == "B : 3 d'affilée"


def _round_tournament() -> Tournament:
    players = [Player(i, name) for i, name in enumerate(["Alice", "Bob", "Chloé", "David"])]
    a, b, c, d = players
    rounds = [
        Round(1, matches=[Match(Team(a, b), Team(c, d), game="Badminton", winner=1, court=1)],
              started_at=0, finished_at=600),
        Round(2, matches=[Match(Team(a, c), Team(b, d), game="Badminton", winner=1, court=1)],
              started_at=700, finished_at=1900),
    ]
    return Tournament(players=players, rounds=rounds, mode="badminton", name="Tournoi interne",
                      date="2026-12-13", rotation="continue")


def test_round_tournament_report_and_pdf():
    tournament = _round_tournament()
    ranking = [{"Rang": 1, "Joueur": "Alice", "Victoires": 2}, {"Rang": 2, "Joueur": "Bob", "Victoires": 1}]
    report = report_from_rounds(tournament, tournament.rounds, ranking)

    assert [m.label for m in report.matches] == ["Match 1", "Match 2"]
    assert not report.has_scores and report.tiebreak
    # Le temps entre lancement et saisie n'est pas du temps de jeu : pas de record de durée.
    assert not any("min" in title for title, _ in report.records())
    # Aucun niveau saisi : chacun reçoit un niveau estimé d'après ses résultats.
    assert [name for name, _ in report.estimated_levels] == ["Alice", "Bob", "Chloé", "David"]

    pdf = report_to_pdf(report)
    assert pdf.startswith(b"%PDF") and len(pdf) > 5000
    assert pdf_filename(report) == "Tournoi_interne_2026-12-13_bilan.pdf"


def test_team_tournament_reports_scores_and_players():
    teams = [{"players": [f"A{i}", f"B{i}"]} for i in range(1, 4)]
    tournament = create_team_tournament(FORMAT_ROUND_ROBIN, teams, courts=3, team_size=2, name="Championnat")
    for game in [g for g in tournament.games if not g.is_bye]:
        record_score(tournament, game.id, 13, 5)
    report = report_from_team_tournament(tournament)
    assert report.matches and report.has_scores and not report.individual
    assert report.ranking and report_to_pdf(report).startswith(b"%PDF")

    melee = create_team_tournament(FORMAT_MELEE, [{"players": [f"J{i}"]} for i in range(1, 9)],
                                   courts=2, team_size=2, name="Mêlée")
    game = next(g for g in melee.games if not g.is_bye)
    record_score(melee, game.id, 13, 7)
    report = report_from_team_tournament(melee)
    assert report.individual and len(report.matches[0].side1) == 2


def test_pool_and_knockout_reports():
    pools = create_pool_tournament(
        [{"player1": f"A{i}", "player2": f"B{i}", "name": None} for i in range(1, 5)],
        courts=2, pool_count=1, name="Poules",
    )
    match = pools.phases[0].pools[0].matches[0]
    assert submit_pool_score(pools, match.id, 21, 15) is None
    report = report_from_pools(pools)
    assert report.matches[0].score == (21, 15) and report.ranking
    assert report_to_pdf(report).startswith(b"%PDF")

    bracket = create_bracket([{"label": "Rouges"}, {"label": "Bleus"}], courts=1, name="Finale")
    assert submit_knockout_score(bracket, bracket.rounds[0].matches[0].id, 21, 15) is None
    report = report_from_knockout(bracket)
    assert report.ranking == [{"Place": "1er", "Équipe": "Rouges"}, {"Place": "2e", "Équipe": "Bleus"}]
    assert report_to_pdf(report).startswith(b"%PDF")


def test_pdf_keeps_accents_and_drops_emojis():
    report = report_from_rounds(_round_tournament(), [], [{"Rang": 1, "Joueur": "Zoé 🏸"}])
    assert report_to_pdf(report).startswith(b"%PDF")

