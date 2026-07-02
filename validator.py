from collections import Counter, defaultdict

from models import Tournament


class Validator:
    def validate_tournament(self, tournament: Tournament) -> bool:
        ok = True

        print("\n===== VALIDATION V0.3 =====")

        ok &= self._validate_number_of_rounds(tournament)
        ok &= self._validate_teams_per_round(tournament)
        ok &= self._validate_players_once_per_round(tournament)
        ok &= self._validate_unique_pairs(tournament)
        ok &= self._validate_matches_per_round(tournament)
        ok &= self._validate_match_players(tournament)
        ok &= self._validate_games(tournament)
        
        self._print_game_report(tournament)
        self._print_opponent_report(tournament)

        if ok:
            print("\n✅ Validation globale OK")
        else:
            print("\n❌ Validation globale échouée")

        return ok

    def _validate_number_of_rounds(self, tournament: Tournament) -> bool:
        expected = len(tournament.players) - 1
        actual = len(tournament.rounds)

        print(f"Manches : {actual}/{expected}")

        return actual == expected

    def _validate_teams_per_round(self, tournament: Tournament) -> bool:
        expected = len(tournament.players) // 2
        ok = True

        for rnd in tournament.rounds:
            if len(rnd.teams) != expected:
                print(
                    f"❌ Manche {rnd.number} : "
                    f"{len(rnd.teams)} équipes au lieu de {expected}"
                )
                ok = False

        if ok:
            print(f"Équipes par manche : {expected} ✅")

        return ok

    def _validate_players_once_per_round(self, tournament: Tournament) -> bool:
        ok = True
        expected_players = {p.id for p in tournament.players}

        for rnd in tournament.rounds:
            seen = []

            for team in rnd.teams:
                seen.extend(team.ids())

            counter = Counter(seen)

            if set(seen) != expected_players or any(v != 1 for v in counter.values()):
                print(f"❌ Manche {rnd.number} : joueur absent ou en double")
                print(counter)
                ok = False

        if ok:
            print("Chaque joueur joue une fois par manche ✅")

        return ok

    def _validate_unique_pairs(self, tournament: Tournament) -> bool:
        counter = Counter()

        for rnd in tournament.rounds:
            for team in rnd.teams:
                counter[team.ids()] += 1

        duplicates = [pair for pair, count in counter.items() if count > 1]
        expected = len(tournament.players) * (len(tournament.players) - 1) // 2

        print(f"Binômes uniques : {len(counter)}/{expected}")

        if duplicates:
            print("❌ Binômes répétés :")
            for pair in duplicates:
                print(pair)
            return False

        print("Aucun binôme répété ✅")
        return len(counter) == expected

    def _validate_matches_per_round(self, tournament: Tournament) -> bool:
        ok = True
        expected = len(tournament.players) // 4

        for rnd in tournament.rounds:
            if len(rnd.matches) != expected:
                print(
                    f"❌ Manche {rnd.number} : "
                    f"{len(rnd.matches)} matchs au lieu de {expected}"
                )
                ok = False

        if ok:
            print(f"Matchs par manche : {expected} ✅")

        return ok

    def _validate_match_players(self, tournament: Tournament) -> bool:
        ok = True

        for rnd in tournament.rounds:
            for match in rnd.matches:
                ids = (
                    list(match.team1.ids())
                    + list(match.team2.ids())
                )

                if len(ids) != len(set(ids)):
                    print(f"❌ Manche {rnd.number} : joueur en double dans un match")
                    print(match)
                    ok = False

        if ok:
            print("Aucun joueur en double dans un match ✅")

        return ok

    def _print_opponent_report(self, tournament: Tournament) -> None:
        opponent_counts = defaultdict(int)

        for rnd in tournament.rounds:
            for match in rnd.matches:
                for pair in match.opponent_pairs():
                    opponent_counts[pair] += 1

        counts = Counter(opponent_counts.values())

        print("\n===== ADVERSAIRES =====")
        print(f"Paires d'adversaires rencontrées : {len(opponent_counts)}")
        print(f"Max rencontres entre deux adversaires : {max(opponent_counts.values())}")

        for n in sorted(counts):
            print(f"{n} rencontre(s) : {counts[n]} paires")

        print("\nDétail par joueur :")

        for player in tournament.players:
            per_player = []

            for other in tournament.players:
                if player.id == other.id:
                    continue

                pair = tuple(sorted((player.id, other.id)))
                per_player.append(opponent_counts.get(pair, 0))

            print(
                f"{player.name} : "
                f"min={min(per_player)}, "
                f"max={max(per_player)}, "
                f"total={sum(per_player)}"
            )

    def _validate_games(self, tournament: Tournament) -> bool:
        ok = True

        for rnd in tournament.rounds:
            games = [match.game for match in rnd.matches]

            if any(game is None for game in games):
                print(f"❌ Manche {rnd.number} : jeu manquant")
                ok = False

            if len(games) != len(set(games)):
                print(f"❌ Manche {rnd.number} : jeu utilisé deux fois")
                ok = False

        if ok:
            print("Jeux affectés correctement par manche ✅")

        return ok

    def _print_game_report(self, tournament: Tournament) -> None:
        from collections import Counter, defaultdict

        game_counter = Counter()
        player_games = defaultdict(Counter)

        for rnd in tournament.rounds:
            for match in rnd.matches:
                game_counter[match.game] += 1

                for player in (
                    match.team1.player1,
                    match.team1.player2,
                    match.team2.player1,
                    match.team2.player2,
                ):
                    player_games[player.name][match.game] += 1

        print("\n===== JEUX =====")

        for game, count in sorted(game_counter.items()):
            print(f"{game} : {count} match(s)")

        print("\nJeux différents par joueur :")

        for player in tournament.players:
            count = len(player_games[player.name])
            print(f"{player.name} : {count} jeu(x) différent(s)")