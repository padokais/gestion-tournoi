"""
Bilan d'un tournoi : classement, matchs joués et statistiques, quel que soit
le type de tournoi (manches, rotation continue, formats à équipes, poules,
tableau éliminatoire).

Chaque type est d'abord ramené à une liste de ``PlayedMatch`` ; les
statistiques (équilibre des matchs, scores, records) sont ensuite calculées
de la même façon pour tous. Le rapport sert à l'écran « Statistiques » et à
l'export PDF.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable

ESTIMATED_LEVELS_TEXT = (
    "Niveau déduit des résultats pour les joueurs sans niveau saisi (partis intermédiaires), "
    "en tenant compte des partenaires et adversaires. À reporter dans la liste des joueurs la prochaine fois."
)
BADMINTON_TIEBREAK = (
    "Départage : 1. Victoires · 2. Difficulté du parcours (% de victoires des adversaires) · "
    "3. Force des partenaires (% de victoires des partenaires) · 4. Défaites · 5. Alphabétique"
)


@dataclass(frozen=True)
class PlayedMatch:
    """Un match terminé. Chaque camp est la liste des noms qui le composent."""

    label: str
    side1: tuple[str, ...]
    side2: tuple[str, ...]
    winner: int | None  # 1, 2, ou None (égalité, pas de vainqueur)
    score: tuple[int, int] | None = None
    court: int | None = None

    def sides(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        return self.side1, self.side2

    @property
    def margin(self) -> int | None:
        return None if self.score is None else abs(self.score[0] - self.score[1])


@dataclass
class TournamentReport:
    """Tout ce qu'il faut pour l'écran de statistiques et le PDF."""

    title: str
    date: str | None
    ranking: list[dict]
    matches: list[PlayedMatch] = field(default_factory=list)
    tiebreak: str | None = None
    # True : les camps changent à chaque match (statistiques par joueur) ;
    # False : équipes fixes (statistiques par équipe, un camp = un nom).
    individual: bool = True
    # Rotation continue : (joueur, « ↑ confirmé ») pour chaque joueur sans niveau saisi.
    estimated_levels: list[tuple[str, str]] = field(default_factory=list)

    @property
    def has_scores(self) -> bool:
        return any(match.score is not None for match in self.matches)

    def balance_rows(self) -> list[dict]:
        return balance_rows(self.matches, individual=self.individual)

    def score_rows(self) -> list[dict]:
        return score_rows(self.matches) if self.has_scores else []

    def records(self) -> list[tuple[str, str]]:
        return records(self.matches, individual=self.individual)

    def match_rows(self) -> list[dict]:
        return match_rows(self.matches)


# --- Statistiques ----------------------------------------------------------


def _units(match: PlayedMatch, side: int) -> tuple[str, ...]:
    return match.side1 if side == 1 else match.side2


def balance_rows(matches: list[PlayedMatch], *, individual: bool = True) -> list[dict]:
    """Équilibre des matchs : qui a joué combien, avec et contre combien de personnes différentes."""
    played: Counter[str] = Counter()
    partners: dict[str, Counter[str]] = defaultdict(Counter)
    opponents: dict[str, Counter[str]] = defaultdict(Counter)
    for match in matches:
        for side, other in ((1, 2), (2, 1)):
            for name in _units(match, side):
                played[name] += 1
                partners[name].update(p for p in _units(match, side) if p != name)
                opponents[name].update(_units(match, other))
    rows = []
    for name in sorted(played, key=lambda n: (-played[n], n.casefold())):
        row = {"Joueur" if individual else "Équipe": name, "Matchs joués": played[name]}
        if individual:
            row["Partenaires différents"] = len(partners[name])
            row["Même partenaire (max)"] = max(partners[name].values(), default=0)
        row["Adversaires différents"] = len(opponents[name])
        row["Même adversaire (max)"] = max(opponents[name].values(), default=0)
        rows.append(row)
    return rows


def score_rows(matches: list[PlayedMatch]) -> list[dict]:
    """Points marqués et encaissés par joueur (ou équipe), sur les matchs avec score."""
    scored: Counter[str] = Counter()
    conceded: Counter[str] = Counter()
    counted: Counter[str] = Counter()
    for match in matches:
        if match.score is None:
            continue
        for side, (mine, theirs) in ((1, match.score), (2, match.score[::-1])):
            for name in _units(match, side):
                scored[name] += mine
                conceded[name] += theirs
                counted[name] += 1
    rows = [
        {
            "Nom": name,
            "Matchs avec score": counted[name],
            "Points marqués": scored[name],
            "Points encaissés": conceded[name],
            "Différence": scored[name] - conceded[name],
            "Écart moyen": round((scored[name] - conceded[name]) / counted[name], 1),
        }
        for name in counted
    ]
    return sorted(rows, key=lambda row: (-row["Différence"], -row["Points marqués"], row["Nom"].casefold()))


def _names(names: Iterable[str]) -> str:
    names = sorted(names, key=str.casefold)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " et " + names[-1]


def _describe(match: PlayedMatch) -> str:
    text = f"{' + '.join(match.side1)} contre {' + '.join(match.side2)}"
    if match.score is not None:
        text += f" ({match.score[0]}-{match.score[1]})"
    return f"{text}, {match.label}"


def _win_streaks(matches: list[PlayedMatch]) -> dict[str, int]:
    """Plus longue série de victoires consécutives de chaque joueur (ou équipe)."""
    current: Counter[str] = Counter()
    best: Counter[str] = Counter()
    for match in matches:
        for side in (1, 2):
            for name in _units(match, side):
                if match.winner == side:
                    current[name] += 1
                    best[name] = max(best[name], current[name])
                else:
                    current[name] = 0
    return best


def records(matches: list[PlayedMatch], *, individual: bool = True) -> list[tuple[str, str]]:
    """Records et anecdotes pour la remise des prix : (titre, texte)."""
    found: list[tuple[str, str]] = []
    decided = [match for match in matches if match.winner in (1, 2)]

    streaks = _win_streaks(matches)
    longest = max(streaks.values(), default=0)
    if longest >= 2:
        found.append(("Plus longue série de victoires",
                      f"{_names(n for n, s in streaks.items() if s == longest)} : {longest} d'affilée"))

    played: Counter[str] = Counter()
    wins: Counter[str] = Counter()
    for match in decided:
        for side in (1, 2):
            for name in _units(match, side):
                played[name] += 1
                wins[name] += match.winner == side
    unbeaten = [name for name in played if played[name] >= 2 and wins[name] == played[name]]
    if unbeaten:
        found.append(("Invaincu" + ("s" if len(unbeaten) > 1 else ""),
                      f"{_names(unbeaten)} : aucune défaite"))

    if individual:
        duo_played: Counter[tuple[str, str]] = Counter()
        duo_wins: Counter[tuple[str, str]] = Counter()
        for match in decided:
            for side in (1, 2):
                for duo in combinations(sorted(_units(match, side), key=str.casefold), 2):
                    duo_played[duo] += 1
                    duo_wins[duo] += match.winner == side
        best_wins = max(duo_wins.values(), default=0)
        if best_wins >= 2:
            duos = [duo for duo, count in duo_wins.items() if count == best_wins]
            duo = min(duos, key=lambda d: (duo_played[d], d))
            found.append(("Duo le plus efficace",
                          f"{duo[0]} et {duo[1]} : {best_wins} victoires en {duo_played[duo]} matchs ensemble"))

        partners: dict[str, set[str]] = defaultdict(set)
        for match in matches:
            for side in (1, 2):
                for name in _units(match, side):
                    partners[name].update(p for p in _units(match, side) if p != name)
        most = max((len(p) for p in partners.values()), default=0)
        if most >= 2:
            found.append(("Le plus sociable",
                          f"{_names(n for n, p in partners.items() if len(p) == most)} : {most} partenaires différents"))

    with_score = [match for match in decided if match.score is not None]
    if with_score:
        tightest = min(with_score, key=lambda m: (m.margin, -sum(m.score)))
        found.append(("Match le plus serré", _describe(tightest)))
        widest = max(with_score, key=lambda m: (m.margin, sum(m.score)))
        if widest.margin and widest.margin > tightest.margin:
            found.append(("Plus large victoire", _describe(widest)))

    if matches:
        found.append(("Matchs joués", str(len(matches))))
    return found


def match_rows(matches: list[PlayedMatch]) -> list[dict]:
    """Historique des matchs, dans l'ordre où ils ont été joués."""
    rows = []
    for match in matches:
        row = {
            "Match": match.label,
            "Équipe A": " + ".join(match.side1),
            "Équipe B": " + ".join(match.side2),
        }
        if match.score is not None:
            row["Score"] = f"{match.score[0]}-{match.score[1]}"
        row["Vainqueur"] = {1: "Équipe A", 2: "Équipe B"}.get(match.winner, "Égalité")
        rows.append(row)
    if any("Score" in row for row in rows):
        for row in rows:
            row.setdefault("Score", "")
            row["Vainqueur"] = row.pop("Vainqueur")
    return rows


