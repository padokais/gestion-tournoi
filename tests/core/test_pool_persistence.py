"""Tests pour la sérialisation JSON et l'export Excel du mode poules."""
import pytest

from pool_models import PoolTournament, ScoreConfig
from pool_workflow import create_pool_tournament, submit_match_score, advance_to_next_phase
from state_persistence import (
    pool_tournament_to_dict,
    pool_tournament_from_dict,
    POOL_STATE_SCHEMA_VERSION,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_tournament(team_count: int = 8, pool_count: int = 2, courts: int = 2,
                     teams_advancing: int = 2) -> PoolTournament:
    teams = [{"player1": f"J{i*2+1}", "player2": f"J{i*2+2}", "name": None}
             for i in range(team_count)]
    return create_pool_tournament(teams, courts=courts, pool_count=pool_count,
                                  teams_advancing_per_pool=teams_advancing)


def _play_all(t: PoolTournament, phase_index: int = 0) -> None:
    for pool in t.phases[phase_index].pools:
        for match in pool.matches:
            if not match.is_played:
                submit_match_score(t, match.id, 15, 10)


# ---------------------------------------------------------------------------
# Sérialisation JSON (roundtrip)
# ---------------------------------------------------------------------------

class TestPoolTournamentSerialization:
    def test_roundtrip_basic(self):
        t = _make_tournament()
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        assert len(t2.teams) == len(t.teams)
        assert len(t2.phases) == len(t.phases)

    def test_schema_version_present(self):
        t = _make_tournament()
        d = pool_tournament_to_dict(t)
        assert d["pool_schema_version"] == POOL_STATE_SCHEMA_VERSION

    def test_scores_preserved(self):
        t = _make_tournament()
        match = t.phases[0].pools[0].matches[0]
        submit_match_score(t, match.id, 15, 7)
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        reloaded = t2.phases[0].pools[0].matches[0]
        assert reloaded.score1 == 15
        assert reloaded.score2 == 7

    def test_round_number_preserved(self):
        t = _make_tournament()
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        for pool_orig, pool_new in zip(t.phases[0].pools, t2.phases[0].pools):
            for m_orig, m_new in zip(pool_orig.matches, pool_new.matches):
                assert m_new.round_number == m_orig.round_number

    def test_court_preserved(self):
        t = _make_tournament()
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        for pool_orig, pool_new in zip(t.phases[0].pools, t2.phases[0].pools):
            for m_orig, m_new in zip(pool_orig.matches, pool_new.matches):
                assert m_new.court == m_orig.court

    def test_score_config_preserved(self):
        t = _make_tournament()
        t.score_config = ScoreConfig(target=21, min_lead=2, max_score=30)
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        assert t2.score_config.target == 21
        assert t2.score_config.max_score == 30

    def test_finished_flag_preserved(self):
        t = _make_tournament()
        t.finished = True
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        assert t2.finished is True

    def test_team_names_preserved(self):
        teams = [{"player1": "Alice", "player2": "Bob", "name": "Paris"},
                 {"player1": "Claire", "player2": "David", "name": "Lyon"},
                 {"player1": "Emma", "player2": "Farid", "name": "Nice"},
                 {"player1": "Gina", "player2": "Hugo", "name": "Lille"}]
        t = create_pool_tournament(teams, courts=2, pool_count=2)
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        names = {team.name for team in t2.teams}
        assert "Paris" in names
        assert "Lyon" in names

    def test_phase2_roundtrip(self):
        t = _make_tournament(team_count=8, pool_count=2, teams_advancing=2)
        _play_all(t)
        advance_to_next_phase(t, phase2_pool_count=1)
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        assert len(t2.phases) == 2
        assert t2.phases[1].number == 2

    def test_invalid_schema_raises(self):
        from state_persistence import StatePersistenceError
        with pytest.raises(StatePersistenceError):
            pool_tournament_from_dict({"pool_schema_version": 999})

    def test_teams_by_id_consistent(self):
        t = _make_tournament()
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        orig_ids = {team.id for team in t.teams}
        new_ids = {team.id for team in t2.teams}
        assert orig_ids == new_ids

    def test_match_team_references_valid(self):
        t = _make_tournament()
        d = pool_tournament_to_dict(t)
        t2 = pool_tournament_from_dict(d)
        team_ids = {team.id for team in t2.teams}
        for pool in t2.phases[0].pools:
            for match in pool.matches:
                assert match.team1.id in team_ids
                assert match.team2.id in team_ids


# ---------------------------------------------------------------------------
# Export Excel
# ---------------------------------------------------------------------------

class TestPoolExcelExport:
    def test_export_returns_bytes(self):
        from pool_excel_export import export_pool_tournament_to_bytes
        t = _make_tournament()
        result = export_pool_tournament_to_bytes(t)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_export_is_valid_xlsx(self):
        from pool_excel_export import export_pool_tournament_to_bytes
        import io
        t = _make_tournament()
        result = export_pool_tournament_to_bytes(t)
        # Les fichiers xlsx commencent par la signature PK (zip)
        assert result[:2] == b"PK"

    def test_export_with_scores(self):
        from pool_excel_export import export_pool_tournament_to_bytes
        t = _make_tournament()
        _play_all(t)
        result = export_pool_tournament_to_bytes(t)
        assert len(result) > 0

    def test_export_with_phase2(self):
        from pool_excel_export import export_pool_tournament_to_bytes
        t = _make_tournament()
        _play_all(t)
        advance_to_next_phase(t, phase2_pool_count=1)
        result = export_pool_tournament_to_bytes(t)
        assert len(result) > 0

    def test_export_finished_tournament(self):
        from pool_excel_export import export_pool_tournament_to_bytes
        t = _make_tournament()
        _play_all(t)
        t.finished = True
        result = export_pool_tournament_to_bytes(t)
        assert len(result) > 0
