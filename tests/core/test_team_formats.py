from collections import Counter
from io import BytesIO

import pytest
from openpyxl import load_workbook

from team_formats import (
    CONSOLATION_BRACKET,
    FORMAT_KNOCKOUT,
    FORMAT_ROUND_ROBIN,
    FORMAT_SWISS,
    MAIN_BRACKET,
    ScoreRules,
    can_start_next_round,
    clear_score,
    create_team_tournament,
    draw_random_teams,
    export_to_bytes,
    is_finished,
    knockout_first_round,
    knockout_rows,
    parse_teams_text,
    pending_games,
    record_score,
    rounds,
    sport_rules,
    standings_rows,
    start_next_round,
    suggested_swiss_rounds,
    tournament_from_dict,
    tournament_to_dict,
)


def _teams(count: int, size: int = 2) -> list[dict]:
    return [
        {"players": [f"J{team}-{slot}" for slot in range(size)], "name": f"Équipe {team}"}
        for team in range(1, count + 1)
    ]


def _play_all(tournament, favour_low_ids: bool = True) -> None:
    """Joue tous les matchs en cours ; l'équipe au plus petit id gagne."""
    rules = tournament.rules
    win = rules.target or 1
    for game in pending_games(tournament):
        team1_wins = (game.team1 < game.team2) == favour_low_ids
        if rules.winner_only:
            record_score(tournament, game.id, int(team1_wins), int(not team1_wins))
        else:
            loser_score = max(0, win - max(rules.min_lead, 1) - 3)
            record_score(
                tournament,
                game.id,
                win if team1_wins else loser_score,
                loser_score if team1_wins else win,
            )


def _run_to_the_end(tournament) -> None:
    for _ in range(50):
        _play_all(tournament)
        if not can_start_next_round(tournament):
            if not pending_games(tournament):
                break
            continue
        start_next_round(tournament)
    assert is_finished(tournament)


@pytest.mark.parametrize(
    ("sport", "valid", "invalid"),
    [
        ("petanque", [(13, 0), (12, 13)], [(13, 13), (14, 2), (11, 9)]),
        ("molkky", [(50, 37)], [(49, 30), (51, 20)]),
        ("palet", [(12, 11)], [(13, 4)]),
        ("badminton", [(21, 19), (23, 21), (30, 29)], [(21, 20), (24, 20), (31, 29)]),
        ("libre", [(3, 2), (0, 1)], [(2, 2)]),
        ("gagnant", [(1, 0)], [(2, 0), (0, 0)]),
    ],
)
def test_score_rules_follow_each_sport(sport, valid, invalid):
    rules = sport_rules(sport)
    assert all(rules.is_valid(*score) for score in valid)
    assert not any(rules.is_valid(*score) for score in invalid)
    assert rules.hint()


def test_teams_text_accepts_names_and_checks_team_size():
    teams = parse_teams_text("Les Boules : Ana, Bob, Céline\nDan + Eva + Fred\n", 3)
    assert teams == [
        {"players": ["Ana", "Bob", "Céline"], "name": "Les Boules"},
        {"players": ["Dan", "Eva", "Fred"], "name": None},
    ]
    with pytest.raises(ValueError, match="Ligne 1 : 2 joueur"):
        parse_teams_text("Ana, Bob", 3)
    assert parse_teams_text("Ana\nBob", 1) == [
        {"players": ["Ana"], "name": None},
        {"players": ["Bob"], "name": None},
    ]


def test_random_teams_use_every_player_once():
    names = [f"P{i}" for i in range(12)]
    teams = draw_random_teams(names, 3, seed=4)
    assert len(teams) == 4
    assert sorted(p for t in teams for p in t["players"]) == sorted(names)
    with pytest.raises(ValueError, match="il en manque 2"):
        draw_random_teams(names[:10], 4)


def test_a_player_cannot_be_in_two_teams():
    teams = [{"players": ["Ana", "Bob"]}, {"players": ["ana", "Cid"]}]
    with pytest.raises(ValueError, match="plusieurs équipes"):
        create_team_tournament(FORMAT_SWISS, teams, 2)


