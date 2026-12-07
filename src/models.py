from dataclasses import dataclass, field


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    level: int | None = None


@dataclass(frozen=True)
class Team:
    player1: Player
    player2: Player

    def __post_init__(self):
        if self.player1.id > self.player2.id:
            old_player1 = self.player1
            old_player2 = self.player2
            object.__setattr__(self, "player1", old_player2)
            object.__setattr__(self, "player2", old_player1)

    def ids(self) -> tuple[int, int]:
        return self.player1.id, self.player2.id

    def players(self) -> tuple[Player, Player]:
        return self.player1, self.player2

    def contains(self, player: Player) -> bool:
        return player.id in self.ids()

    def __str__(self) -> str:
        return f"{self.player1.name} + {self.player2.name}"


@dataclass
class Match:
    team1: Team
    team2: Team
    game: str | None = None
    winner: int | None = None
    court: int | None = None

    def opponent_pairs(self) -> list[tuple[int, int]]:
        first = (self.team1.player1.id, self.team1.player2.id)
        second = (self.team2.player1.id, self.team2.player2.id)
        return [(a, b) if a <= b else (b, a) for a in first for b in second]

    def __str__(self) -> str:
        return f"{self.team1}  VS  {self.team2}"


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
