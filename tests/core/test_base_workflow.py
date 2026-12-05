import pytest

from base_workflow import played_tournament, tournament_state, validate_current_round
from models import Player, Team, Match, Round, Tournament


def make_tournament(round_count: int = 2, matches_per_round: int = 2) -> Tournament:
    players = [Player(id=i, name=f"J{i}") for i in range(1, 9)]
    teams = [Team(players[i], players[i + 1]) for i in range(0, 8, 2)]
    rounds = [
        Round(
            number=r + 1,
            teams=teams,
            matches=[Match(teams[0], teams[1]), Match(teams[2], teams[3])],
        )
        for r in range(round_count)
    ]
    return Tournament(
        players=players,
        rounds=rounds,
        mode="jeux_insolites",
        courts=2,
        name="Test",
        game_order=["Jeu A", "Jeu B"],
        rotation="manches",
        paused_players=[],
        target_matches=4,
    )


# --- played_tournament ---

def test_played_tournament_returns_only_played_rounds():
    t = make_tournament(round_count=3)
    result = played_tournament(t, 2)
    assert len(result.rounds) == 2


def test_played_tournament_zero_rounds():
    t = make_tournament(round_count=3)
    result = played_tournament(t, 0)
    assert len(result.rounds) == 0


def test_played_tournament_preserves_all_fields():
    t = make_tournament(round_count=2)
    result = played_tournament(t, 1)
    assert result.players == t.players
    assert result.mode == t.mode
    assert result.courts == t.courts
    assert result.name == t.name
    assert result.game_order == t.game_order
    assert result.rotation == t.rotation
    assert result.paused_players == t.paused_players
    assert result.target_matches == t.target_matches


def test_played_tournament_does_not_mutate_original():
    t = make_tournament(round_count=3)
    played_tournament(t, 1)
    assert len(t.rounds) == 3


def test_played_tournament_copies_mutable_fields():
    t = make_tournament(round_count=2)
    result = played_tournament(t, 1)
    result.players.append(Player(id=99, name="Extra"))
    assert len(t.players) == 8


# --- tournament_state ---

def test_tournament_state_returns_played_rounds():
    t = make_tournament(round_count=2)
    t.rounds[0].matches[0].winner = 1
    t.rounds[0].matches[1].winner = 2
    state = tournament_state(t, 1)
    assert len(state.played_rounds) == 1


def test_tournament_state_records_known_results():
    t = make_tournament(round_count=2)
    t.rounds[0].matches[0].winner = 1
    t.rounds[0].matches[1].winner = 2
    state = tournament_state(t, 1)
    assert len(state.known_results) == 2


def test_tournament_state_zero_rounds_played():
    t = make_tournament(round_count=2)
    state = tournament_state(t, 0)
    assert len(state.played_rounds) == 0
    assert len(state.known_results) == 0


# --- validate_current_round ---

def test_validate_current_round_sets_winners():
    t = make_tournament(round_count=2)
    validate_current_round(t, 0, [1, 2])
    assert t.rounds[0].matches[0].winner == 1
    assert t.rounds[0].matches[1].winner == 2


def test_validate_current_round_returns_updated_state():
    t = make_tournament(round_count=2)
    state = validate_current_round(t, 0, [1, 2])
    assert len(state.played_rounds) == 1


def test_validate_current_round_raises_when_no_pending_round():
    t = make_tournament(round_count=1)
    with pytest.raises(ValueError, match="Aucune manche en attente"):
        validate_current_round(t, 1, [1, 2])


def test_validate_current_round_raises_on_wrong_winner_count():
    t = make_tournament(round_count=2)
    with pytest.raises(ValueError, match="résultat doit être renseigné"):
        validate_current_round(t, 0, [1])


def test_validate_current_round_raises_on_invalid_winner_value():
    t = make_tournament(round_count=2)
    with pytest.raises(ValueError, match="Équipe A ou Équipe B"):
        validate_current_round(t, 0, [1, 3])


def test_validate_current_round_advances_played_count():
    t = make_tournament(round_count=3)
    validate_current_round(t, 0, [1, 2])
    state = validate_current_round(t, 1, [2, 1])
    assert len(state.played_rounds) == 2