@pytest.mark.parametrize("team_count", [5, 6])
def test_round_robin_meets_everyone_once(team_count):
    tournament = create_team_tournament(FORMAT_ROUND_ROBIN, _teams(team_count), 2, seed=1)
    real = [g for g in tournament.games if not g.is_bye]
    pairs = Counter(frozenset((g.team1, g.team2)) for g in real)
    assert len(pairs) == team_count * (team_count - 1) // 2
    assert set(pairs.values()) == {1}
    for games in rounds(tournament):
        playing = [t for g in games for t in (g.team1, g.team2) if t is not None]
        assert len(playing) == len(set(playing))
    _run_to_the_end(tournament)
    assert standings_rows(tournament)[0]["Équipe"] == "Équipe 1"


def test_round_robin_scores_stay_correctable():
    tournament = create_team_tournament(FORMAT_ROUND_ROBIN, _teams(4), 2, rules=sport_rules("petanque"))
    _run_to_the_end(tournament)
    game = tournament.games[0]
    clear_score(tournament, game.id)
    assert pending_games(tournament) == [game]


def test_swiss_avoids_rematches_and_gives_each_bye_once():
    tournament = create_team_tournament(
        FORMAT_SWISS, _teams(7, 3), 3, rules=sport_rules("petanque"), team_size=3, rounds=4, seed=3
    )
    _run_to_the_end(tournament)

    assert len(rounds(tournament)) == 4
    real = [frozenset((g.team1, g.team2)) for g in tournament.games if not g.is_bye]
    assert len(real) == len(set(real))
    byes = [g.winner for g in tournament.games if g.is_bye]
    assert len(byes) == 4 and len(set(byes)) == 4
    rows = standings_rows(tournament)
    assert rows[0]["Équipe"] == "Équipe 1"
    assert {"Buchholz", "Diff.", "Joueurs"} <= set(rows[0])


def test_swiss_pairs_teams_with_the_same_record():
    tournament = create_team_tournament(FORMAT_SWISS, _teams(8), 4, rounds=3, seed=7)
    _play_all(tournament)
    start_next_round(tournament)
    wins = {row["Équipe"]: row["Victoires"] for row in standings_rows(tournament)}
    for game in rounds(tournament)[1]:
        assert wins[tournament.label(game.team1)] == wins[tournament.label(game.team2)]


def test_swiss_result_cannot_change_after_next_draw():
    tournament = create_team_tournament(FORMAT_SWISS, _teams(4), 2, rounds=2, seed=2)
    _play_all(tournament)
    first = rounds(tournament)[0][0]
    start_next_round(tournament)
    with pytest.raises(ValueError, match="tour suivant"):
        record_score(tournament, first.id, 0, 1)


def test_suggested_swiss_rounds():
    assert [suggested_swiss_rounds(n) for n in (2, 4, 8, 16, 30)] == [1, 3, 4, 5, 6]


def test_knockout_byes_go_to_top_seeds():
    pairs = knockout_first_round([1, 2, 3, 4, 5, 6])
    assert pairs == [(1, None), (4, 5), (2, None), (3, 6)]


def test_knockout_with_consolation_runs_to_the_end():
    tournament = create_team_tournament(
        FORMAT_KNOCKOUT, _teams(6), 2, rules=sport_rules("molkky"), shuffle=False
    )
    first_round_losers = {g.team1 for g in tournament.games if not g.is_bye} | {
        g.team2 for g in tournament.games if not g.is_bye
    }
    _play_all(tournament)
    start_next_round(tournament)
    consolation = rounds(tournament, CONSOLATION_BRACKET)
    assert consolation and all(
        {g.team1, g.team2} <= first_round_losers for g in consolation[0] if not g.is_bye
    )
    _run_to_the_end(tournament)

    main = knockout_rows(tournament, MAIN_BRACKET)
    assert [row["Rang"] for row in main] == ["1", "2", "3-4", "3-4", "5-6", "5-6"]
    assert main[0]["Équipe"] == "Équipe 1" and main[0]["Parcours"] == "Vainqueur"
    assert knockout_rows(tournament, CONSOLATION_BRACKET)[0]["Rang"] == "1"


