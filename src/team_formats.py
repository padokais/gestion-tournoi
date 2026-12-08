"""
Tournois à équipes fixes (1 à 4 joueurs par équipe) : système suisse,
championnat et élimination directe avec consolante.

Le module est autonome : modèles, génération des tours, saisie des scores,
classements, sauvegarde JSON et export Excel. Il ne dépend pas de Streamlit.

Formats :
- suisse      : N tours ; à chaque tour, les équipes au même bilan se rencontrent,
                sans revanche tant que c'est possible (concours « en 4 parties »).
- championnat : toutes les équipes se rencontrent une fois (méthode du cercle).
- elimination : tableau à élimination directe avec exempts ; les perdants du
                premier tour peuvent disputer une consolante (concours complémentaire).
- melee       : inscription individuelle ; à chaque partie, de nouvelles équipes
                sont tirées en évitant de rejouer avec ou contre les mêmes joueurs.
                Classement individuel (concours « à la mêlée »).
- poules      : poules en tous contre tous, puis tableau final à élimination
                directe pour les premiers de chaque poule ; consolante possible
                pour les non-qualifiés.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
import io
import json
import math
from pathlib import Path
import random
import re
import time

FORMAT_SWISS = "suisse"
FORMAT_ROUND_ROBIN = "championnat"
FORMAT_KNOCKOUT = "elimination"
FORMAT_MELEE = "melee"
FORMAT_POOLS = "poules_tableau"
FORMAT_LABELS = {
    FORMAT_MELEE: "Mêlée (équipes tirées à chaque partie)",
    FORMAT_SWISS: "Système suisse",
    FORMAT_POOLS: "Poules puis tableau final",
    FORMAT_ROUND_ROBIN: "Championnat (tous contre tous)",
    FORMAT_KNOCKOUT: "Élimination directe + consolante",
}
POOL_BRACKET_PREFIX = "poule:"
DEFAULT_POOL_SIZE = 4
DEFAULT_MELEE_ROUNDS = 4
MELEE_DRAW_ATTEMPTS = 300
# Les équipes d'une mêlée ont des identifiants à part pour ne pas croiser ceux des joueurs.
MELEE_SIDE_ID_START = 10_000
TEAM_FORMATS = tuple(FORMAT_LABELS)

MAIN_BRACKET = "principal"
CONSOLATION_BRACKET = "consolante"
BRACKET_LABELS = {MAIN_BRACKET: "Tableau principal", CONSOLATION_BRACKET: "Consolante"}

TEAM_SIZE_LABELS = {1: "Tête-à-tête (1)", 2: "Doublette (2)", 3: "Triplette (3)", 4: "Quadrette (4)"}
TEAM_SIZE_PLURALS = {1: "joueurs", 2: "doublettes", 3: "triplettes", 4: "quadrettes"}
MIN_TEAM_SIZE = 1
MAX_TEAM_SIZE = 4

SCHEMA_KEY = "team_format_schema_version"
SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Règles de score
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScoreRules:
    """Règles de validation d'un score. ``target`` None = score libre."""

    sport: str = "libre"
    target: int | None = None
    min_lead: int = 1
    max_score: int | None = None
    winner_only: bool = False

    def is_valid(self, score1: int, score2: int) -> bool:
        if score1 < 0 or score2 < 0 or score1 == score2:
            return False
        if self.winner_only:
            return {score1, score2} == {0, 1}
        high, low = max(score1, score2), min(score1, score2)
        if self.max_score is not None and high > self.max_score:
            return False
        if self.target is None:
            return True
        if high < self.target:
            return False
        if high == self.max_score:
            return True
        if high == self.target:
            return high - low >= self.min_lead
        # Prolongation (badminton) : on s'arrête dès que l'écart est atteint.
        return high - low == self.min_lead

    def hint(self) -> str:
        if self.winner_only:
            return "Indiquez simplement l'équipe gagnante."
        if self.target is None:
            return "Score libre : pas d'égalité possible."
        text = f"Partie en {self.target} points"
        if self.min_lead > 1:
            text += f", {self.min_lead} points d'écart"
        if self.max_score is not None and self.max_score != self.target:
            text += f", maximum {self.max_score}"
        return text + "."


SPORT_PRESETS: dict[str, dict] = {
    "petanque": {"label": "Pétanque", "rules": ScoreRules("petanque", 13, 1, 13), "team_size": 3},
    "molkky": {"label": "Mölkky", "rules": ScoreRules("molkky", 50, 1, 50), "team_size": 2},
    "palet": {"label": "Palet breton", "rules": ScoreRules("palet", 12, 1, 12), "team_size": 2},
    "bibock": {"label": "Bibock", "rules": ScoreRules("bibock"), "team_size": 2},
    "badminton": {"label": "Badminton", "rules": ScoreRules("badminton", 21, 2, 30), "team_size": 2},
    "libre": {"label": "Autre jeu (score libre)", "rules": ScoreRules("libre"), "team_size": 2},
    "gagnant": {
        "label": "Autre jeu (gagnant seulement)",
        "rules": ScoreRules("gagnant", winner_only=True),
        "team_size": 2,
    },
}


def sport_rules(sport: str) -> ScoreRules:
    return SPORT_PRESETS.get(sport, SPORT_PRESETS["libre"])["rules"]


# ---------------------------------------------------------------------------
# Modèles
# ---------------------------------------------------------------------------

@dataclass
class Entrant:
    id: int
    players: list[str]
    name: str | None = None
    members: list[int] | None = None  # mêlée : identifiants des joueurs de l'équipe tirée

    def label(self) -> str:
        return self.name or " / ".join(self.players)


@dataclass
class Game:
    id: int
    round: int
    team1: int | None
    team2: int | None
    bracket: str = MAIN_BRACKET
    court: int | None = None
    score1: int | None = None
    score2: int | None = None
    started_at: float | None = None  # arrivée sur le terrain (écran public)

    @property
    def is_bye(self) -> bool:
        return self.team1 is None or self.team2 is None

    @property
    def is_played(self) -> bool:
        return self.is_bye or (self.score1 is not None and self.score2 is not None)

    @property
    def winner(self) -> int | None:
        """Identifiant de l'équipe gagnante (l'équipe présente pour un exempt)."""
        if self.is_bye:
            return self.team1 if self.team1 is not None else self.team2
        if not self.is_played or self.score1 == self.score2:
            return None
        return self.team1 if self.score1 > self.score2 else self.team2

    @property
    def loser(self) -> int | None:
        if self.is_bye or self.winner is None:
            return None
        return self.team2 if self.winner == self.team1 else self.team1


