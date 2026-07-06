# Tournoi de jeux insolites

Generateur de tournoi pour des jeux en binomes.

Le projet produit un planning complet, controle sa coherence, puis genere un classeur Excel utilisable le jour du tournoi pour saisir les resultats, calculer le classement et consulter des statistiques.

## Etat actuel

La branche `develop` correspond au moteur stable actuel :

- configuration externe via `config_tournoi.yaml` ;
- joueurs et jeux configurables sans modifier le code Python ;
- quotas de matchs par jeu configurables ;
- matchs en equipes de deux contre deux ;
- nombre de joueurs attendu actuellement : multiple de 4, avec au moins 8 joueurs ;
- pas encore de gestion generique des absences ;
- sortie Excel nommee avec le nom et la date du tournoi.

La branche `urgence-11-joueurs` a servi a gerer le tournoi reel avec 11 joueurs. Elle contient des idees utiles pour les absences, mais elle n'est pas la base propre du moteur generique.

## Architecture

Le pipeline principal est le suivant :

1. `config.py` charge la configuration depuis `config_tournoi.yaml` si le fichier existe, sinon depuis les valeurs par defaut.
2. `validation_config.py` verifie que la configuration est coherente.
3. `main.py` cree les joueurs a partir de la configuration.
4. `PlanningGenerator` genere les manches et les binomes.
5. `MatchOptimizer` transforme les equipes de chaque manche en matchs.
6. `GameAllocator` affecte les jeux selon les quotas.
7. `Validator` controle le tournoi genere.
8. `ExcelExporter` genere le classeur Excel.

## Configuration

La configuration principale se fait dans `config_tournoi.yaml` :

```yaml
tournoi:
  nom: Tournoi jeux insolites
  date: 2026-07-04

joueurs:
  - Joueur 1
  - Joueur 2

jeux:
  - nom: Cornhole
    matchs: 5
  - nom: Kubb
    matchs: 4
```

Si `config_tournoi.yaml` est absent, le projet utilise les valeurs par defaut declarees dans `config.py`.

Les controles de configuration verifient notamment :

- la presence des joueurs ;
- l'unicite des noms de joueurs ;
- l'absence de noms vides ;
- un nombre de joueurs multiple de 4 ;
- au moins 8 joueurs ;
- la presence des jeux ;
- l'unicite des jeux ;
- la coherence entre les jeux et les quotas ;
- des quotas entiers strictement positifs ;
- une somme de quotas egale au nombre total de matchs ;
- un nom de tournoi non vide ;
- une date au format `YYYY-MM-DD`.

## Fichier Excel

Le classeur genere contient les feuilles suivantes :

- `Parametres` : nom du tournoi, date, joueurs, jeux, quotas, points de victoire/defaite et controle des quotas.
- `Tournoi` : feuille de pilotage du tournoi, avec les matchs et la saisie de l'equipe gagnante.
- `Calculs` : feuille masquee contenant les formules intermediaires du classement.
- `Classement` : vue triee du classement.
- `Statistiques` : statistiques joueurs et jeux.

La feuille `Tournoi` contient une liste deroulante pour saisir le vainqueur :

- `Equipe A`
- `Equipe B`

Le classement est base sur la feuille `Calculs` et trie les joueurs par :

1. points decroissants ;
2. Buchholz decroissant ;
3. coefficient partenaires croissant ;
4. victoires decroissantes ;
5. nom de joueur croissant.

## Fichiers de sortie

Le fichier principal est genere dans `output/` avec un nom derive du tournoi et de sa date, par exemple :

```text
output/Tournoi_jeux_insolites_2026-07-04.xlsx
```

Le projet conserve aussi la compatibilite avec :

```text
output/tournoi.xlsx
```

Le dossier `output/` contient des fichiers generes et n'est pas versionne.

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

## Dependances

Les dependances sont declarees dans `requirements.txt`.

Dependances utilisees directement par le code actuel :

- `openpyxl` pour l'export Excel ;
- `pyYAML` pour charger `config_tournoi.yaml` ;
- `pytest` pour les tests.

Des dependances historiques restent presentes dans `requirements.txt` et pourront etre revalidees lors d'un nettoyage dedie :

- `ortools`
- `pandas`
- `numpy`
- `networkx`
- `rich`

## Lancer les tests

Depuis la racine du depot :

```bash
.venv/bin/pytest
```

Les tests couvrent notamment :

- le chargement de la configuration YAML ;
- la validation de configuration ;
- la generation des manches ;
- l'unicite des binomes ;
- la validite des matchs ;
- l'affectation des jeux ;
- les quotas de jeux ;
- la structure du fichier Excel ;
- les formules de classement et de statistiques.

## Generer le tournoi

Pour generer le tournoi complet :

```bash
.venv/bin/python main.py
```

Le programme :

1. charge la configuration ;
2. valide la configuration ;
3. genere le tournoi ;
4. valide le tournoi ;
5. affiche le planning dans le terminal ;
6. genere le fichier Excel dans `output/`.

## Organisation des fichiers

```text
.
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
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_excel_export.py
│   ├── test_games.py
│   ├── test_matches.py
│   ├── test_pairs.py
│   ├── test_rounds.py
│   └── test_validation_config.py
└── output/
    └── fichiers Excel generes
```

## Limites actuelles

Le moteur actuel est fiable pour le format stable de `develop`, mais il n'est pas encore totalement generique.

Limites connues :

- le nombre de joueurs doit etre un multiple de 4 ;
- les matchs sont toujours en deux contre deux ;
- chaque joueur joue une fois par manche ;
- il n'existe pas encore de modele propre pour les absences ;
- plusieurs modules supposent implicitement 4 joueurs par match ;
- certaines mises en forme Excel supposent le format courant du tournoi ;
- les statistiques Excel sont dynamiques sur les valeurs, mais leur disposition reste pensee pour le format actuel.

## Roadmap technique

Objectif des prochaines releases : rendre le moteur generique pour gerer proprement plusieurs nombres de joueurs, jeux et absences.

Etapes proposees :

1. Recuperer les idees utiles de `urgence-11-joueurs` sans fusionner la branche telle quelle.
2. Introduire une configuration explicite du format de tournoi : taille des equipes, equipes par match, joueurs actifs par manche.
3. Modeliser les absences dans le coeur du domaine.
4. Adapter la generation des manches pour les nombres de joueurs non multiples de 4.
5. Adapter l'optimisation des matchs et la validation aux formats variables.
6. Rendre l'allocation des jeux independante des hypotheses 12 joueurs / 33 matchs.
7. Rendre l'export Excel entierement dimensionne par les donnees generees.
8. Renforcer les tests avec plusieurs configurations : 8, 11, 12, 16 joueurs et quotas varies.
9. Nettoyer les dependances non utilisees.