def test_knockout_ranking_marks_teams_still_in_play():
    tournament = create_team_tournament(FORMAT_KNOCKOUT, _teams(4), 2, shuffle=False, consolation=False)
    _play_all(tournament)
    start_next_round(tournament)
    parcours = {row["Équipe"]: row["Parcours"] for row in knockout_rows(tournament)}
    assert parcours["Équipe 1"] == "Finale (en lice)"
    assert parcours["Équipe 4"] == "Demi-finale"


def test_main_bracket_does_not_wait_for_the_consolation():
    tournament = create_team_tournament(FORMAT_KNOCKOUT, _teams(8), 4, shuffle=False)
    _play_all(tournament)
    start_next_round(tournament)  # quarts terminés : demies + consolante
    for game in rounds(tournament, MAIN_BRACKET)[-1]:
        record_score(tournament, game.id, 1, 0) if game.team1 < game.team2 else record_score(
            tournament, game.id, 0, 1
        )
    assert can_start_next_round(tournament)
    created = start_next_round(tournament)
    assert [g.bracket for g in created] == [MAIN_BRACKET]


def test_invalid_score_is_refused_with_the_rule():
    tournament = create_team_tournament(FORMAT_SWISS, _teams(4), 2, rules=sport_rules("petanque"))
    with pytest.raises(ValueError, match="13 points"):
        record_score(tournament, tournament.games[0].id, 11, 9)


def test_save_and_reload_keep_everything():
    tournament = create_team_tournament(
        FORMAT_KNOCKOUT, _teams(5, 4), 2, rules=ScoreRules("libre"), team_size=4, name="Coupe", seed=9
    )
    _play_all(tournament)
    restored = tournament_from_dict(tournament_to_dict(tournament))
    assert tournament_to_dict(restored) | {"saved_at": 0} == tournament_to_dict(tournament) | {"saved_at": 0}
    assert can_start_next_round(restored)


def test_excel_export_has_matches_and_ranking():
    tournament = create_team_tournament(FORMAT_KNOCKOUT, _teams(6), 3, shuffle=False)
    _run_to_the_end(tournament)
    workbook = load_workbook(BytesIO(export_to_bytes(tournament)))
    assert workbook.sheetnames == ["Tournoi", "Matchs", "Classement", "Consolante"]
    assert workbook["Classement"]["B2"].value == "Équipe 1"


def test_extra_games_wait_for_the_first_free_court():
    from team_formats import games_on_court, games_waiting

    tournament = create_team_tournament(FORMAT_ROUND_ROBIN, _teams(8), 2, shuffle=False)
    assert [g.court for g in games_on_court(tournament)] == [1, 2]
    assert len(games_waiting(tournament)) == 2
    second_court = games_on_court(tournament)[1]
    record_score(tournament, second_court.id, 1, 0)
    assert [g.court for g in games_on_court(tournament)] == [1, 2]
    assert len(games_waiting(tournament)) == 1


def _players(count: int) -> list[dict]:
    return [{"players": [f"P{i}"]} for i in range(1, count + 1)]


def test_melee_draws_new_teams_without_repeating_partners():
    from team_formats import FORMAT_MELEE

    tournament = create_team_tournament(
        FORMAT_MELEE, _players(24), 4, rules=sport_rules("petanque"), team_size=3, rounds=4, seed=11
    )
    _run_to_the_end(tournament)

    partners = Counter()
    for game in tournament.games:
        for side in (game.team1, game.team2):
            members = tournament.entrant(side).members
            assert len(members) == 3
            for i, first in enumerate(members):
                for second in members[i + 1:]:
                    partners[frozenset((first, second))] += 1
    assert max(partners.values()) == 1
    assert len(rounds(tournament)) == 4


def test_melee_shares_rests_fairly_and_ranks_players():
    from team_formats import FORMAT_MELEE, melee_layout, melee_resting

    assert melee_layout(13, 2) == (3, 1)
    tournament = create_team_tournament(FORMAT_MELEE, _players(13), 3, rules=sport_rules("molkky"), rounds=6, seed=2)
    _run_to_the_end(tournament)

    rows = standings_rows(tournament)
    assert len(rows) == 13 and rows[0]["Rang"] == 1
    rests = [row["Repos"] for row in rows]
    assert sum(rests) == 6 and max(rests) <= 1
    assert all(row["Joués"] + row["Repos"] == 6 for row in rows)
    assert len(melee_resting(tournament, 1)) == 1


