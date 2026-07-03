# Tournoi de jeux insolites

Ce projet genere automatiquement le planning d'un tournoi de jeux insolites pour 12 joueurs.

Il produit des manches dans lesquelles :

- chaque joueur joue une fois par manche ;
- tous les binomes de joueurs sont uniques sur l'ensemble du tournoi ;
- les matchs opposent deux equipes de deux joueurs ;
- les repetitions d'adversaires sont limitees ;
- les jeux sont repartis de facon equilibree ;
- chaque joueur joue a tous les jeux ;
- un fichier Excel peut etre genere pour organiser le tournoi et saisir les resultats.

## Architecture

Le projet est une application Python simple, organisee en modules a la racine du depot.

Le pipeline principal est le suivant :

1. `main.py` cree les joueurs.
2. `PlanningGenerator` genere les manches et les binomes.
3. `MatchOptimizer` transforme les equipes de chaque manche en matchs.
4. `GameAllocator` affecte les jeux aux matchs.
5. `Validator` controle la coherence du tournoi.
6. `ExcelExporter` genere le fichier Excel `output/tournoi.xlsx`.

## Principaux modules

### `config.py`

Contient les constantes du tournoi :

- nombre de joueurs ;
- nombre de manches ;
- nombre de matchs par manche ;
- liste des jeux ;
- chemins du projet et du dossier de sortie.

### `models.py`

Definit les objets metier :

- `Player` : un joueur ;
- `Team` : une equipe de deux joueurs ;
- `Match` : un match entre deux equipes, avec un jeu et un vainqueur optionnels ;
- `Round` : une manche contenant les equipes et les matchs ;
- `Tournament` : le tournoi complet.

### `planning_generator.py`

Orchestre la generation du tournoi.

Il commence par creer toutes les manches avec une rotation des joueurs, puis delegue :

- l'optimisation des matchs a `MatchOptimizer` ;
- l'affectation des jeux a `GameAllocator`.

### `match_optimizer.py`

Transforme les equipes d'une manche en matchs.

L'objectif est de limiter les repetitions d'adversaires entre les joueurs. Le module utilise une recherche de type beam search pour conserver les meilleurs plannings candidats.

### `game_allocator.py`

Affecte les jeux aux matchs.

Les contraintes principales sont :

- pas de doublon de jeu dans une meme manche ;
- distribution globale equilibree des jeux ;
- chaque joueur doit jouer a tous les jeux.

Le module utilise aussi une recherche de type beam search.

### `validator.py`

Verifie la coherence du tournoi et affiche un rapport console :

- nombre de manches ;
- nombre d'equipes par manche ;
- presence unique de chaque joueur dans chaque manche ;
- unicite des binomes ;
- nombre de matchs par manche ;
- absence de joueur duplique dans un match ;
- affectation des jeux ;
- repartition des jeux ;
- statistiques d'adversaires.

### `excel_export.py`

Genere un classeur Excel avec les feuilles suivantes :

- `Parametres` : liste des joueurs et des jeux ;
- `Planning` : planning complet du tournoi ;
- `Resultats` : planning avec une colonne de saisie du vainqueur ;
- `Classement` : structure de classement.

## Dependances

Les dependances sont listees dans `requirements.txt` :

- `openpyxl` ;
- `pytest` ;
- `ortools` ;
- `pandas` ;
- `numpy` ;
- `networkx` ;
- `rich`.

Les modules actuellement utilises directement par le projet sont principalement :

- `openpyxl` pour l'export Excel ;
- `pytest` pour les tests.

## Installation

Depuis la racine du depot :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Si l'environnement virtuel existe deja :

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## Lancer les tests

Depuis la racine du depot :

```bash
.venv/bin/pytest
```

La suite de tests verifie notamment :

- la generation des manches ;
- l'unicite des binomes ;
- la validite des matchs ;
- la limitation des repetitions d'adversaires ;
- l'affectation des jeux ;
- la distribution globale des jeux ;
- la generation et la structure du fichier Excel.

## Generer le tournoi

Pour generer le tournoi, lancer :

```bash
.venv/bin/python main.py
```

Le programme :

1. cree les joueurs ;
2. genere le tournoi complet ;
3. valide le tournoi ;
4. genere le fichier Excel si la validation reussit ;
5. affiche le planning dans le terminal.

## Generer le fichier Excel

Le fichier Excel est genere automatiquement par `main.py` lorsque le tournoi est valide :

```bash
.venv/bin/python main.py
```

Le fichier de sortie est :

```text
output/tournoi.xlsx
```

Le dossier `output/` est ignore par Git, car il contient des fichiers generes.

## Organisation des fichiers

```text
.
├── config.py
├── excel_export.py
├── game_allocator.py
├── main.py
├── match_optimizer.py
├── models.py
├── planning_generator.py
├── requirements.txt
├── validator.py
├── output/
│   └── tournoi.xlsx
└── tests/
    ├── conftest.py
    ├── test_excel_export.py
    ├── test_games.py
    ├── test_matches.py
    ├── test_pairs.py
    └── test_rounds.py
```

## Roadmap restante

Les points suivants restent a developper ou a consolider :

- calcul automatique du classement dans la feuille `Classement` ;
- exploitation du champ `winner` dans le modele `Match` ;
- liaison entre la saisie des resultats Excel et le calcul des victoires, defaites et points ;
- personnalisation des joueurs sans modifier le code ;
- personnalisation des jeux sans modifier le code ;
- clarification des dependances réellement necessaires dans `requirements.txt` ;
- utilisation plus systematique des constantes declarees dans `config.py` ;
- ajout eventuel d'une interface de saisie ou d'import de participants.
