from collections import Counter


class Validator:

    def validate_pairs(self, pairs):

        counter = Counter()

        for team in pairs:

            counter[team.ids()] += 1

        print()

        print("===== VALIDATION =====")

        print(
            f"Nombre de binômes : {len(counter)}"
        )

        duplicates = [
            pair
            for pair, n in counter.items()
            if n > 1
        ]

        print(
            f"Doublons : {len(duplicates)}"
        )

        if duplicates:

            print(duplicates)

            return False

        print("Validation OK")

        return True