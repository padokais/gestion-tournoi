# Guide développeur

Ce guide présente l'architecture du projet et les points d'extension principaux.

## Architecture générale

Le projet est organisé autour de trois flux :

1. Charger et valider la configuration.
2. Générer un tournoi 2 contre 2.
3. Exporter, relire ou continuer le tournoi via Excel.

La CLI `tournament.py` sert de point d'entrée unique.

## Rôle des modules

- `tournament.py` : commandes `generate`, `resume`, `validate`, `continue`, `benchmark`.
- `config.py` : chargement YAML, constantes de format, calcul des quotas de jeux.
- `validation_config.py` : validation des joueurs, jeux, manches, dates et absences.
- `models.py` : dataclasses `Player`, `Team`, `Match`, `Round`, `Tournament`.
- `planning_generator.py` : génération des manches, des binômes et des repos.
- `match_optimizer.py` : optimisation des matchs pour limiter les répétitions d'adversaires.
- `game_allocator.py` : affectation des jeux selon les quotas.
- `validator.py` : contrôles du tournoi généré.
- `excel_export.py` : création du classeur Excel.
- `excel_import.py` : reconstruction d'un tournoi depuis Excel.
- `dynamic_tournament.py` : état du tournoi et régénération des manches restantes.
- `benchmark.py` : mesure de performance du moteur.

## Fonctionnement du moteur

Le moteur génère toujours des matchs 2 contre 2.

Pour chaque manche :

- il crée le maximum de matchs possible ;
- il place les joueurs restants au repos ;
- il limite les répétitions de partenaires ;
- il optimise les adversaires ;
- il répartit les jeux selon les quotas calculés.

Le format actuel accepte de 8 à 28 joueurs.

## Import et export Excel

`excel_export.py` crée le classeur complet :

- feuille `Paramètres` ;
- feuille `Tournoi` ;
- feuilles masquées `Calculs` et `Statistiques` ;
- feuille `Classement` ;
- feuille `Règles`.

`excel_import.py` relit le classeur généré. Une manche est considérée comme jouée uniquement si tous ses matchs ont un gagnant.

L'import reconstruit les joueurs, équipes, matchs, jeux, gagnants et repos.

## TournamentState

`TournamentState` représente l'état déjà connu du tournoi :

- manches jouées ;
- résultats connus ;
- partenaires déjà rencontrés ;
- adversaires déjà rencontrés ;
- repos déjà effectués ;
- jeux joués par joueur.

Il peut être construit depuis un `Tournament` ou depuis un fichier Excel.

Le mode `continue` utilise cet état pour conserver les manches jouées et recalculer les manches restantes.

## Stratégie de tests

Les tests couvrent :

- la configuration ;
- la validation ;
- la génération des manches ;
- les repos ;
- les matchs ;
- l'affectation des jeux ;
- l'export Excel ;
- l'import Excel ;
- la CLI ;
- le benchmark.

La suite complète se lance avec :

```bash
pytest
```

## Ajouter une fonctionnalité

Avant d'ajouter une fonctionnalité :

1. Identifier si elle touche la configuration, le moteur, Excel ou la CLI.
2. Ajouter ou adapter les tests au plus près du comportement attendu.
3. Garder le moteur indépendant d'Excel quand c'est possible.
4. Préserver la compatibilité de `python tournament.py generate`.
5. Lancer toute la suite `pytest`.

Pour une fonctionnalité dynamique, privilégier `dynamic_tournament.py` afin de ne pas fragiliser le générateur complet existant.