# --- Construction du rapport pour chaque type de tournoi --------------------


def report_from_rounds(tournament, rounds, ranking: list[dict]) -> TournamentReport:
    """Badminton et jeux insolites, en manches ou en rotation continue.

    ``rounds`` : les manches validées (en rotation continue, les matchs terminés).
    """
    continuous = getattr(tournament, "rotation", "manches") == "continue"
    played = sorted(rounds, key=lambda r: r.finished_at or 0) if continuous else list(rounds)
    matches = []
    for rnd in played:
        for match in rnd.matches:
            label = f"Match {rnd.number}" if continuous else f"Manche {rnd.number}"
            if not continuous and match.court:
                label += f" · terrain {match.court}"
            if match.game and tournament.mode != "badminton":
                label += f" · {match.game}"
            matches.append(PlayedMatch(
                label=label,
                side1=tuple(player.name for player in match.team1.players()),
                side2=tuple(player.name for player in match.team2.players()),
                winner=match.winner if match.winner in (1, 2) else None,
                court=match.court,
            ))
    estimates = []
    if continuous and tournament.mode == "badminton":
        from badminton_continuous import estimated_level_text, estimated_levels

        estimates = [(player.name, estimated_level_text(level)) for player, level in estimated_levels(tournament)]
    return TournamentReport(
        title=tournament.name or "Tournoi",
        date=tournament.date,
        ranking=ranking,
        matches=matches,
        tiebreak=BADMINTON_TIEBREAK if tournament.mode == "badminton" else None,
        estimated_levels=estimates,
    )