@dataclass
class TeamTournament:
    format: str
    entrants: list[Entrant]
    courts: int
    rules: ScoreRules = field(default_factory=ScoreRules)
    team_size: int = 2
    name: str | None = None
    date: str | None = None
    planned_rounds: int | None = None
    consolation: bool = True
    games: list[Game] = field(default_factory=list)
    seed: int | None = None
    sides: list[Entrant] = field(default_factory=list)
    rests: dict[int, list[int]] = field(default_factory=dict)
    pool_count: int | None = None
    qualifiers: int | None = None  # qualifiés par poule pour le tableau final
    # Mêlée : joueurs en pause ; autres formats : équipes forfait.
    absent: list[int] = field(default_factory=list)
    last_batch: list[int] = field(default_factory=list)  # matchs du dernier tirage

    def entrant(self, entrant_id: int | None) -> Entrant | None:
        return next((e for e in [*self.entrants, *self.sides] if e.id == entrant_id), None)

    def label(self, entrant_id: int | None) -> str:
        entrant = self.entrant(entrant_id)
        return entrant.label() if entrant else "Exempt"


# ---------------------------------------------------------------------------
# Création
# ---------------------------------------------------------------------------

def parse_teams_text(text: str, team_size: int) -> list[dict]:
    """
    Une équipe par ligne : « Nom : Joueur 1, Joueur 2 » ou « Joueur 1, Joueur 2 ».
    En tête-à-tête, une ligne = un joueur.
    """
    teams = []
    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        name = None
        if ":" in line:
            name, line = (part.strip() for part in line.split(":", 1))
        players = [p.strip() for p in re.split(r"[,;/+]", line) if p.strip()]
        if team_size == 1 and not players and name:
            players = [name]
        if len(players) != team_size:
            raise ValueError(
                f"Ligne {number} : {len(players)} joueur(s) au lieu de {team_size} "
                f"(« {raw_line.strip()} »)."
            )
        teams.append({"players": players, "name": name or None})
    return teams


def draw_random_teams(player_names: list[str], team_size: int, seed: int | None = None) -> list[dict]:
    """Forme des équipes au hasard à partir d'une liste de joueurs."""
    names = [name.strip() for name in player_names if name.strip()]
    if len(names) % team_size:
        raise ValueError(
            f"{len(names)} joueurs ne se répartissent pas en équipes de {team_size} "
            f"(il en manque {team_size - len(names) % team_size})."
        )
    random.Random(seed).shuffle(names)
    return [
        {"players": names[index:index + team_size], "name": None}
        for index in range(0, len(names), team_size)
    ]


def suggested_swiss_rounds(team_count: int) -> int:
    """Assez de tours pour départager le premier, sans dépasser le championnat."""
    if team_count < 2:
        return 1
    return max(1, min(team_count - 1, math.ceil(math.log2(team_count)) + 1))


def suggested_pool_count(team_count: int) -> int:
    """Des poules de 4 environ (3 à 5 équipes)."""
    return max(1, round(team_count / DEFAULT_POOL_SIZE))


def split_into_pools(order: list[int], pool_count: int) -> list[list[int]]:
    """Répartition en serpentin : les têtes de série se répartissent entre les poules."""
    pools: list[list[int]] = [[] for _ in range(pool_count)]
    for index, entrant_id in enumerate(order):
        lap, position = divmod(index, pool_count)
        pools[position if lap % 2 == 0 else pool_count - 1 - position].append(entrant_id)
    return pools


def pool_bracket(index: int) -> str:
    return f"{POOL_BRACKET_PREFIX}{index}"


def is_pool_bracket(bracket: str) -> bool:
    return bracket.startswith(POOL_BRACKET_PREFIX)


def pool_name(bracket: str) -> str:
    return f"Poule {chr(ord('A') + int(bracket[len(POOL_BRACKET_PREFIX):]))}"


def pool_brackets(tournament: TeamTournament) -> list[str]:
    return sorted({g.bracket for g in tournament.games if is_pool_bracket(g.bracket)},
                  key=lambda b: int(b[len(POOL_BRACKET_PREFIX):]))


def create_team_tournament(
    tournament_format: str,
    teams: list[dict],
    courts: int,
    *,
    rules: ScoreRules | None = None,
    team_size: int = 2,
    name: str | None = None,
    date: str | None = None,
    rounds: int | None = None,
    consolation: bool = True,
    shuffle: bool = True,
    seed: int | None = None,
    pool_count: int | None = None,
    qualifiers: int = 2,
) -> TeamTournament:
    if tournament_format not in TEAM_FORMATS:
        raise ValueError(f"Format inconnu : {tournament_format}.")
    if not MIN_TEAM_SIZE <= team_size <= MAX_TEAM_SIZE:
        raise ValueError("Une équipe compte de 1 à 4 joueurs.")
    if tournament_format == FORMAT_MELEE and len(teams) < 2 * team_size:
        raise ValueError(f"Il faut au moins {2 * team_size} joueurs pour une mêlée en équipes de {team_size}.")
    if len(teams) < 2:
        raise ValueError("Il faut au moins 2 équipes.")
    if courts < 1:
        raise ValueError("Il faut au moins un terrain.")
    entrants = [
        Entrant(id=index, players=list(team["players"]), name=team.get("name") or None)
        for index, team in enumerate(teams, start=1)
    ]
    all_players = [player.casefold() for entrant in entrants for player in entrant.players]
    duplicates = sorted({p for p in all_players if all_players.count(p) > 1})
    if duplicates:
        raise ValueError("Joueur inscrit dans plusieurs équipes : " + ", ".join(duplicates) + ".")
    if tournament_format == FORMAT_SWISS:
        rounds = rounds or suggested_swiss_rounds(len(entrants))
    if tournament_format == FORMAT_POOLS:
        pool_count = pool_count or suggested_pool_count(len(entrants))
        if not 1 <= pool_count <= len(entrants) // 2:
            raise ValueError("Il faut au moins 2 équipes par poule.")
        if not 1 <= qualifiers <= len(entrants) // pool_count:
            raise ValueError("Trop de qualifiés par poule pour la taille des poules.")
        if pool_count * qualifiers < 2:
            raise ValueError("Il faut au moins 2 qualifiés pour le tableau final.")
    if tournament_format == FORMAT_MELEE:
        rounds = rounds or DEFAULT_MELEE_ROUNDS
    if tournament_format in (FORMAT_SWISS, FORMAT_MELEE):
        if rounds < 1:
            raise ValueError("Il faut au moins un tour.")
    tournament = TeamTournament(
        format=tournament_format,
        entrants=entrants,
        courts=int(courts),
        rules=rules or ScoreRules(),
        team_size=team_size,
        name=name,
        date=date,
        planned_rounds=rounds if tournament_format in (FORMAT_SWISS, FORMAT_MELEE) else None,
        consolation=consolation if tournament_format in (FORMAT_KNOCKOUT, FORMAT_POOLS) else False,
        seed=seed,
        pool_count=pool_count if tournament_format == FORMAT_POOLS else None,
        qualifiers=qualifiers if tournament_format == FORMAT_POOLS else None,
    )
    order = [entrant.id for entrant in entrants]
    if shuffle:
        random.Random(seed).shuffle(order)
    if tournament_format == FORMAT_ROUND_ROBIN:
        for round_number, pairs in enumerate(round_robin_pairs(order), start=1):
            _add_round(tournament, round_number, pairs)
    elif tournament_format == FORMAT_SWISS:
        _add_round(tournament, 1, _pairs_with_bye(order))
    elif tournament_format == FORMAT_MELEE:
        _start_melee_round(tournament, 1)
    elif tournament_format == FORMAT_POOLS:
        for index, members in enumerate(split_into_pools(order, pool_count)):
            for round_number, pairs in enumerate(round_robin_pairs(members), start=1):
                _add_round(tournament, round_number, pairs, pool_bracket(index))
        _assign_courts(tournament, [g for g in tournament.games if not g.is_bye])
    else:
        _add_round(tournament, 1, knockout_first_round(order))
    return tournament


