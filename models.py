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
            p1 = self.player2
            p2 = self.player1

            object.__setattr__(self, "player1", p1)
            object.__setattr__(self, "player2", p2)

    def ids(self):

        return (
            self.player1.id,
            self.player2.id
        )


@dataclass
class Match:

    team1: Team
    team2: Team

    game: str | None = None

    winner: int | None = None


@dataclass
class Round:

    number: int

    matches: list[Match] = field(default_factory=list)


@dataclass
class Tournament:

    players: list[Player]

    rounds: list[Round] = field(default_factory=list)