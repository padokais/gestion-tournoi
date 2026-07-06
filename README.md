# Tournoi de jeux insolites

Generateur de tournoi 2 contre 2 pour 8 a 28 joueurs.

Le projet genere automatiquement un planning de tournoi, repartit les jeux selon leur ordre de priorite, equilibre les joueurs au repos lorsque l'effectif ne permet pas de faire jouer tout le monde, puis produit un classeur Excel pret a utiliser pour saisir les resultats et calculer le classement.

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

## Configuration

La configuration principale se fait dans `config_tournoi.yaml`.

Format recommande :

```yaml
tournoi:
  nom: Tournoi jeux insolites
  date: 2026-07-04

joueurs:
  - Alice
  - Bob
  - Claire
  - David
  - Emma
  - Farid
  - Gina
  - Hugo

jeux:
  - Cornhole
  - Mölkky
  - Palet Breton
  - Bibock
  - Jeu de la grenouille
  - Fléchettes danoises
  - Kubb
```

Les jeux sont listes du plus prioritaire au moins prioritaire.

Les quotas de matchs par jeu sont calcules automatiquement :

- si le nombre total de matchs est divisible par le nombre de jeux, tous les jeux sont joues autant de fois ;
- sinon, les matchs restants sont attribues aux premiers jeux de la liste.

Exemples :

- 33 matchs, 7 jeux : les 5 premiers jeux ont 5 matchs, les 2 derniers ont 4 matchs ;
- 22 matchs, 7 jeux : le premier jeu a 4 matchs, les 6 autres ont 3 matchs.

L'ancien format reste compatible, mais il n'est plus recommande :

```yaml
jeux:
  - nom: Cornhole
    matchs: 5
  - nom: Kubb
    matchs: 4
```

Si `config_tournoi.yaml` est absent, le projet utilise les valeurs par defaut de `config.py`.

## Generation

Pour generer le tournoi et le fichier Excel :

```bash
.venv/bin/python main.py
```

Le programme :

1. charge la configuration ;
2. valide les joueurs, les jeux, le nom et la date ;
3. genere les manches, les binomes, les matchs et les jeux ;
4. valide le tournoi ;
5. affiche le planning dans le terminal ;
6. genere le classeur Excel dans `output/`.

Le nom du fichier Excel contient :

- le nom du tournoi ;
- le nombre de joueurs ;
- la date.

Exemple :

```text
output/Tournoi_jeux_insolites_12_joueurs_2026-07-04.xlsx
```

## Fonctionnement du tournoi

Le tournoi est toujours en 2 contre 2.

Le nombre de joueurs doit etre compris entre 8 et 28.

A chaque manche :

- le generateur cree le maximum de matchs 2v2 possible ;
- les joueurs restants sont au repos ;
- les repos sont repartis aussi equitablement que possible.

Exemples :

```text
8 joueurs  -> 2 matchs, 0 repos
10 joueurs -> 2 matchs, 2 repos
11 joueurs -> 2 matchs, 3 repos
12 joueurs -> 3 matchs, 0 repos
16 joueurs -> 4 matchs, 0 repos
28 joueurs -> 7 matchs, 0 repos
```

Pour un nombre pair sans repos, le tournoi comporte generalement `N - 1` manches.

Lorsqu'il y a des repos, par exemple avec un effectif impair ou non multiple de 4, le nombre de manches est ajuste automatiquement afin d'equilibrer les repos.

## Classement

Le classement est calcule automatiquement dans Excel a partir des resultats saisis dans la feuille `Tournoi`.

Les criteres de classement sont :

1. Victoires ;
2. Difficulté du parcours ;
3. Force des partenaires ;
4. Tirage au sort.

La difficulte du parcours correspond a la somme des points obtenus par les adversaires rencontres.

La force des partenaires correspond a la somme des points obtenus par les partenaires rencontres. En cas d'egalite, une valeur plus basse est meilleure.

## Feuilles Excel

Le classeur genere contient les feuilles suivantes :

- `Paramètres` : nom du tournoi, date, joueurs, jeux, quotas calcules, points de victoire/defaite et controle des quotas.
- `Tournoi` : feuille principale du jour J, avec les matchs, les joueurs au repos et la saisie de l'equipe gagnante.
- `Calculs` : feuille masquee contenant les formules intermediaires du classement.
- `Classement` : classement trie automatiquement avec podium et dernier joueur mis en evidence.
- `Statistiques` : feuille masquee avec statistiques joueurs et jeux.
- `Règles` : rappel du fonctionnement du tournoi, des criteres de classement et des regles courtes des jeux.

La feuille `Tournoi` contient une liste deroulante pour saisir le vainqueur :

- `Equipe A`
- `Equipe B`

## Tests

Depuis la racine du depot :

```bash
.venv/bin/pytest
```

Les tests couvrent notamment :

- le chargement de la configuration YAML ;
- la generation automatique des quotas de jeux ;
- la validation de configuration ;
- la generation des manches avec repos ;
- l'unicite des binomes ;
- la validite des matchs ;
- l'affectation des jeux ;
- les performances du moteur jusqu'a 28 joueurs ;
- la structure dynamique du fichier Excel.

## Principaux modules

- `config.py` : charge la configuration et calcule les constantes du tournoi.
- `validation_config.py` : valide la configuration.
- `models.py` : definit les objets metier.
- `planning_generator.py` : genere les manches, les binomes et les repos.
- `match_optimizer.py` : limite les repetitions d'adversaires.
- `game_allocator.py` : affecte les jeux selon les quotas calcules.
- `validator.py` : controle le tournoi genere.
- `excel_export.py` : genere le classeur Excel.
- `benchmark.py` : mesure les performances du moteur sur plusieurs tailles de tournoi.

## Organisation des fichiers

```text
.
├── benchmark.py
├── config.py
├── config_tournoi.yaml
├── excel_export.py
├── game_allocator.py
├── main.py
├── match_optimizer.py
├── models.py
├── planning_generator.py
├── requirements.txt
├── validation_config.py
├── validator.py
├── tests/
└── output/
```

Le dossier `output/` contient les fichiers generes et n'est pas versionne.