def round_robin_pairs(entrant_ids: list[int]) -> list[list[tuple[int | None, int | None]]]:
    """Méthode du cercle : chaque équipe rencontre toutes les autres une fois."""
    ids: list[int | None] = list(entrant_ids)
    if len(ids) % 2:
        ids.append(None)
    half = len(ids) // 2
    rounds = []
    for round_index in range(len(ids) - 1):
        pairs = []
        for index in range(half):
            first, second = ids[index], ids[-1 - index]
            # Alterne les côtés pour que personne ne soit toujours « équipe A ».
            pairs.append((first, second) if round_index % 2 == 0 else (second, first))
        rounds.append(_byes_last(pairs))
        ids = [ids[0], ids[-1], *ids[1:-1]]
    return rounds


def knockout_first_round(seeds: list[int]) -> list[tuple[int | None, int | None]]:
    """Premier tour d'un tableau ; les exempts vont aux premières têtes de série."""
    size = 1 << max(1, math.ceil(math.log2(len(seeds))))
    slots: list[int | None] = list(seeds) + [None] * (size - len(seeds))
    positions = _bracket_positions(size)
    ordered = [slots[position] for position in positions]
    return [(ordered[index], ordered[index + 1]) for index in range(0, size, 2)]


def _bracket_positions(size: int) -> list[int]:
    """Ordre classique des têtes de série (1 contre 8, 4 contre 5…)."""
    positions = [0]
    while len(positions) < size:
        span = len(positions) * 2
        positions = [p for seed in positions for p in (seed, span - 1 - seed)]
    return positions


def _pairs_with_bye(order: list[int]) -> list[tuple[int | None, int | None]]:
    pairs: list[tuple[int | None, int | None]] = [
        (order[index], order[index + 1]) for index in range(0, len(order) - 1, 2)
    ]
    if len(order) % 2:
        pairs.append((order[-1], None))
    return pairs


def _byes_last(pairs):
    return sorted(pairs, key=lambda pair: pair[0] is None or pair[1] is None)


def _add_round(
    tournament: TeamTournament,
    round_number: int,
    pairs: list[tuple[int | None, int | None]],
    bracket: str = MAIN_BRACKET,
) -> list[Game]:
    next_id = max((game.id for game in tournament.games), default=0) + 1
    games = []
    court = 0
    for team1, team2 in pairs:
        if team1 is None and team2 is None:
            continue
        game = Game(id=next_id, round=round_number, team1=team1, team2=team2, bracket=bracket)
        # Les matchs au-delà du nombre de terrains attendent qu'un terrain se libère.
        if not game.is_bye and court < tournament.courts:
            court += 1
            game.court = court
            game.started_at = time.time()
        tournament.games.append(game)
        games.append(game)
        next_id += 1
    return games


# ---------------------------------------------------------------------------
# Déroulement
# ---------------------------------------------------------------------------

def record_score(tournament: TeamTournament, game_id: int, score1: int, score2: int) -> None:
    game = _game(tournament, game_id)
    if game.is_bye:
        raise ValueError("Un exempt n'a pas de score.")
    if not tournament.rules.is_valid(int(score1), int(score2)):
        raise ValueError(f"Score invalide. {tournament.rules.hint()}")
    _ensure_editable(tournament, game)
    game.score1, game.score2 = int(score1), int(score2)
    _fill_free_courts(tournament)


def clear_score(tournament: TeamTournament, game_id: int) -> None:
    game = _game(tournament, game_id)
    _ensure_editable(tournament, game)
    game.score1 = game.score2 = None
    game.court = None
    _fill_free_courts(tournament)


def forfeit_score(tournament: TeamTournament) -> int:
    """Score donné au vainqueur par forfait (13 en pétanque, 1 en score libre)."""
    return tournament.rules.target or 1


def declare_forfeit(tournament: TeamTournament, entrant_id: int) -> list[Game]:
    """
    Retire une équipe : ses matchs non joués sont gagnés par forfait par
    l'adversaire, et elle n'est plus appariée (suisse) ni tirée ensuite.
    """
    if tournament.format == FORMAT_MELEE:
        raise ValueError("En mêlée, mettez plutôt le joueur en pause.")
    if entrant_id in tournament.absent:
        raise ValueError("Cette équipe a déjà déclaré forfait.")
    tournament.absent.append(entrant_id)
    won = forfeit_score(tournament)
    awarded = []
    for game in tournament.games:
        if game.is_played or entrant_id not in (game.team1, game.team2):
            continue
        game.score1, game.score2 = (0, won) if game.team1 == entrant_id else (won, 0)
        game.court = None
        awarded.append(game)
    _fill_free_courts(tournament)
    return awarded


def _ensure_editable(tournament: TeamTournament, game: Game) -> None:
    # En championnat et en mêlée, les tirages ne dépendent pas des scores.
    if tournament.format in (FORMAT_ROUND_ROBIN, FORMAT_MELEE):
        return
    later = [
        g for g in tournament.games
        if (g.round > game.round or is_pool_bracket(game.bracket)) and _depends_on(tournament, g, game)
    ]
    if later:
        raise ValueError(
            "Ce résultat a déjà servi à tirer le tour suivant : "
            "il ne peut plus être modifié."
        )