def test_melee_scores_stay_correctable_and_survive_a_save():
    from team_formats import FORMAT_MELEE

    tournament = create_team_tournament(FORMAT_MELEE, _players(8), 2, rounds=2, seed=4)
    _play_all(tournament)
    start_next_round(tournament)
    clear_score(tournament, tournament.games[0].id)  # correction d'une partie déjà passée
    restored = tournament_from_dict(tournament_to_dict(tournament))
    assert standings_rows(restored) == standings_rows(tournament)
    assert restored.rests == tournament.rests


def test_melee_needs_enough_players():
    from team_formats import FORMAT_MELEE

    with pytest.raises(ValueError, match="au moins 8 joueurs"):
        create_team_tournament(FORMAT_MELEE, _players(7), 2, team_size=4)


def test_yaml_settings_round_trip():
    import yaml

    from team_formats import settings_to_yaml_data, yaml_settings

    teams = [{"players": ["Ana", "Bob", "Cid"], "name": "Les As"}, {"players": ["Dan", "Eva", "Fay"], "name": None}]
    data = settings_to_yaml_data(
        FORMAT_SWISS, name="Concours", date="2026-12-20", courts=4, sport="petanque",
        team_size=3, rules=sport_rules("petanque"), rounds=4, teams=teams,
    )
    settings = yaml_settings(yaml.safe_load(yaml.safe_dump(data, allow_unicode=True)))
    assert settings["teams"] == teams
    assert (settings["sport"], settings["team_size"], settings["rounds"], settings["target"]) == ("petanque", 3, 4, 13)


def test_yaml_settings_accept_pool_style_teams_and_unknown_game():
    from team_formats import yaml_settings

    settings = yaml_settings({
        "tournoi": {"mode": "championnat", "jeu": "fléchettes"},
        "equipes": [{"joueur1": "Ana", "joueur2": "Bob", "nom": "AB"}],
    })
    assert settings["sport"] == "libre"
    assert settings["teams"] == [{"players": ["Ana", "Bob"], "name": "AB"}]


def test_pools_then_bracket_runs_to_the_end():
    from team_formats import FORMAT_POOLS, pool_brackets, pool_rows, split_into_pools

    assert split_into_pools(list(range(1, 9)), 2) == [[1, 4, 5, 8], [2, 3, 6, 7]]
    tournament = create_team_tournament(
        FORMAT_POOLS, _teams(12, 3), 4, rules=sport_rules("petanque"), team_size=3,
        pool_count=3, qualifiers=2, shuffle=False,
    )
    assert len(pool_brackets(tournament)) == 3
    assert len([g for g in tournament.games if not g.is_bye]) == 3 * 6
    assert not can_start_next_round(tournament)

    # Jamais deux fois la même équipe sur les terrains en même temps.
    from team_formats import games_on_court

    while on_court := games_on_court(tournament):
        teams = [t for g in on_court for t in (g.team1, g.team2)]
        assert len(teams) == len(set(teams))
        game = on_court[0]
        record_score(tournament, game.id, 13, 5) if game.team1 < game.team2 else record_score(tournament, game.id, 5, 13)

    winners = [pool_rows(tournament, b)[0]["Équipe"] for b in pool_brackets(tournament)]
    assert winners == ["Équipe 1", "Équipe 2", "Équipe 3"]
    created = start_next_round(tournament)
    main = [g for g in created if g.bracket == MAIN_BRACKET]
    assert len(main) == 4 and sum(g.is_bye for g in main) == 2  # 6 qualifiés -> tableau de 8
    assert any(g.bracket == CONSOLATION_BRACKET for g in created)

    with pytest.raises(ValueError, match="tour suivant"):
        record_score(tournament, tournament.games[0].id, 0, 13)
    _run_to_the_end(tournament)
    assert standings_rows(tournament)[0]["Équipe"] == "Équipe 1"
    restored = tournament_from_dict(tournament_to_dict(tournament))
    assert standings_rows(restored) == standings_rows(tournament)
    assert "Poules" in load_workbook(BytesIO(export_to_bytes(tournament))).sheetnames


