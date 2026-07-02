from dataclasses import dataclass, field


@dataclass(frozen=True)
class Player:
    id: int
    name: str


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


@dataclass
class Round:
    number: int
    teams: list[Team] = field(default_factory=list)
    matches: list[Match] = field(default_factory=list)


@dataclass
class Tournament:
    players: list[Player]
    rounds: list[Round] = field(default_factory=list)