def _depends_on(tournament: TeamTournament, later: Game, game: Game) -> bool:
    if tournament.format == FORMAT_SWISS:
        return True
    if is_pool_bracket(game.bracket):
        # Les résultats de poule décident des qualifiés du tableau final.
        return not is_pool_bracket(later.bracket)
    if game.bracket == MAIN_BRACKET and game.round == 1 and later.bracket == CONSOLATION_BRACKET:
        return True
    return later.bracket == game.bracket


def rounds(tournament: TeamTournament, bracket: str = MAIN_BRACKET) -> list[list[Game]]:
    numbers = sorted({g.round for g in tournament.games if g.bracket == bracket})
    return [
        [g for g in tournament.games if g.bracket == bracket and g.round == number]
        for number in numbers
    ]


def brackets(tournament: TeamTournament) -> list[str]:
    """Tableaux à élimination présents (principal, consolante)."""
    present = {g.bracket for g in tournament.games}
    return [b for b in (MAIN_BRACKET, CONSOLATION_BRACKET) if b in present]


def pending_games(tournament: TeamTournament) -> list[Game]:
    """Matchs à jouer maintenant : en championnat, le premier tour incomplet."""
    if tournament.format == FORMAT_ROUND_ROBIN:
        for games in rounds(tournament):
            pending = [g for g in games if not g.is_played]
            if pending:
                return pending
        return []
    return [g for g in tournament.games if not g.is_played]


def can_start_next_round(tournament: TeamTournament) -> bool:
    return bool(_next_round_plans(tournament))


def start_next_round(tournament: TeamTournament) -> list[Game]:
    plans = _next_round_plans(tournament)
    if not plans:
        raise ValueError("Le tour suivant ne peut pas encore être tiré.")
    if tournament.format == FORMAT_MELEE:
        created = _start_melee_round(tournament, plans[0][1])
        tournament.last_batch = [game.id for game in created]
        return created
    created = []
    for bracket, round_number, pairs in plans:
        created += _add_round(tournament, round_number, pairs, bracket)
    # Une équipe forfait encore qualifiée perd d'office ses nouveaux matchs.
    won = forfeit_score(tournament)
    for game in created:
        if not game.is_bye and {game.team1, game.team2} & set(tournament.absent):
            game.score1, game.score2 = (0, won) if game.team1 in tournament.absent else (won, 0)
    _assign_courts(tournament, created)
    tournament.last_batch = [game.id for game in created]
    return created


def can_undo_last_round(tournament: TeamTournament) -> bool:
    """Le dernier tirage s'annule tant qu'aucun de ses scores n'a été saisi."""
    batch = [g for g in tournament.games if g.id in tournament.last_batch]
    return bool(batch) and all(
        g.is_bye or not g.is_played or {g.team1, g.team2} & set(tournament.absent) for g in batch
    )


def undo_last_round(tournament: TeamTournament) -> None:
    if not can_undo_last_round(tournament):
        raise ValueError("Des scores du dernier tour sont déjà saisis : effacez-les d'abord.")
    batch = set(tournament.last_batch)
    removed = [g for g in tournament.games if g.id in batch]
    tournament.games = [g for g in tournament.games if g.id not in batch]
    if tournament.format == FORMAT_MELEE:
        sides = {side for g in removed for side in (g.team1, g.team2)}
        tournament.sides = [side for side in tournament.sides if side.id not in sides]
        for number in {g.round for g in removed}:
            tournament.rests.pop(number, None)
    tournament.last_batch = []
    _fill_free_courts(tournament)


def is_finished(tournament: TeamTournament) -> bool:
    return all(g.is_played for g in tournament.games) and not _next_round_plans(tournament)


def _assign_courts(tournament: TeamTournament, games: list[Game]) -> None:
    for game in games:
        game.court = None
    _fill_free_courts(tournament)


def _fill_free_courts(tournament: TeamTournament) -> None:
    """
    Donne chaque terrain libre au prochain match en attente (tour par tour),
    jamais à une équipe déjà sur un terrain.
    """
    waiting = sorted((g for g in pending_games(tournament) if not g.is_bye), key=lambda g: (g.round, g.id))
    on_court = [g for g in waiting if g.court is not None]
    busy_courts = {g.court for g in on_court}
    busy_teams = {team for g in on_court for team in (g.team1, g.team2)}
    free = [court for court in range(1, tournament.courts + 1) if court not in busy_courts]
    for game in waiting:
        if not free:
            break
        if game.court is None and not {game.team1, game.team2} & busy_teams:
            game.court = free.pop(0)
            game.started_at = time.time()
            busy_teams |= {game.team1, game.team2}


def games_on_court(tournament: TeamTournament) -> list[Game]:
    """Matchs en cours (un terrain attribué), triés par terrain."""
    return sorted(
        (g for g in pending_games(tournament) if not g.is_bye and g.court is not None),
        key=lambda g: g.court,
    )


def games_waiting(tournament: TeamTournament) -> list[Game]:
    return [g for g in pending_games(tournament) if not g.is_bye and g.court is None]


def _next_round_plans(tournament: TeamTournament) -> list[tuple[str, int, list]]:
    if tournament.format in (FORMAT_SWISS, FORMAT_MELEE):
        if any(not g.is_played for g in tournament.games):
            return []
        played_rounds = len(rounds(tournament))
        if played_rounds >= (tournament.planned_rounds or 0):
            return []
        if tournament.format == FORMAT_MELEE:
            return [(MAIN_BRACKET, played_rounds + 1, [])]  # tirage fait au lancement
        return [(MAIN_BRACKET, played_rounds + 1, swiss_pairs(tournament))]
    if tournament.format == FORMAT_POOLS and not brackets(tournament):
        pool_games = [g for g in tournament.games if is_pool_bracket(g.bracket)]
        if not all(g.is_played for g in pool_games):
            return []
        qualified, others = pool_qualifiers(tournament)
        plans = [(MAIN_BRACKET, 1, knockout_first_round(qualified))]
        if tournament.consolation and len(others) >= 2:
            plans.append((CONSOLATION_BRACKET, 1, knockout_first_round(others)))
        return plans
    if tournament.format in (FORMAT_KNOCKOUT, FORMAT_POOLS):
        plans = []
        # Chaque tableau avance dès que son dernier tour est complet.
        for bracket in (MAIN_BRACKET, CONSOLATION_BRACKET):
            bracket_rounds = rounds(tournament, bracket)
            if bracket_rounds:
                if not all(g.is_played for g in bracket_rounds[-1]):
                    continue
                survivors = [g.winner for g in bracket_rounds[-1]]
                if len(survivors) > 1:
                    pairs = [(survivors[i], survivors[i + 1]) for i in range(0, len(survivors), 2)]
                    plans.append((bracket, len(bracket_rounds) + 1, pairs))
            elif tournament.format == FORMAT_KNOCKOUT and (
                bracket == CONSOLATION_BRACKET
                and tournament.consolation
                and all(g.is_played for g in rounds(tournament)[0])
            ):
                losers = [g.loser for g in rounds(tournament)[0] if g.loser is not None]
                if len(losers) >= 2:
                    plans.append((bracket, 1, knockout_first_round(losers)))
        return plans
    return []


