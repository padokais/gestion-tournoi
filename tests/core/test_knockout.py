"""Tests pour le tableau à élimination directe."""
import pytest
from knockout_models import KnockoutBracket
from knockout_generator import _bracket_seed_order
from knockout_workflow import (
    create_bracket,
    submit_match_score,
    reset_match_score,
    next_pending_matches,
    final_result,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _teams(n: int) -> list[dict]:
    return [{"label": f"Équipe {i + 1}"} for i in range(n)]


def _play_round(bracket: KnockoutBracket) -> None:
    """Joue tous les matchs du tour courant (seed 1 gagne toujours)."""
    rnd = bracket.current_round
    if rnd is None:
        return
    for match in rnd.matches:
        if not match.is_played and match.team1 and match.team2:
            submit_match_score(bracket, match.id, 15, 10)


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------

class TestBracketSeedOrder:
    def test_size_2(self):
        assert _bracket_seed_order(2) == [0, 1]

    def test_size_4(self):
        order = _bracket_seed_order(4)
        assert len(order) == 4
        assert set(order) == {0, 1, 2, 3}

    def test_size_8_top_seeds_separated(self):
        order = _bracket_seed_order(8)
        # seeds 0 and 1 (best) must not be in the same match (adjacent pair)
        pairs = [(order[i], order[i + 1]) for i in range(0, 8, 2)]
        for a, b in pairs:
            assert not (a in (0, 1) and b in (0, 1)), "Top 2 seeds in same first-round match"


# ---------------------------------------------------------------------------
# Génération du bracket
# ---------------------------------------------------------------------------

class TestGenerateBracket:
    def test_two_teams(self):
        b = create_bracket(_teams(2), courts=1)
        assert len(b.rounds) == 1
        assert len(b.rounds[0].matches) == 1

    def test_four_teams(self):
        b = create_bracket(_teams(4), courts=2)
        assert len(b.rounds) == 2
        assert len(b.rounds[0].matches) == 2
        assert len(b.rounds[1].matches) == 1

    def test_eight_teams(self):
        b = create_bracket(_teams(8), courts=4)
        assert len(b.rounds) == 3
        assert [len(r.matches) for r in b.rounds] == [4, 2, 1]

    def test_bracket_size_power_of_2(self):
        # 5 teams → bracket size 8 (3 byes)
        b = create_bracket(_teams(5), courts=2)
        assert len(b.rounds) == 3
        byes = sum(1 for m in b.rounds[0].matches if m.is_bye)
        assert byes == 3

    def test_byes_give_top_seeds_free_pass(self):
        # 5 teams → seeds 1,2,3 get byes (top seeds advance without playing)
        b = create_bracket(_teams(5), courts=2)
        bye_teams = {m.team1.label for m in b.rounds[0].matches if m.is_bye}
        assert "Équipe 1" in bye_teams  # top seed gets a bye

    def test_all_teams_in_round1(self):
        b = create_bracket(_teams(8), courts=4)
        team_ids = {t.id for t in b.teams}
        r1_ids = {t.id for m in b.rounds[0].matches for t in (m.team1, m.team2) if t}
        assert team_ids == r1_ids

    def test_raises_fewer_than_2_teams(self):
        with pytest.raises(ValueError):
            create_bracket(_teams(1), courts=1)

    def test_round_names(self):
        b = create_bracket(_teams(8), courts=4)
        assert b.rounds[-1].name == "Finale"
        assert b.rounds[-2].name == "Demi-finales"
        assert b.rounds[-3].name == "Quarts de finale"

    def test_with_third_place(self):
        b = create_bracket(_teams(4), courts=2, with_third_place=True)
        final_round = b.rounds[-1]
        assert any(m.position == 0 for m in final_round.matches)


# ---------------------------------------------------------------------------
# Soumission des scores
# ---------------------------------------------------------------------------

class TestSubmitScore:
    def test_valid_score_advances_winner(self):
        b = create_bracket(_teams(4), courts=2)
        m = b.rounds[0].matches[0]
        error = submit_match_score(b, m.id, 15, 10)
        assert error is None
        assert m.is_played
        # Le vainqueur doit être dans le tour suivant
        assert b.rounds[1].matches[0].team1 is not None or b.rounds[1].matches[0].team2 is not None

    def test_invalid_score_returns_error(self):
        b = create_bracket(_teams(4), courts=2)
        m = b.rounds[0].matches[0]
        error = submit_match_score(b, m.id, 10, 10)
        assert error is not None
        assert not m.is_played

    def test_cannot_submit_twice(self):
        b = create_bracket(_teams(4), courts=2)
        m = b.rounds[0].matches[0]
        submit_match_score(b, m.id, 15, 10)
        error = submit_match_score(b, m.id, 15, 5)
        assert error is not None

    def test_winner_placed_in_correct_slot(self):
        b = create_bracket(_teams(4), courts=2)
        # Match 1 (position 1, odd) → team1 of next match
        m1, m2 = b.rounds[0].matches
        submit_match_score(b, m1.id, 15, 10)
        assert b.rounds[1].matches[0].team1 == m1.winner
        # Match 2 (position 2, even) → team2 of next match
        submit_match_score(b, m2.id, 15, 10)
        assert b.rounds[1].matches[0].team2 == m2.winner


# ---------------------------------------------------------------------------
# Reset
# ---------------------------------------------------------------------------

class TestResetScore:
    def test_reset_clears_score(self):
        b = create_bracket(_teams(4), courts=2)
        m = b.rounds[0].matches[0]
        submit_match_score(b, m.id, 15, 10)
        reset_match_score(b, m.id)
        assert not m.is_played

    def test_reset_removes_winner_from_next_round(self):
        b = create_bracket(_teams(4), courts=2)
        m = b.rounds[0].matches[0]
        submit_match_score(b, m.id, 15, 10)
        reset_match_score(b, m.id)
        assert b.rounds[1].matches[0].team1 is None

    def test_refused_reset_keeps_the_score(self):
        b = create_bracket(_teams(4), courts=2)
        _play_round(b)
        _play_round(b)  # finale jouée
        m = b.rounds[0].matches[0]
        assert reset_match_score(b, m.id) is not None
        assert m.is_played and b.rounds[1].matches[0].team1 == m.winner


# ---------------------------------------------------------------------------
# Progression complète
# ---------------------------------------------------------------------------

class TestFullBracket:
    def test_complete_8_team_bracket(self):
        b = create_bracket(_teams(8), courts=4)
        for _ in range(3):  # 3 tours
            _play_round(b)
        assert b.is_complete
        assert b.winner is not None

    def test_current_round_advances(self):
        b = create_bracket(_teams(4), courts=2)
        assert b.current_round.number == 1
        _play_round(b)
        assert b.current_round.number == 2

    def test_next_pending_matches(self):
        b = create_bracket(_teams(4), courts=2)
        pending = next_pending_matches(b)
        assert len(pending) == 2  # 2 matchs jouables en QF (pas de byes)

    def test_next_pending_excludes_byes(self):
        b = create_bracket(_teams(5), courts=2)  # 3 byes
        pending = next_pending_matches(b)
        assert all(not m.is_bye for m in pending)

    def test_final_result(self):
        b = create_bracket(_teams(4), courts=2)
        _play_round(b)
        _play_round(b)
        res = final_result(b)
        assert res["winner"] is not None
        assert res["runner_up"] is not None

    def test_bracket_complete_after_all_rounds(self):
        b = create_bracket(_teams(8), courts=4)
        assert not b.is_complete
        for _ in range(3):
            _play_round(b)
        assert b.is_complete

    def test_winner_is_seed_1_when_always_wins(self):
        b = create_bracket(_teams(8), courts=4)
        for _ in range(3):
            _play_round(b)
        assert b.winner.label == "Équipe 1"


# ---------------------------------------------------------------------------
# Petite finale (3e place)
# ---------------------------------------------------------------------------

class TestThirdPlace:
    def test_third_place_teams_are_sf_losers(self):
        b = create_bracket(_teams(4), courts=2, with_third_place=True)
        _play_round(b)   # demi-finales
        third = b.third_place_match
        assert third is not None
        assert third.team1 is not None
        assert third.team2 is not None

    def test_third_place_result(self):
        b = create_bracket(_teams(4), courts=2, with_third_place=True)
        _play_round(b)
        third = b.third_place_match
        submit_match_score(b, third.id, 15, 10)
        res = final_result(b)
        # Finale pas encore jouée mais petite finale oui
        assert res["third"] is not None
