# Gestionnaire de tournois

Gestionnaire de tournois conviviaux : badminton, jeux insolites, pétanque, mölkky, palet breton, bibock… avec suivi en direct, sauvegarde automatique et export Excel.

Le logiciel crée automatiquement un tournoi équilibré, gère les repos, répartit les jeux, calcule le classement et peut reprendre un tournoi déjà commencé depuis le fichier Excel.

## Fonctionnalités

- Types de tournoi : badminton et jeux insolites (par manches ou en rotation continue), poules, mêlée, système suisse, poules puis tableau final, championnat, élimination directe + consolante.
- Équipes de 1 à 4 joueurs pour les tournois à équipes ; scores selon le jeu (pétanque, mölkky, palet…).
- Tournoi 2 contre 2.
- De 8 à 28 joueurs.
- Nombre de manches automatique ou configurable.
- Jeux configurables dans l'ordre de priorité.
- Répartition automatique des jeux.
- Gestion équilibrée des repos.
- Classement automatique dans Excel.
- Export Excel prêt pour le jour du tournoi.
- Reprise d'un tournoi en cours depuis Excel.
- CLI unifiée avec génération, reprise, validation et benchmark.
- Près de 400 tests automatisés (moteurs, interface, exports, exécutable).

## Installation

### Application prête à l'emploi

Téléchargez l'archive Linux ou Windows depuis les artefacts GitHub Actions,
décompressez-la entièrement, puis double-cliquez sur `Tournoi`
(`Tournoi.exe` sous Windows). Python n'est pas nécessaire. Le
navigateur s'ouvre automatiquement ; le bouton **Quitter l’application** ferme
le serveur.

Les données restent dans `~/.local/share/gestion-tournois/` sous Linux et
`%APPDATA%\GestionTournois\` sous Windows. Le journal de diagnostic se
trouve dans le sous-dossier `logs`.

### Installation depuis les sources

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Compatibilité des anciens processeurs

L'interface choisit automatiquement son rendu de classement. Elle conserve le
tableau interactif Streamlit quand PyArrow peut être importé et utilise sinon un
tableau HTML responsive, sans charger PyArrow dans le processus principal. Le
test d'import est isolé dans un sous-processus afin qu'une instruction CPU non
prise en charge ne fasse pas tomber l'application.

Le choix peut être forcé pour diagnostiquer ou tester une installation :

```bash
TOURNOI_TABLE_BACKEND=html streamlit run streamlit_app.py
TOURNOI_TABLE_BACKEND=dataframe streamlit run streamlit_app.py
```

Sous Windows (PowerShell), utiliser
`$env:TOURNOI_TABLE_BACKEND = "html"`. Le mode `html` est recommandé sur un
processeur sans SSE4.2. La borne `numpy<2.4` est intentionnelle.

## Configuration

La configuration se fait dans `config_tournoi.yaml`.

```yaml
tournoi:
  nom: Tournoi jeux insolites
  date: 2026-07-04
  manches: auto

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

contraintes:
  absences:
    - joueur: Alice
      manches: [2, 3]
```

`tournoi` définit le nom, la date et le nombre de manches. `manches` peut valoir `auto` ou un entier positif.

`joueurs` contient les participants. Le projet accepte de 8 à 28 joueurs.

`jeux` contient les jeux du plus prioritaire au moins prioritaire. Les quotas sont calculés automatiquement : si le total des matchs ne se divise pas parfaitement, les premiers jeux reçoivent un match supplémentaire.

`contraintes.absences` est optionnel et permet d'indiquer qu'un joueur ne peut pas jouer certaines manches.

## Utilisation

Générer un tournoi et son fichier Excel :

```bash
python tournament.py generate
```

Reprendre l'état d'un tournoi déjà commencé :

```bash
python tournament.py resume fichier.xlsx
```

Valider un fichier Excel :

```bash
python tournament.py validate fichier.xlsx
```

Continuer un tournoi commencé en conservant les manches jouées et en recalculant les suivantes :

```bash
python tournament.py continue fichier.xlsx
```

Lancer le benchmark :

```bash
python tournament.py benchmark
```

Le fichier Excel est généré dans `output/`. Son nom contient le nom du tournoi, le nombre de joueurs et la date.

## Documentation

- [Guide utilisateur](docs/Guide_utilisateur.md)
- [Guide développeur](docs/Guide_developpeur.md)
- [Changelog](CHANGELOG.md)

## Captures d'écran

Les captures seront ajoutées ici :

- `docs/images/parametres.png`
- `docs/images/tournoi.png`
- `docs/images/classement.png`

## Déroulement Type

1. Modifier `config_tournoi.yaml`.
2. Générer le tournoi avec `python tournament.py generate`.
3. Jouer les manches.
4. Saisir les résultats dans la feuille `Tournoi`.
5. En cas d'imprévu, lancer `python tournament.py continue fichier.xlsx`.

## Structure Du Projet

- `tournament.py` : interface en ligne de commande.
- `config.py` : chargement de la configuration et calculs de format.
- `validation_config.py` : validation de la configuration.
- `models.py` : objets métier du tournoi.
- `planning_generator.py` : génération des manches, binômes et repos.
- `match_optimizer.py` : optimisation des adversaires.
- `game_allocator.py` : répartition des jeux.
- `dynamic_tournament.py` : état du tournoi et régénération des manches restantes.
- `excel_export.py` : génération du classeur Excel.
- `excel_import.py` : reconstruction de l'état depuis Excel.
- `validator.py` : validation du tournoi généré.
- `benchmark.py` : mesure des performances.
- `tests/` : tests automatisés.

## Tests

```bash
pytest
pytest -m "not slow"
pytest -m e2e
```

Les scénarios `e2e` pilotent réellement l'interface avec `AppTest` de Streamlit :
configuration, résultats, classement HTML sans PyArrow, sauvegarde/reprise JSON
et export Excel. La CI les exécute sous Linux et Windows avec Python 3.12.

## Licence

MIT. Voir `LICENSE`.
