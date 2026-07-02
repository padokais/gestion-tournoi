from collections import Counter

from models import Tournament


class Validator:
    def validate_rounds(self, tournament: Tournament) -> bool:
        ok = True

        print("\n===== VALIDATION V0.2 =====")

        ok &= self._validate_number_of_rounds(tournament)
        ok &= self._validate_teams_per_round(tournament)
        ok &= self._validate_players_once_per_round(tournament)
        ok &= self._validate_unique_pairs(tournament)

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