def swiss_pairs(tournament: TeamTournament) -> list[tuple[int | None, int | None]]:
    """Apparie les équipes au même bilan, sans revanche et en évitant les doubles exempts."""
    standings = {row["id"]: row for row in _standing_stats(tournament)}
    rng = random.Random((tournament.seed or 0) * 1000 + len(rounds(tournament)))
    order = sorted(
        (entrant_id for entrant_id in standings if entrant_id not in tournament.absent),
        key=lambda entrant_id: (
            -standings[entrant_id]["wins"],
            -standings[entrant_id]["buchholz"],
            -standings[entrant_id]["diff"],
            rng.random(),
        ),
    )
    met = _met_pairs(tournament)
    bye_team = None
    if len(order) % 2:
        had_bye = {g.team1 for g in tournament.games if g.is_bye} | {
            g.team2 for g in tournament.games if g.is_bye
        }
        candidates = [e for e in reversed(order) if e not in had_bye] or list(reversed(order))
        bye_team = candidates[0]
        order.remove(bye_team)
    pairs = _pair_without_rematch(order, met) or _pair_without_rematch(order, set())
    if bye_team is not None:
        pairs.append((bye_team, None))
    return pairs


def _pair_without_rematch(order: list[int], met: set[frozenset]) -> list[tuple[int, int]] | None:
    if not order:
        return []
    first, rest = order[0], order[1:]
    for index, opponent in enumerate(rest):
        if frozenset((first, opponent)) in met:
            continue
        remainder = _pair_without_rematch(rest[:index] + rest[index + 1:], met)
        if remainder is not None:
            return [(first, opponent), *remainder]
    return None


def _met_pairs(tournament: TeamTournament) -> set[frozenset]:
    return {frozenset((g.team1, g.team2)) for g in tournament.games if not g.is_bye}


def _game(tournament: TeamTournament, game_id: int) -> Game:
    for game in tournament.games:
        if game.id == game_id:
            return game
    raise ValueError("Match introuvable.")


# ---------------------------------------------------------------------------
# Mêlée
# ---------------------------------------------------------------------------

def melee_layout(player_count: int, team_size: int) -> tuple[int, int]:
    """(matchs par partie, joueurs au repos) pour une mêlée."""
    games = player_count // (2 * team_size)
    return games, player_count - games * 2 * team_size


def _melee_history(tournament: TeamTournament) -> tuple[Counter, Counter]:
    partners: Counter = Counter()
    opponents: Counter = Counter()
    for game in tournament.games:
        if game.is_bye:
            continue
        side1 = tournament.entrant(game.team1).members or []
        side2 = tournament.entrant(game.team2).members or []
        for side in (side1, side2):
            for index, first in enumerate(side):
                for second in side[index + 1:]:
                    partners[frozenset((first, second))] += 1
        for first in side1:
            for second in side2:
                opponents[frozenset((first, second))] += 1
    return partners, opponents


def melee_draw(tournament: TeamTournament, round_number: int) -> tuple[list[tuple[list[int], list[int]]], list[int]]:
    """
    Tire les équipes d'une partie : repos aux joueurs qui en ont eu le moins,
    puis plusieurs tirages aléatoires gardant celui qui répète le moins de
    partenaires (pénalité forte) et d'adversaires.
    """
    rng = random.Random((tournament.seed or 0) * 1000 + round_number)
    size = tournament.team_size
    player_ids = [entrant.id for entrant in tournament.entrants if entrant.id not in tournament.absent]
    game_count, _ = melee_layout(len(player_ids), size)
    rest_counts = Counter(pid for ids in tournament.rests.values() for pid in ids)
    partners, opponents = _melee_history(tournament)
    best: tuple[int, list, list] | None = None
    for _ in range(MELEE_DRAW_ATTEMPTS):
        order = list(player_ids)
        rng.shuffle(order)
        # Les plus reposés jouent ; ceux qui ont le moins attendu se reposent.
        order.sort(key=lambda pid: -rest_counts[pid])
        playing, resting = order[:game_count * 2 * size], order[game_count * 2 * size:]
        rng.shuffle(playing)
        teams: list[list[int]] = []
        pool = list(playing)
        while pool:
            team = [pool.pop(0)]
            while len(team) < size:
                mate = min(pool, key=lambda c: (sum(partners[frozenset((c, m))] for m in team), rng.random()))
                pool.remove(mate)
                team.append(mate)
            teams.append(team)
        matches = []
        while teams:
            first = teams.pop(0)
            second = min(
                teams,
                key=lambda t: (sum(opponents[frozenset((a, b))] for a in first for b in t), rng.random()),
            )
            teams.remove(second)
            matches.append((first, second))
        cost = sum(
            10 * partners[frozenset((side[i], side[j]))]
            for pair in matches for side in pair
            for i in range(len(side)) for j in range(i + 1, len(side))
        ) + sum(opponents[frozenset((a, b))] for first, second in matches for a in first for b in second)
        if best is None or cost < best[0]:
            best = (cost, matches, resting)
            if cost == 0:
                break
    return best[1], sorted(best[2])


def _start_melee_round(tournament: TeamTournament, round_number: int) -> list[Game]:
    matches, resting = melee_draw(tournament, round_number)
    names = {entrant.id: entrant.players[0] for entrant in tournament.entrants}
    next_side = max((side.id for side in tournament.sides), default=MELEE_SIDE_ID_START) + 1
    pairs = []
    for first, second in matches:
        ids = []
        for members in (first, second):
            tournament.sides.append(Entrant(next_side, [names[m] for m in members], None, list(members)))
            ids.append(next_side)
            next_side += 1
        pairs.append(tuple(ids))
    tournament.rests[round_number] = resting
    return _add_round(tournament, round_number, pairs)


