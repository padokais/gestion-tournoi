"""Workflow public pour le tableau à élimination directe."""
from __future__ import annotations

from knockout_generator import generate_bracket, _propagate_winners
from knockout_models import KnockoutBracket, KnockoutMatch, KnockoutTeam
from pool_models import ScoreConfig


def create_bracket(
    teams_input: list[dict],
    courts: int,
    score_config: ScoreConfig | None = None,
    name: str | None = None,
    date: str | None = None,
    with_third_place: bool = False,
) -> KnockoutBracket:
    """
    Crée un tableau à élimination directe.

    teams_input : liste de dicts {"label": str} dans l'ordre de seed (1er = favori)
    """
    if len(teams_input) < 2:
        raise ValueError("Il faut au moins 2 équipes.")
    if courts < 1:
        raise ValueError("Il faut au moins 1 terrain.")

    teams = [
        KnockoutTeam(id=i + 1, label=str(entry["label"]).strip())
        for i, entry in enumerate(teams_input)
    ]
    return generate_bracket(
        teams=teams,
        courts=courts,
        score_config=score_config,
        name=name,
        date=date,
        with_third_place=with_third_place,
    )


def create_bracket_from_standings(
    standings: list[tuple[int, str]],   # (rank, label)
    courts: int,
    score_config: ScoreConfig | None = None,
    name: str | None = None,
    date: str | None = None,
    with_third_place: bool = False,
) -> KnockoutBracket:
    """Crée un bracket directement depuis un classement (ex. résultats des poules)."""
    teams_input = [{"label": label} for _, label in sorted(standings)]
    return create_bracket(teams_input, courts, score_config, name, date, with_third_place)


def submit_match_score(
    bracket: KnockoutBracket,
    match_id: int,
    score1: int,
    score2: int,
) -> str | None:
    """
    Enregistre le score d'un match et avance le vainqueur.
    Retourne un message d'erreur si invalide, None si OK.
    """
    if not bracket.score_config.is_valid_result(score1, score2):
        return bracket.score_config.validation_hint()

    match, round_index = _find_match(bracket, match_id)
    if match is None:
        return "Match introuvable."
    if match.is_played:
        return "Ce match a déjà un score."
    if match.team1 is None or match.team2 is None:
        return "Les équipes de ce match ne sont pas encore connues."

    match.score1 = score1
    match.score2 = score2
    _propagate_winners(bracket, round_index)

    # Avance aussi pour la petite finale si applicable
    if bracket.third_place_match is not None:
        _update_third_place(bracket, round_index)

    return None


def reset_match_score(bracket: KnockoutBracket, match_id: int) -> str | None:
    """Annule le score d'un match et retire le vainqueur du tour suivant."""
    match, round_index = _find_match(bracket, match_id)
    if match is None:
        return "Match introuvable."
    if not match.is_played or match.is_bye:
        return "Ce match n'a pas encore de score."

    winner = match.winner
    match.score1 = None
    match.score2 = None

    # Retire le vainqueur du tour suivant
    if round_index + 1 < len(bracket.rounds):
        next_rnd = bracket.rounds[round_index + 1]
        next_match_idx = (match.position - 1) // 2
        if next_match_idx < len(next_rnd.matches):
            next_match = next_rnd.matches[next_match_idx]
            if next_match.is_played:
                return "Impossible de modifier : le match suivant a déjà été joué."
            if match.position % 2 == 1:
                next_match.team1 = None
            else:
                next_match.team2 = None

    return None


def next_pending_matches(bracket: KnockoutBracket) -> list[KnockoutMatch]:
    """Retourne les matchs jouables maintenant (équipes connues, non joués)."""
    rnd = bracket.current_round
    if rnd is None:
        return []
    return [m for m in rnd.matches if m.is_ready]


def final_result(bracket: KnockoutBracket) -> dict:
    """Retourne le palmarès final : vainqueur, finaliste, 3e/4e."""
    result: dict = {"winner": None, "runner_up": None, "third": None, "fourth": None}
    if not bracket.rounds:
        return result
    final = bracket.rounds[-1]
    real = [m for m in final.matches if m.position != 0]
    if real and real[0].is_played:
        result["winner"] = real[0].winner
        result["runner_up"] = real[0].team1 if real[0].winner == real[0].team2 else real[0].team2
    third_match = bracket.third_place_match
    if third_match and third_match.is_played:
        result["third"] = third_match.winner
        result["fourth"] = third_match.team1 if third_match.winner == third_match.team2 else third_match.team2
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_match(bracket: KnockoutBracket, match_id: int) -> tuple[KnockoutMatch | None, int]:
    for round_index, rnd in enumerate(bracket.rounds):
        for match in rnd.matches:
            if match.id == match_id:
                return match, round_index
    return None, -1


def _update_third_place(bracket: KnockoutBracket, round_index: int) -> None:
    """Alimente la petite finale avec les perdants des demi-finales."""
    third = bracket.third_place_match
    if third is None or third.is_played:
        return
    sf_round_idx = len(bracket.rounds) - 2
    if round_index != sf_round_idx:
        return
    sf_round = bracket.rounds[sf_round_idx]
    losers = [
        (m.team1 if m.winner == m.team2 else m.team2)
        for m in sf_round.real_matches
        if m.is_played and m.winner is not None
    ]
    if len(losers) >= 1:
        third.team1 = losers[0]
    if len(losers) >= 2:
        third.team2 = losers[1]
