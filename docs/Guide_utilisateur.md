# Guide utilisateur

Ce guide s'adresse à l'organisateur du tournoi.

## Présentation

Tournoi de jeux insolites génère un tournoi 2 contre 2 prêt à utiliser dans Excel.

Le logiciel répartit les joueurs, les repos et les jeux, puis produit un classeur dans lequel il suffit de saisir les résultats. Si le tournoi change en cours de route, le logiciel peut relire le fichier Excel et recalculer les manches restantes.

## Installation

Depuis la racine du projet :

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration YAML

La configuration se fait dans `config_tournoi.yaml`.

```yaml
tournoi:
  nom: Tournoi jeux insolites
  date: 2026-07-04
  manches: auto

joueurs:
  - Joueur 1
  - Joueur 2
  - Joueur 3
  - Joueur 4
  - Joueur 5
  - Joueur 6
  - Joueur 7
  - Joueur 8

jeux:
  - Cornhole
  - Mölkky
  - Palet Breton
  - Bibock

contraintes:
  absences:
    - joueur: Joueur 1
      manches: [2]
```

## Modifier les joueurs

Ajoutez ou retirez des noms dans `joueurs`.

Le tournoi accepte de 8 à 28 joueurs. Les noms doivent être uniques et non vides.

## Modifier les jeux

Ajoutez les jeux dans `jeux`, du plus prioritaire au moins prioritaire.

Les quotas sont calculés automatiquement. Si certains jeux doivent apparaître plus souvent, placez-les plus haut dans la liste.

## Modifier le nombre de manches

Dans `tournoi.manches`, utilisez :

- `auto` pour laisser le logiciel choisir ;
- un entier positif pour fixer le nombre de manches.

Exemple :

```yaml
tournoi:
  manches: 8
```

## Générer un tournoi

```bash
python tournament.py generate
```

Le fichier Excel est créé dans `output/`.

## Comprendre le classeur Excel

Le classeur contient :

- `Paramètres` : configuration utilisée.
- `Tournoi` : feuille principale pour jouer et saisir les gagnants.
- `Classement` : classement automatique.
- `Calculs` : formules internes, masquées.
- `Statistiques` : statistiques internes, masquées.
- `Règles` : rappel du fonctionnement du tournoi et des jeux.

## Saisir les résultats

Dans la feuille `Tournoi`, renseignez uniquement la colonne `Équipe gagnante`.

Choisissez :

- `Equipe A`
- `Equipe B`

Le classement se met ensuite à jour dans Excel.

## Reprendre un tournoi avec continue

Si un imprévu arrive, saisissez les résultats des manches déjà jouées, puis lancez :

```bash
python tournament.py continue fichier.xlsx
```

Le nouveau fichier conserve les manches déjà jouées et recalcule les suivantes.

## Questions fréquentes

### Puis-je changer les joueurs après génération ?

Oui, mais il faut régénérer ou continuer le tournoi depuis le fichier Excel selon le contexte.

### Que faire si un joueur est absent ?

Déclarez son absence dans `contraintes.absences`, ou utilisez `continue` après avoir saisi les manches déjà jouées.

### Puis-je modifier les résultats directement dans Excel ?

Oui. La feuille `Tournoi` est prévue pour cela.

### Pourquoi certains joueurs sont au repos ?

Quand le nombre de joueurs ne permet pas de faire jouer tout le monde en 2 contre 2, le logiciel place automatiquement les joueurs restants au repos.

### Où trouver le classement ?

Dans la feuille `Classement`.