def set_melee_paused(tournament: TeamTournament, player_ids: list[int]) -> None:
    """Joueurs en pause : ils ne sont plus tirés aux parties suivantes."""
    available = len(tournament.entrants) - len(set(player_ids))
    if available < 2 * tournament.team_size:
        raise ValueError(
            f"Il faut au moins {2 * tournament.team_size} joueurs présents pour tirer une partie."
        )
    tournament.absent = sorted(set(player_ids))


def melee_resting(tournament: TeamTournament, round_number: int) -> list[str]:
    return [tournament.label(pid) for pid in tournament.rests.get(round_number, [])]


def melee_rows(tournament: TeamTournament) -> list[dict]:
    stats = {
        e.id: {"played": 0, "wins": 0, "for": 0, "against": 0, "rests": 0}
        for e in tournament.entrants
    }
    for ids in tournament.rests.values():
        for pid in ids:
            stats[pid]["rests"] += 1
    for game in tournament.games:
        if not game.is_played or game.is_bye:
            continue
        for side, own, other in ((game.team1, game.score1, game.score2), (game.team2, game.score2, game.score1)):
            for pid in tournament.entrant(side).members:
                row = stats[pid]
                row["played"] += 1
                row["wins"] += game.winner == side
                row["for"] += own
                row["against"] += other
    ordered = sorted(
        stats,
        key=lambda pid: (
            -stats[pid]["wins"],
            -(stats[pid]["for"] - stats[pid]["against"]),
            -stats[pid]["for"],
            pid,
        ),
    )
    rows = []
    for rank, pid in enumerate(ordered, start=1):
        row = stats[pid]
        line = {
            "Rang": rank,
            "Joueur": tournament.label(pid),
            "Joués": row["played"],
            "Victoires": row["wins"],
            "Défaites": row["played"] - row["wins"],
        }
        if not tournament.rules.winner_only:
            line.update({"Pour": row["for"], "Contre": row["against"], "Diff.": row["for"] - row["against"]})
        line["Repos"] = row["rests"]
        rows.append(line)
    return rows


# ---------------------------------------------------------------------------
# Classements
# ---------------------------------------------------------------------------

def pool_rows(tournament: TeamTournament, bracket: str) -> list[dict]:
    """Classement d'une poule : victoires, différence, points marqués, confrontation directe."""
    games = [g for g in tournament.games if g.bracket == bracket and not g.is_bye]
    members = sorted({t for g in games for t in (g.team1, g.team2)})
    stats = {m: {"played": 0, "wins": 0, "for": 0, "against": 0} for m in members}
    beaten: dict[int, set[int]] = {m: set() for m in members}
    for game in games:
        if not game.is_played:
            continue
        for team, own, other in ((game.team1, game.score1, game.score2), (game.team2, game.score2, game.score1)):
            stats[team]["played"] += 1
            stats[team]["for"] += own
            stats[team]["against"] += other
        stats[game.winner]["wins"] += 1
        beaten[game.winner].add(game.loser)

    def key(member: int) -> tuple:
        row = stats[member]
        tied = [o for o in members if o != member and stats[o]["wins"] == row["wins"]]
        head_to_head = sum(1 for o in tied if o in beaten[member])
        return (-row["wins"], -(row["for"] - row["against"]), -head_to_head, -row["for"], member)

    rows = []
    for rank, member in enumerate(sorted(members, key=key), start=1):
        row = stats[member]
        line = {
            "Rang": rank,
            "Équipe": tournament.label(member),
            "Joués": row["played"],
            "Victoires": row["wins"],
            "Défaites": row["played"] - row["wins"],
        }
        if not tournament.rules.winner_only:
            line.update({"Pour": row["for"], "Contre": row["against"], "Diff.": row["for"] - row["against"]})
        line["_id"] = member
        rows.append(line)
    return rows


def pool_qualifiers(tournament: TeamTournament) -> tuple[list[int], list[int]]:
    """
    Qualifiés dans l'ordre des têtes de série du tableau (tous les premiers de
    poule, puis tous les deuxièmes…), et non-qualifiés dans le même ordre.
    """
    by_rank: dict[int, list[int]] = {}
    for bracket in pool_brackets(tournament):
        for row in pool_rows(tournament, bracket):
            by_rank.setdefault(row["Rang"], []).append(row["_id"])
    qualified = [e for rank in sorted(by_rank) if rank <= tournament.qualifiers for e in by_rank[rank]]
    others = [e for rank in sorted(by_rank) if rank > tournament.qualifiers for e in by_rank[rank]]
    return qualified, others


def _standing_stats(tournament: TeamTournament) -> list[dict]:
    stats = {
        e.id: {"id": e.id, "played": 0, "wins": 0, "losses": 0, "byes": 0,
               "points_for": 0, "points_against": 0, "opponents": []}
        for e in tournament.entrants
    }
    for game in tournament.games:
        if game.is_bye:
            stats[game.winner]["wins"] += 1
            stats[game.winner]["byes"] += 1
            continue
        if not game.is_played:
            continue
        for team, own, other, opponent in (
            (game.team1, game.score1, game.score2, game.team2),
            (game.team2, game.score2, game.score1, game.team1),
        ):
            row = stats[team]
            row["played"] += 1
            row["points_for"] += own
            row["points_against"] += other
            row["opponents"].append(opponent)
            if game.winner == team:
                row["wins"] += 1
            else:
                row["losses"] += 1
    for row in stats.values():
        row["diff"] = row["points_for"] - row["points_against"]
        row["buchholz"] = sum(stats[o]["wins"] for o in row["opponents"])
    return list(stats.values())


def standings_rows(tournament: TeamTournament) -> list[dict]:
    """Classement affichable ; colonne « Rang » en tête."""
    if tournament.format == FORMAT_KNOCKOUT:
        return knockout_rows(tournament)
    if tournament.format == FORMAT_MELEE:
        return melee_rows(tournament)
    if tournament.format == FORMAT_POOLS:
        if brackets(tournament):
            return knockout_rows(tournament)
        return [
            {"Poule": pool_name(bracket), **{k: v for k, v in row.items() if k != "_id"}}
            for bracket in pool_brackets(tournament)
            for row in pool_rows(tournament, bracket)
        ]
    stats = _standing_stats(tournament)
    swiss = tournament.format == FORMAT_SWISS
    stats.sort(key=lambda r: (
        -r["wins"],
        -r["buchholz"] if swiss else 0,
        -r["diff"],
        -r["points_for"],
        r["id"],
    ))
    rows = []
    for rank, row in enumerate(stats, start=1):
        entrant = tournament.entrant(row["id"])
        line = {
            "Rang": rank,
            "Équipe": entrant.label(),
            "Joués": row["played"],
            "Victoires": row["wins"],
            "Défaites": row["losses"],
        }
        if swiss:
            line["Buchholz"] = row["buchholz"]
        if not tournament.rules.winner_only:
            line["Pour"] = row["points_for"]
            line["Contre"] = row["points_against"]
            line["Diff."] = row["diff"]
        if entrant.name and tournament.team_size > 1:
            line["Joueurs"] = " / ".join(entrant.players)
        rows.append(line)
    return rows