def test_pools_reject_impossible_settings():
    from team_formats import FORMAT_POOLS

    with pytest.raises(ValueError, match="au moins 2 équipes par poule"):
        create_team_tournament(FORMAT_POOLS, _teams(5), 2, pool_count=3)
    with pytest.raises(ValueError, match="Trop de qualifiés"):
        create_team_tournament(FORMAT_POOLS, _teams(8), 2, pool_count=2, qualifiers=5)


def test_forfeit_gives_remaining_games_to_opponents():
    from team_formats import declare_forfeit

    tournament = create_team_tournament(FORMAT_ROUND_ROBIN, _teams(4), 2, rules=sport_rules("petanque"), shuffle=False)
    awarded = declare_forfeit(tournament, 2)
    assert len(awarded) == 3
    assert all(g.is_played and g.winner != 2 and 13 in (g.score1, g.score2) for g in awarded)
    with pytest.raises(ValueError, match="déjà déclaré forfait"):
        declare_forfeit(tournament, 2)


def test_swiss_stops_pairing_a_withdrawn_team():
    from team_formats import declare_forfeit

    tournament = create_team_tournament(FORMAT_SWISS, _teams(6), 3, rounds=3, seed=1)
    _play_all(tournament)
    declare_forfeit(tournament, 4)
    start_next_round(tournament)
    second = rounds(tournament)[1]
    assert all(4 not in (g.team1, g.team2) for g in second)
    assert sum(g.is_bye for g in second) == 1  # 5 équipes restantes : un exempt


def test_knockout_forfeit_reaches_the_next_round():
    from team_formats import declare_forfeit

    tournament = create_team_tournament(FORMAT_KNOCKOUT, _teams(4), 2, shuffle=False, consolation=False)
    _play_all(tournament)  # 1 et 2 en finale
    declare_forfeit(tournament, 1)
    final = start_next_round(tournament)[0]
    assert final.is_played and final.winner == 2
    assert is_finished(tournament)


def test_melee_paused_players_are_not_drawn():
    from team_formats import FORMAT_MELEE, set_melee_paused

    tournament = create_team_tournament(FORMAT_MELEE, _players(10), 2, team_size=2, rounds=3, seed=3)
    _play_all(tournament)
    set_melee_paused(tournament, [1, 2])
    start_next_round(tournament)
    drawn = {m for g in rounds(tournament)[1] for side in (g.team1, g.team2) for m in tournament.entrant(side).members}
    assert not drawn & {1, 2} and len(drawn) == 8
    assert tournament.rests[2] == []
    with pytest.raises(ValueError, match="au moins 4 joueurs"):
        set_melee_paused(tournament, list(range(1, 8)))
    assert tournament_from_dict(tournament_to_dict(tournament)).absent == [1, 2]


@pytest.mark.parametrize("tournament_format", [FORMAT_SWISS, FORMAT_KNOCKOUT, "melee", "poules_tableau"])
def test_last_draw_can_be_undone_until_a_score_is_entered(tournament_format):
    from team_formats import can_undo_last_round, undo_last_round

    teams = _players(12) if tournament_format == "melee" else _teams(8)
    tournament = create_team_tournament(tournament_format, teams, 4, rounds=3, seed=5, pool_count=2)
    assert not can_undo_last_round(tournament)  # rien à annuler au départ
    for _ in range(10):
        _play_all(tournament)
        if not pending_games(tournament):
            break
    before = tournament_to_dict(tournament)
    created = start_next_round(tournament)
    assert can_undo_last_round(tournament)
    undo_last_round(tournament)
    assert tournament_to_dict(tournament) | {"saved_at": 0, "last_batch": 0} == before | {"saved_at": 0, "last_batch": 0}

    created = start_next_round(tournament)
    game = next(g for g in created if not g.is_bye)
    record_score(tournament, game.id, *( (1, 0) if not tournament.rules.target else (tournament.rules.target, 0)))
    assert not can_undo_last_round(tournament)
    with pytest.raises(ValueError, match="déjà saisis"):
        undo_last_round(tournament)