def report_from_team_tournament(tournament) -> TournamentReport:
    """Formats à équipes (mêlée, suisse, poules + tableau, championnat, élimination)."""
    from team_formats import FORMAT_LABELS, FORMAT_MELEE, round_label, standings_rows

    melee = tournament.format == FORMAT_MELEE
    matches = []
    for game in sorted(tournament.games, key=lambda g: (g.round, g.id)):
        if game.is_bye or not game.is_played:
            continue
        first, second = tournament.entrant(game.team1), tournament.entrant(game.team2)
        winner = {game.team1: 1, game.team2: 2}.get(game.winner)
        matches.append(PlayedMatch(
            label=round_label(tournament, game.bracket, game.round),
            side1=tuple(first.players) if melee else (first.label(),),
            side2=tuple(second.players) if melee else (second.label(),),
            winner=winner,
            score=None if tournament.rules.winner_only else (game.score1, game.score2),
            court=game.court,
        ))
    ranking = [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in standings_rows(tournament)
    ]
    return TournamentReport(
        title=tournament.name or FORMAT_LABELS[tournament.format],
        date=tournament.date,
        ranking=ranking,
        matches=matches,
        individual=melee,
    )


def report_from_pools(tournament) -> TournamentReport:
    """Tournoi par poules (équipes fixes de deux joueurs)."""
    from pool_ranking import final_rankings

    matches = []
    for phase in tournament.phases:
        for pool in phase.pools:
            for match in sorted(pool.matches, key=lambda m: (m.round_number or 0, m.id)):
                if not match.is_played:
                    continue
                matches.append(PlayedMatch(
                    label=f"Phase {phase.number} · {pool.name}",
                    side1=(match.team1.label(),),
                    side2=(match.team2.label(),),
                    winner=match.winner,
                    score=(match.score1, match.score2),
                    court=match.court,
                ))
    ranking = [
        {
            "Rang": standing.rank,
            "Équipe": standing.team.label(),
            "Poule": standing.pool_name,
            "Victoires": standing.wins,
            "Défaites": standing.losses,
            "Points marqués": standing.points_for,
            "Points encaissés": standing.points_against,
            "Différence": standing.point_diff,
        }
        for standing in final_rankings(tournament)
    ]
    return TournamentReport(
        title=tournament.name or "Tournoi par poules",
        date=tournament.date,
        ranking=ranking,
        matches=matches,
        individual=False,
    )


def report_from_knockout(bracket) -> TournamentReport:
    """Tableau éliminatoire."""
    from knockout_workflow import final_result

    matches = []
    for rnd in bracket.rounds:
        for match in rnd.matches:
            if match.is_bye or not match.is_played or match.team1 is None or match.team2 is None:
                continue
            winner = 1 if match.winner is match.team1 else 2 if match.winner is match.team2 else None
            matches.append(PlayedMatch(
                label=rnd.name if match.position else "Petite finale",
                side1=(match.team1.label,),
                side2=(match.team2.label,),
                winner=winner,
                score=(match.score1, match.score2),
                court=match.court,
            ))
    result = final_result(bracket)
    ranking = [
        {"Place": place, "Équipe": result[key].label}
        for place, key in (("1er", "winner"), ("2e", "runner_up"), ("3e", "third"), ("4e", "fourth"))
        if result.get(key) is not None
    ]
    return TournamentReport(
        title=bracket.name or "Tableau éliminatoire",
        date=bracket.date,
        ranking=ranking,
        matches=matches,
        individual=False,
    )
