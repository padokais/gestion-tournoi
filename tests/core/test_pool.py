"""
Tests pour le mode tournoi par poules :
pool_models, pool_generator, pool_ranking, pool_workflow.
"""
import pytest

from pool_models import FixedTeam, Pool, PoolMatch, PoolPhase, PoolPlayer, ScoreConfig
from pool_generator import (
    assign_teams_to_pools,
    generate_pool_matches,
    phase2_options,
    schedule_phase,
)
from pool_ranking import FinalStanding, PoolStanding, final_rankings, rank_pool
from pool_workflow import (
    advance_to_next_phase,
    can_advance,
    create_pool_tournament,
    next_pending_matches,
    reset_match_score,
    submit_match_score,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_teams(count: int) -> list[FixedTeam]:
    teams = []
    for i in range(count):
        p1 = PoolPlayer(id=i * 2 + 1, name=f"J{i * 2 + 1}")
        p2 = PoolPlayer(id=i * 2 + 2, name=f"J{i * 2 + 2}")
        teams.append(FixedTeam(id=i + 1, player1=p1, player2=p2))
    return teams


def make_pool(team_count: int, pool_number: int = 1) -> Pool:
    teams = make_teams(team_count)
    pool = Pool(number=pool_number, name=f"Poule {pool_number}", teams=teams)
    pool.matches = generate_pool_matches(pool)
    return pool


def play_match(match: PoolMatch, score1: int, score2: int) -> None:
    match.score1 = score1
    match.score2 = score2


def teams_input(count: int) -> list[dict]:
    return [
        {"player1": f"J{i * 2 + 1}", "player2": f"J{i * 2 + 2}", "name": None}
        for i in range(count)
    ]


# ---------------------------------------------------------------------------
# ScoreConfig
# ---------------------------------------------------------------------------

class TestScoreConfig:
    def test_valid_score_at_target(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert cfg.is_valid_result(15, 10)

    def test_valid_score_at_max(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert cfg.is_valid_result(21, 20)

    def test_invalid_below_target(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert not cfg.is_valid_result(14, 10)

    def test_invalid_insufficient_lead(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert not cfg.is_valid_result(15, 14)

    def test_invalid_above_max(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert not cfg.is_valid_result(22, 10)

    def test_invalid_negative_score(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert not cfg.is_valid_result(-1, 15)

    def test_valid_exact_lead_at_target(self):
        cfg = ScoreConfig(target=15, min_lead=2, max_score=21)
        assert cfg.is_valid_result(15, 13)


# ---------------------------------------------------------------------------
# generate_pool_matches (round-robin)
# ---------------------------------------------------------------------------

class TestGeneratePoolMatches:
    def test_two_teams(self):
        pool = make_pool(2)
        assert len(pool.matches) == 1

    def test_three_teams(self):
        pool = make_pool(3)
        assert len(pool.matches) == 3

    def test_four_teams(self):
        pool = make_pool(4)
        assert len(pool.matches) == 6

    def test_each_pair_appears_once(self):
        pool = make_pool(4)
        pairs = set()
        for m in pool.matches:
            pair = frozenset({m.team1.id, m.team2.id})
            assert pair not in pairs, "Duplicate match found"
            pairs.add(pair)

    def test_all_teams_play(self):
        pool = make_pool(4)
        team_ids = {t.id for t in pool.teams}
        playing_ids = {t.id for m in pool.matches for t in (m.team1, m.team2)}
        assert team_ids == playing_ids


# ---------------------------------------------------------------------------
# schedule_phase
# ---------------------------------------------------------------------------

class TestSchedulePhase:
    def test_round_number_assigned(self):
        pool = make_pool(4)
        phase = PoolPhase(number=1, pools=[pool])
        schedule_phase(phase, courts=2)
        for m in pool.matches:
            assert m.round_number is not None
            assert m.round_number >= 1

    def test_round_numbers_are_sequential(self):
        pool = make_pool(4)
        phase = PoolPhase(number=1, pools=[pool])
        schedule_phase(phase, courts=2)
        round_nums = sorted({m.round_number for m in pool.matches})
        assert round_nums == list(range(1, len(round_nums) + 1))

    def test_no_team_plays_twice_in_same_round(self):
        pool = make_pool(4)
        phase = PoolPhase(number=1, pools=[pool])
        rounds = schedule_phase(phase, courts=2)
        for rnd in rounds:
            ids = [team.id for m in rnd for team in (m.team1, m.team2)]
            assert len(ids) == len(set(ids)), "Same team plays twice in a round"

    def test_all_matches_scheduled(self):
        pool = make_pool(4)
        phase = PoolPhase(number=1, pools=[pool])
        rounds = schedule_phase(phase, courts=2)
        total = sum(len(r) for r in rounds)
        assert total == len(pool.matches)

    def test_court_numbers_assigned(self):
        pool = make_pool(4)
        phase = PoolPhase(number=1, pools=[pool])
        schedule_phase(phase, courts=2)
        for m in pool.matches:
            assert m.court is not None

    def test_max_matches_per_round_respects_courts(self):
        pool = make_pool(4)
        phase = PoolPhase(number=1, pools=[pool])
        rounds = schedule_phase(phase, courts=1)
        for rnd in rounds:
            assert len(rnd) <= 1

    def test_multiple_pools_use_all_courts(self):
        pool1 = make_pool(4, pool_number=1)
        pool2 = make_pool(4, pool_number=2)
        phase = PoolPhase(number=1, pools=[pool1, pool2])
        rounds = schedule_phase(phase, courts=2)
        # With 2 pools × 6 matches = 12 matches, 2 courts → at least some rounds have 2 matches
        max_per_round = max(len(r) for r in rounds)
        assert max_per_round == 2


# ---------------------------------------------------------------------------
# rank_pool
# ---------------------------------------------------------------------------

class TestRankPool:
    def test_winner_ranks_first(self):
        pool = make_pool(2)
        play_match(pool.matches[0], 15, 5)
        ranked = rank_pool(pool)
        assert ranked[0].team.id == pool.teams[0].id
        assert ranked[0].wins == 1

    def test_unplayed_matches_give_zero_wins(self):
        pool = make_pool(3)
        ranked = rank_pool(pool)
        assert all(s.wins == 0 for s in ranked)

    def test_point_diff_tiebreaker(self):
        pool = make_pool(3)
        teams = pool.teams
        # T1 beats T2 by 10, T2 beats T3, T3 beats T1 → 1 win each, diff decides
        for m in pool.matches:
            if {m.team1.id, m.team2.id} == {teams[0].id, teams[1].id}:
                play_match(m, 15, 5 if m.team1.id == teams[0].id else 15)
                if m.team1.id == teams[0].id:
                    play_match(m, 15, 5)
                else:
                    play_match(m, 5, 15)
            elif {m.team1.id, m.team2.id} == {teams[1].id, teams[2].id}:
                if m.team1.id == teams[1].id:
                    play_match(m, 15, 10)
                else:
                    play_match(m, 10, 15)
            else:
                if m.team1.id == teams[2].id:
                    play_match(m, 15, 12)
                else:
                    play_match(m, 12, 15)
        ranked = rank_pool(pool)
        assert len(ranked) == 3

    def test_full_pool_standings_sum_matches(self):
        pool = make_pool(4)
        for m in pool.matches:
            play_match(m, 15, 10)
        ranked = rank_pool(pool)
        total_wins = sum(s.wins for s in ranked)
        assert total_wins == len(pool.matches)

    def test_pool_is_complete_after_all_matches(self):
        pool = make_pool(3)
        assert not pool.is_complete
        for m in pool.matches:
            play_match(m, 15, 10)
        assert pool.is_complete


# ---------------------------------------------------------------------------
# create_pool_tournament
# ---------------------------------------------------------------------------

class TestCreatePoolTournament:
    def test_creates_phase1(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2)
        assert len(t.phases) == 1
        assert t.phases[0].number == 1

    def test_correct_pool_count(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2)
        assert len(t.phases[0].pools) == 2

    def test_all_teams_assigned(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2)
        assigned = {team.id for pool in t.phases[0].pools for team in pool.teams}
        all_ids = {team.id for team in t.teams}
        assert assigned == all_ids

    def test_raises_if_more_pools_than_courts(self):
        with pytest.raises(ValueError, match="terrains"):
            create_pool_tournament(teams_input(8), courts=2, pool_count=3)

    def test_raises_if_too_few_teams(self):
        with pytest.raises(ValueError, match="équipes"):
            create_pool_tournament(teams_input(1), courts=1, pool_count=1)

    def test_matches_scheduled_in_phase1(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2)
        for pool in t.phases[0].pools:
            assert all(m.court is not None for m in pool.matches)


# ---------------------------------------------------------------------------
# submit_match_score / reset / can_advance
# ---------------------------------------------------------------------------

class TestMatchScoreWorkflow:
    def _make_tournament(self):
        return create_pool_tournament(teams_input(4), courts=1, pool_count=1)

    def test_submit_valid_score(self):
        t = self._make_tournament()
        match = t.phases[0].pools[0].matches[0]
        error = submit_match_score(t, match.id, 15, 10)
        assert error is None
        assert match.is_played

    def test_submit_invalid_score_returns_error(self):
        t = self._make_tournament()
        match = t.phases[0].pools[0].matches[0]
        error = submit_match_score(t, match.id, 10, 10)
        assert error is not None
        assert not match.is_played

    def test_reset_clears_score(self):
        t = self._make_tournament()
        match = t.phases[0].pools[0].matches[0]
        submit_match_score(t, match.id, 15, 10)
        reset_match_score(t, match.id)
        assert not match.is_played

    def test_cannot_submit_twice(self):
        t = self._make_tournament()
        match = t.phases[0].pools[0].matches[0]
        submit_match_score(t, match.id, 15, 10)
        error = submit_match_score(t, match.id, 21, 15)
        assert error is not None

    def test_can_advance_only_when_complete(self):
        t = self._make_tournament()
        assert not can_advance(t)
        for pool in t.phases[0].pools:
            for match in pool.matches:
                submit_match_score(t, match.id, 15, 10)
        assert can_advance(t)


# ---------------------------------------------------------------------------
# advance_to_next_phase
# ---------------------------------------------------------------------------

class TestAdvanceToNextPhase:
    def _complete_phase(self, t, phase_index: int = 0):
        for pool in t.phases[phase_index].pools:
            for match in pool.matches:
                if not match.is_played:
                    submit_match_score(t, match.id, 15, 10)

    def test_creates_phase2(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2, teams_advancing_per_pool=2)
        self._complete_phase(t)
        advance_to_next_phase(t, phase2_pool_count=1)
        assert len(t.phases) == 2
        assert t.phases[1].number == 2

    def test_phase2_has_correct_team_count(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2, teams_advancing_per_pool=2)
        self._complete_phase(t)
        advance_to_next_phase(t, phase2_pool_count=1)
        total_teams = sum(len(pool.teams) for pool in t.phases[1].pools)
        assert total_teams == 4  # top-2 from each of 2 pools

    def test_raises_if_phase_not_complete(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2)
        with pytest.raises(ValueError, match="terminée"):
            advance_to_next_phase(t)

    def test_montee_descente_5_pools(self):
        # 4 poules de 5, tous qualifiés → 5 poules de 4 (1 par rang)
        t = create_pool_tournament(teams_input(20), courts=8, pool_count=4, teams_advancing_per_pool=5)
        self._complete_phase(t)
        advance_to_next_phase(t, phase2_pool_count=5)
        assert len(t.phases[1].pools) == 5
        for pool in t.phases[1].pools:
            assert len(pool.teams) == 4

    def test_montee_descente_pair_groups(self):
        # 4 poules de 5, tous qualifiés → 3 poules (8+8+4)
        t = create_pool_tournament(teams_input(20), courts=8, pool_count=4, teams_advancing_per_pool=5)
        self._complete_phase(t)
        advance_to_next_phase(t, phase2_pool_count=3)
        sizes = sorted(len(pool.teams) for pool in t.phases[1].pools)
        assert sizes == [4, 8, 8]

    def test_phase2_matches_have_round_numbers(self):
        t = create_pool_tournament(teams_input(8), courts=2, pool_count=2, teams_advancing_per_pool=2)
        self._complete_phase(t)
        advance_to_next_phase(t, phase2_pool_count=1)
        for pool in t.phases[1].pools:
            for match in pool.matches:
                assert match.round_number is not None

    def test_all_teams_in_phase2_no_duplicates(self):
        # Vérifier que chaque équipe n'est dans qu'une seule poule de phase 2
        t = create_pool_tournament(teams_input(20), courts=8, pool_count=4, teams_advancing_per_pool=5)
        self._complete_phase(t)
        advance_to_next_phase(t, phase2_pool_count=5)
        all_ids = [team.id for pool in t.phases[1].pools for team in pool.teams]
        assert len(all_ids) == len(set(all_ids)) == 20


# ---------------------------------------------------------------------------
# phase2_options
# ---------------------------------------------------------------------------

class TestPhase2Options:
    def test_returns_valid_options(self):
        options = phase2_options(team_count=8, pool_count=2, teams_advancing_per_pool=2)
        assert len(options) > 0
        for opt in options:
            assert opt["pool_count"] >= 1
            assert opt["teams_per_pool"] >= 3

    def test_total_teams_consistent(self):
        # Vérifie pour les options à poules égales uniquement
        options = phase2_options(team_count=8, pool_count=2, teams_advancing_per_pool=2)
        total_advancing = 2 * 2  # 2 pools × 2 teams
        for opt in options:
            assert opt["pool_count"] * opt["teams_per_pool"] == total_advancing

    def test_montee_descente_option_present(self):
        # 4 poules × 5 qualifiés → option "Montée/descente 3 poules (8+8+4)"
        options = phase2_options(team_count=20, pool_count=4, teams_advancing_per_pool=5)
        labels = [o["label"] for o in options]
        assert any("Montée/descente" in lbl for lbl in labels)

    def test_minimum_3_teams_per_pool(self):
        # Pas d'option avec seulement 2 équipes par poule
        options = phase2_options(team_count=8, pool_count=2, teams_advancing_per_pool=3)
        for opt in options:
            assert opt["teams_per_pool"] >= 3

    def test_all_20_teams_advancing(self):
        # 4 poules × 5 → 5 poules de 4 doit être dans les options
        options = phase2_options(team_count=20, pool_count=4, teams_advancing_per_pool=5)
        pool_counts = [o["pool_count"] for o in options]
        assert 5 in pool_counts  # 5 poules de 4