def knockout_rows(tournament: TeamTournament, bracket: str = MAIN_BRACKET) -> list[dict]:
    """Classement d'un tableau : champion, finaliste, demi-finalistes (3-4)…"""
    bracket_rounds = rounds(tournament, bracket)
    if not bracket_rounds:
        return []
    entrants_in_bracket: list[int] = []
    for game in bracket_rounds[0]:
        entrants_in_bracket += [t for t in (game.team1, game.team2) if t is not None]
    total_rounds = math.ceil(math.log2(max(2, len(bracket_rounds[0]) * 2)))
    # Profondeur atteinte : dernier tour joué, +1 pour le vainqueur de la finale.
    reached_round: dict[int, int] = {}
    for round_index, games in enumerate(bracket_rounds, start=1):
        for game in games:
            for team in (game.team1, game.team2):
                if team is not None:
                    reached_round[team] = round_index
            if round_index == total_rounds and game.winner is not None and game.is_played:
                reached_round[game.winner] = total_rounds + 1
    eliminated = {g.loser for games in bracket_rounds for g in games if g.loser is not None}
    stats = {row["id"]: row for row in _standing_stats(tournament)}
    bracket_wins = {entrant_id: 0 for entrant_id in entrants_in_bracket}
    for games in bracket_rounds:
        for game in games:
            if game.winner is not None and game.is_played:
                bracket_wins[game.winner] += 1

    def depth(entrant_id: int) -> int:
        return reached_round.get(entrant_id, 1)

    ordered = sorted(
        entrants_in_bracket,
        key=lambda e: (-depth(e), -stats[e]["diff"], -stats[e]["points_for"], e),
    )
    rows = []
    for entrant_id in ordered:
        reached = depth(entrant_id)
        better = sum(1 for other in entrants_in_bracket if depth(other) > reached)
        same = sum(1 for other in entrants_in_bracket if depth(other) == reached)
        rank = f"{better + 1}" if same == 1 else f"{better + 1}-{better + same}"
        rows.append({
            "Rang": rank,
            "Équipe": tournament.label(entrant_id),
            "Parcours": _stage_label(reached, total_rounds)
            + ("" if entrant_id in eliminated or reached > total_rounds else " (en lice)"),
            "Victoires": bracket_wins[entrant_id],
        })
    return rows


def _stage_label(reached: int, total_rounds: int) -> str:
    if reached > total_rounds:
        return "Vainqueur"
    remaining = total_rounds - reached + 1
    return {1: "Finale", 2: "Demi-finale", 3: "Quart de finale", 4: "Huitième de finale"}.get(
        remaining, f"Tour {reached}"
    )


def round_label(tournament: TeamTournament, bracket: str, round_number: int) -> str:
    if is_pool_bracket(bracket):
        return f"{pool_name(bracket)}, tour {round_number}"
    if tournament.format not in (FORMAT_KNOCKOUT, FORMAT_POOLS):
        return f"Tour {round_number}"
    first_round_games = len(rounds(tournament, bracket)[0])
    total_rounds = math.ceil(math.log2(max(2, first_round_games * 2)))
    remaining = total_rounds - round_number + 1
    return {1: "Finale", 2: "Demi-finales", 3: "Quarts de finale", 4: "Huitièmes de finale"}.get(
        remaining, f"Tour {round_number}"
    )


# ---------------------------------------------------------------------------
# Sauvegarde
# ---------------------------------------------------------------------------

def tournament_to_dict(tournament: TeamTournament) -> dict:
    return {
        SCHEMA_KEY: SCHEMA_VERSION,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "format": tournament.format,
        "name": tournament.name,
        "date": tournament.date,
        "courts": tournament.courts,
        "team_size": tournament.team_size,
        "planned_rounds": tournament.planned_rounds,
        "consolation": tournament.consolation,
        "seed": tournament.seed,
        "rules": {
            "sport": tournament.rules.sport,
            "target": tournament.rules.target,
            "min_lead": tournament.rules.min_lead,
            "max_score": tournament.rules.max_score,
            "winner_only": tournament.rules.winner_only,
        },
        "entrants": [{"id": e.id, "players": e.players, "name": e.name} for e in tournament.entrants],
        "sides": [
            {"id": e.id, "players": e.players, "name": e.name, "members": e.members}
            for e in tournament.sides
        ],
        "rests": {str(number): ids for number, ids in tournament.rests.items()},
        "pool_count": tournament.pool_count,
        "qualifiers": tournament.qualifiers,
        "absent": list(tournament.absent),
        "last_batch": list(tournament.last_batch),
        "games": [
            {"id": g.id, "round": g.round, "team1": g.team1, "team2": g.team2,
             "bracket": g.bracket, "court": g.court, "score1": g.score1, "score2": g.score2,
             "started_at": g.started_at}
            for g in tournament.games
        ],
    }


def tournament_from_dict(data: dict) -> TeamTournament:
    if data.get(SCHEMA_KEY) != SCHEMA_VERSION:
        raise ValueError("Ce fichier n'est pas une sauvegarde de tournoi à équipes fixes.")
    return TeamTournament(
        format=data["format"],
        entrants=[Entrant(e["id"], list(e["players"]), e.get("name")) for e in data["entrants"]],
        courts=int(data["courts"]),
        rules=ScoreRules(**data["rules"]),
        team_size=int(data["team_size"]),
        name=data.get("name"),
        date=data.get("date"),
        planned_rounds=data.get("planned_rounds"),
        consolation=bool(data.get("consolation")),
        games=[Game(**g) for g in data["games"]],
        seed=data.get("seed"),
        sides=[
            Entrant(e["id"], list(e["players"]), e.get("name"), e.get("members"))
            for e in data.get("sides", [])
        ],
        rests={int(number): list(ids) for number, ids in data.get("rests", {}).items()},
        pool_count=data.get("pool_count"),
        qualifiers=data.get("qualifiers"),
        absent=list(data.get("absent", [])),
        last_batch=list(data.get("last_batch", [])),
    )


