"""
Briques de base d'un tournoi par manches : joueur, équipe (un ou deux
joueurs), match, manche et tournoi.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    level: int | None = None
    gender: str | None = None  # "H" ou "F" (facultatif), pour éviter 2 hommes contre 2 femmes


@dataclass(frozen=True)
class Team:
    player1: Player
    # Absent pour le joueur seul d'un match à 2 contre 1.
    player2: Player | None = None

    def __post_init__(self):
        if self.player2 is not None and self.player1.id > self.player2.id:
            old_player1 = self.player1
            old_player2 = self.player2
            object.__setattr__(self, "player1", old_player2)
            object.__setattr__(self, "player2", old_player1)

    @property
    def is_solo(self) -> bool:
        return self.player2 is None

    def ids(self) -> tuple[int, ...]:
        return tuple(player.id for player in self.players())

    def players(self) -> tuple[Player, ...]:
        return (self.player1,) if self.player2 is None else (self.player1, self.player2)

    def __str__(self) -> str:
        return " + ".join(player.name for player in self.players())


@dataclass
class Match:
    team1: Team
    team2: Team
    game: str | None = None
    winner: int | None = None
    court: int | None = None

    def opponent_pairs(self) -> list[tuple[int, int]]:
        first = self.team1.ids()
        second = self.team2.ids()
        return [(a, b) if a <= b else (b, a) for a in first for b in second]

    def __str__(self) -> str:
        return f"{self.team1}  VS  {self.team2}"

    @property
    def is_two_vs_one(self) -> bool:
        return self.team1.is_solo or self.team2.is_solo


@dataclass
class Round:
    number: int
    teams: list[Team] = field(default_factory=list)
    matches: list[Match] = field(default_factory=list)
    resting_players: list[Player] = field(default_factory=list)
    absent_players: list[Player] = field(default_factory=list)
    # Rotation continue : début et fin du match (secondes depuis l'époque Unix).
    started_at: float | None = None
    finished_at: float | None = None


@dataclass
class Tournament:
    players: list[Player]
    rounds: list[Round] = field(default_factory=list)
    mode: str = "jeux_insolites"
    courts: int | None = None
    name: str | None = None
    date: str | None = None
    match_counts_by_round: list[int] | None = None
    game_order: list[str] = field(default_factory=list)
    game_rules: dict[str, dict[str, str]] = field(default_factory=dict)
    absences: list[dict] = field(default_factory=list)
    rotation: str = "manches"
    paused_players: list[int] = field(default_factory=list)
    target_matches: int | None = None
    # Phase finale (rotation continue) : nombre de matchs de chacun à son début,
    # et numéro de son premier match.
    final_phase_from: int | None = None
    final_phase_first_match: int | None = None
    # L'organisateur a choisi « Terminer le tournoi ».
    closed: bool = False
