from collections import Counter, defaultdict

from config import joueurs_actifs_par_manche, joueurs_au_repos_par_manche, manches_par_tournoi, matchs_par_manche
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
        expected = manches_par_tournoi(len(tournament.players))
        actual = len(tournament.rounds)

        print(f"Manches : {actual}/{expected}")

        return actual == expected

    def _validate_teams_per_round(self, tournament: Tournament) -> bool:
        expected = matchs_par_manche(len(tournament.players)) * 2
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
            absent_ids = {player.id for player in rnd.absent_players}
            available_ids = expected_players - absent_ids
            expected_active_count = (len(available_ids) // 4) * 4
            expected_resting_count = len(available_ids) - expected_active_count
            seen = []

            for team in rnd.teams:
                seen.extend(team.ids())

            counter = Counter(seen)
            resting_ids = [player.id for player in rnd.resting_players]
            all_round_ids = set(seen) | set(resting_ids) | absent_ids

            if len(seen) != expected_active_count or any(v != 1 for v in counter.values()):
                print(f"❌ Manche {rnd.number} : joueur actif absent ou en double")
                print(counter)
                ok = False

            if len(resting_ids) != expected_resting_count or len(resting_ids) != len(set(resting_ids)):
                print(f"❌ Manche {rnd.number} : joueurs au repos invalides")
                print(resting_ids)
                ok = False

            if (
                all_round_ids != expected_players
                or set(seen) & set(resting_ids)
                or set(seen) & absent_ids
                or set(resting_ids) & absent_ids
            ):
                print(f"❌ Manche {rnd.number} : répartition actifs/repos invalide")
                print(f"Actifs : {seen}")
                print(f"Repos : {resting_ids}")
                print(f"Absents : {sorted(absent_ids)}")
                ok = False

        if ok:
            print("Joueurs actifs et au repos cohérents par manche ✅")

        return ok

    def _validate_unique_pairs(self, tournament: Tournament) -> bool:
        counter = Counter()

        for rnd in tournament.rounds:
            for team in rnd.teams:
                counter[team.ids()] += 1

        duplicates = [pair for pair, count in counter.items() if count > 1]
        expected = sum(len(rnd.teams) for rnd in tournament.rounds)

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

        for rnd in tournament.rounds:
            available_count = len(tournament.players) - len(rnd.absent_players)
            expected = available_count // 4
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
