"""
Match à 2 contre 1, pour badminton et jeux insolites.

Quand il reste exactement trois joueurs et un terrain (ou un atelier) libre,
l'organisateur choisit : les trois attendent, ou ils jouent un 2 contre 1.
Rien n'est automatique : sans action de sa part, les trois attendent.
"""

from __future__ import annotations

from collections import Counter

from models import Match, Player, Round, Team, Tournament

PLAYERS_FOR_TWO_VS_ONE = 3


def solo_counts(tournament: Tournament) -> Counter[int]:
    """Nombre de fois où chaque joueur a joué seul contre deux."""
    counts: Counter[int] = Counter()
    for rnd in tournament.rounds:
        for match in rnd.matches:
            for team in (match.team1, match.team2):
                if team.is_solo:
                    counts[team.player1.id] += 1
    return counts


def suggested_solo(tournament: Tournament, players: list[Player]) -> Player:
    """Celui qui a le moins souvent joué seul (puis le premier de la liste)."""
    counts = solo_counts(tournament)
    return min(players, key=lambda player: (counts[player.id], players.index(player)))


def two_vs_one_match(
    players: list[Player],
    solo_id: int,
    *,
    game: str | None = None,
    court: int | None = None,
) -> Match:
    if len(players) != PLAYERS_FOR_TWO_VS_ONE:
        raise ValueError("Un 2 contre 1 se joue à exactement trois joueurs.")
    solo = next((player for player in players if player.id == solo_id), None)
    if solo is None:
        raise ValueError("Le joueur seul doit faire partie des trois joueurs.")
    pair = [player for player in players if player.id != solo_id]
    return Match(Team(*pair), Team(solo), game=game, court=court)


def continuous_two_vs_one_players(tournament: Tournament, excluded_ids: set[int] | None = None) -> list[Player] | None:
    """
    Rotation continue : les trois joueurs qui attendent, s'ils sont exactement
    trois (et sous l'objectif de matchs s'il y en a un), sinon None.
    """
    from badminton_continuous import started_match_counts, waiting_players

    queue = [player for player in waiting_players(tournament) if player.id not in (excluded_ids or set())]
    if len(queue) != PLAYERS_FOR_TWO_VS_ONE:
        return None
    if tournament.target_matches is not None:
        counts = started_match_counts(tournament)
        if any(counts[player.id] >= tournament.target_matches for player in queue):
            return None
    return queue


# ---------------------------------------------------------------------------
# Tournoi par manches
# ---------------------------------------------------------------------------

def round_free_slot(tournament: Tournament, rnd: Round) -> tuple[int | None, str | None] | None:
    """
    Terrain (badminton) ou atelier (jeux insolites) libre pour un 2 contre 1
    dans cette manche, ou None si la situation ne s'y prête pas.
    """
    if len(rnd.resting_players) != PLAYERS_FOR_TWO_VS_ONE:
        return None
    if any(match.is_two_vs_one for match in rnd.matches):
        return None
    if tournament.mode == "jeux_insolites":
        used = {match.game for match in rnd.matches}
        free_games = [game for game in tournament.game_order if game not in used]
        if not free_games:
            return None
        played = Counter(
            match.game
            for previous in tournament.rounds
            for match in previous.matches
            for player in match.team1.players() + match.team2.players()
            if player in rnd.resting_players
        )
        # L'atelier que ces trois joueurs ont le moins pratiqué.
        return None, min(free_games, key=lambda game: (played[game], free_games.index(game)))
    used_courts = {match.court or index for index, match in enumerate(rnd.matches, start=1)}
    free_courts = [court for court in range(1, (tournament.courts or 0) + 1) if court not in used_courts]
    if not free_courts:
        return None
    return free_courts[0], None


def add_two_vs_one_to_round(tournament: Tournament, rnd: Round, solo_id: int) -> Match:
    """Fait jouer les trois joueurs au repos de la manche en 2 contre 1."""
    slot = round_free_slot(tournament, rnd)
    if slot is None:
        raise ValueError("Pas de 2 contre 1 possible dans cette manche.")
    court, game = slot
    match = two_vs_one_match(list(rnd.resting_players), solo_id, game=game, court=court)
    rnd.matches.append(match)
    rnd.teams.extend([match.team1, match.team2])
    rnd.resting_players = []
    return match


def two_vs_one_player_ids(rnd: Round) -> list[int]:
    """Joueurs d'un 2 contre 1 de la manche : ils comptent comme « au repos » pour la rotation."""
    return [
        player_id
        for match in rnd.matches
        if match.is_two_vs_one
        for player_id in match.team1.ids() + match.team2.ids()
    ]


def remove_two_vs_one_from_round(rnd: Round) -> None:
    """Annule le 2 contre 1 d'une manche pas encore validée : les trois retournent au repos."""
    match = next((match for match in rnd.matches if match.is_two_vs_one), None)
    if match is None:
        return
    rnd.matches.remove(match)
    rnd.teams = [team for team in rnd.teams if team not in (match.team1, match.team2)]
    rnd.resting_players = sorted(match.team1.players() + match.team2.players(), key=lambda player: player.id)