def is_team_tournament_data(data: dict) -> bool:
    return isinstance(data, dict) and SCHEMA_KEY in data


def save_tournament(tournament: TeamTournament, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", tournament.name or tournament.format).strip("_") or "tournoi"
    path = directory / f"{slug}_{tournament.date or 'sans_date'}_{tournament.format}.json"
    path.write_text(json.dumps(tournament_to_dict(tournament), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_tournament_bytes(content: bytes) -> TeamTournament:
    return tournament_from_dict(json.loads(content.decode("utf-8")))


# ---------------------------------------------------------------------------
# Export Excel
# ---------------------------------------------------------------------------

def export_to_bytes(tournament: TeamTournament) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    workbook = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="305496")

    def write_table(sheet, rows: list[dict]) -> None:
        if not rows:
            sheet.append(["Aucune donnée"])
            return
        sheet.append(list(rows[0]))
        for cell in sheet[1]:
            cell.font, cell.fill = header_font, header_fill
        for row in rows:
            sheet.append(list(row.values()))
        for column in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[column[0].column_letter].width = min(40, width + 2)

    info = workbook.active
    info.title = "Tournoi"
    for key, value in (
        ("Tournoi", tournament.name or ""),
        ("Date", tournament.date or ""),
        ("Format", FORMAT_LABELS[tournament.format]),
        ("Jeu", SPORT_PRESETS.get(tournament.rules.sport, {}).get("label", tournament.rules.sport)),
        ("Équipes", f"{len(tournament.entrants)} × {TEAM_SIZE_LABELS[tournament.team_size]}"),
        ("Terrains", tournament.courts),
    ):
        info.append([key, value])
        info.cell(info.max_row, 1).font = Font(bold=True)
    info.column_dimensions["A"].width = 14
    info.column_dimensions["B"].width = 40

    games_rows = [
        {
            "Tableau": (
                pool_name(g.bracket) if is_pool_bracket(g.bracket)
                else BRACKET_LABELS[g.bracket] if tournament.format in (FORMAT_KNOCKOUT, FORMAT_POOLS)
                else ""
            ),
            "Tour": round_label(tournament, g.bracket, g.round),
            "Terrain": g.court or "",
            "Équipe A": tournament.label(g.team1),
            "Score A": "" if g.is_bye else g.score1,
            "Score B": "" if g.is_bye else g.score2,
            "Équipe B": tournament.label(g.team2),
        }
        for g in tournament.games
    ]
    write_table(workbook.create_sheet("Matchs"), games_rows)
    write_table(workbook.create_sheet("Classement"), standings_rows(tournament))
    if tournament.format == FORMAT_POOLS:
        write_table(workbook.create_sheet("Poules"), [
            {"Poule": pool_name(bracket), **{k: v for k, v in row.items() if k != "_id"}}
            for bracket in pool_brackets(tournament)
            for row in pool_rows(tournament, bracket)
        ])
    if CONSOLATION_BRACKET in brackets(tournament):
        write_table(workbook.create_sheet("Consolante"), knockout_rows(tournament, CONSOLATION_BRACKET))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Fichier YAML
# ---------------------------------------------------------------------------

def yaml_settings(data: dict) -> dict:
    """
    Lit les réglages d'un tournoi à équipes depuis un YAML déjà chargé :

        tournoi: {mode: suisse, nom, date, terrains, jeu: petanque,
                  taille_equipe: 3, parties: 4, consolante: true,
                  score_cible: 13, ecart_min: 1, score_max: 13}
        equipes: ["Nom : Ana, Bob, Cid", {nom: ..., joueurs: [...]}]
        joueurs: [Ana, Bob, ...]   # mêlée ou tirage au sort
    """
    tournament = data.get("tournoi") or {}
    sport = str(tournament.get("jeu") or "petanque").strip().lower()
    if sport not in SPORT_PRESETS:
        sport = "libre"
    preset = SPORT_PRESETS[sport]
    teams = []
    for entry in data.get("equipes") or []:
        if isinstance(entry, str):
            name, _, players = entry.partition(":") if ":" in entry else ("", "", entry)
            members = [p.strip() for p in re.split(r"[,;/+]", players) if p.strip()]
            teams.append({"players": members, "name": name.strip() or None})
        elif isinstance(entry, dict):
            members = entry.get("joueurs") or [
                entry[key] for key in ("joueur1", "joueur2", "joueur3", "joueur4") if entry.get(key)
            ]
            teams.append({"players": [str(p).strip() for p in members], "name": entry.get("nom") or None})
    return {
        "sport": sport,
        "team_size": int(tournament.get("taille_equipe") or preset["team_size"]),
        "rounds": tournament.get("parties"),
        "consolation": bool(tournament.get("consolante", True)),
        "pool_count": tournament.get("poules"),
        "qualifiers": tournament.get("qualifies_par_poule", 2),
        "target": tournament.get("score_cible", preset["rules"].target),
        "min_lead": tournament.get("ecart_min", preset["rules"].min_lead),
        "max_score": tournament.get("score_max", preset["rules"].max_score),
        "teams": teams,
        "players": [str(p).strip() for p in data.get("joueurs") or [] if str(p).strip()],
    }


def settings_to_yaml_data(
    tournament_format: str,
    *,
    name: str,
    date: str | None,
    courts: int,
    sport: str,
    team_size: int,
    rules: ScoreRules,
    rounds: int | None = None,
    consolation: bool = True,
    teams: list[dict] | None = None,
    players: list[str] | None = None,
    pool_count: int | None = None,
    qualifiers: int | None = None,
) -> dict:
    tournament = {
        "mode": tournament_format,
        "nom": name,
        "date": date,
        "terrains": courts,
        "jeu": sport,
        "taille_equipe": team_size,
    }
    if rounds:
        tournament["parties"] = int(rounds)
    if tournament_format in (FORMAT_KNOCKOUT, FORMAT_POOLS):
        tournament["consolante"] = consolation
    if tournament_format == FORMAT_POOLS:
        tournament["poules"] = pool_count
        tournament["qualifies_par_poule"] = qualifiers
    if not rules.winner_only:
        tournament["score_cible"] = rules.target or 0
        tournament["ecart_min"] = rules.min_lead
        tournament["score_max"] = rules.max_score or 0
    data: dict = {"tournoi": tournament}
    if teams:
        data["equipes"] = [
            (f"{team['name']} : " if team.get("name") else "") + ", ".join(team["players"])
            for team in teams
        ]
    if players:
        data["joueurs"] = list(players)
    return data
