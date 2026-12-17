# Gestionnaire de tournois

Gestionnaire de tournois conviviaux : badminton, jeux insolites, pétanque, mölkky, palet breton, bibock… avec suivi en direct, sauvegarde automatique et export Excel.

Le logiciel crée automatiquement un tournoi équilibré, gère les repos, répartit les jeux, calcule le classement et peut reprendre un tournoi déjà commencé depuis le fichier Excel.

## Fonctionnalités

- **Badminton et jeux insolites** en doublettes tournantes, par manches ou en rotation continue (chaque terrain ou atelier enchaîne dès qu'il se libère) : repos équilibrés, partenaires et adversaires variés, jeux répartis, fin « tous au même nombre de matchs », 2 contre 1 quand il reste trois joueurs.
- **Tournois à équipes de 1 à 4 joueurs** : mêlée, système suisse, poules puis tableau final, championnat, élimination directe + consolante ; scores selon le jeu (pétanque, mölkky, palet, bibock, badminton, libre).
- **Tournoi par poules** en doublettes fixes et **tableau éliminatoire** seul.
- Pauses, absences, forfaits et corrections en cours de tournoi.
- Écran public en lecture seule pour un vidéoprojecteur.
- Sauvegarde automatique et reprise, export Excel, configuration YAML.
- Fonctionne sans Internet ; exécutable Windows et Linux sans Python.

## Installation

### Application prête à l'emploi

Téléchargez l'archive Linux ou Windows depuis les artefacts GitHub Actions
(Actions → « Construire les exécutables » → Run workflow, ou pousser une
étiquette `v…`),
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
./lancer_tournoi.sh            # ou : python -m streamlit run src/streamlit_app.py
```

Pour développer : `pip install -r requirements-dev.txt` (tests et PyInstaller).

### Compatibilité des anciens processeurs

L'interface choisit automatiquement son rendu de classement. Elle conserve le
tableau interactif Streamlit quand PyArrow peut être importé et utilise sinon un
tableau HTML responsive, sans charger PyArrow dans le processus principal. Le
test d'import est isolé dans un sous-processus afin qu'une instruction CPU non
prise en charge ne fasse pas tomber l'application.

Le choix peut être forcé pour diagnostiquer ou tester une installation :

```bash
TOURNOI_TABLE_BACKEND=html streamlit run src/streamlit_app.py
TOURNOI_TABLE_BACKEND=dataframe streamlit run src/streamlit_app.py
```

Sous Windows (PowerShell), utiliser
`$env:TOURNOI_TABLE_BACKEND = "html"`. Le mode `html` est recommandé sur un
processeur sans SSE4.2. La borne `numpy<2.4` est intentionnelle.

Sur un processeur sans AVX2 (SSE4a ou antérieur), PyArrow — dépendance
transitive de Streamlit — génère une instruction illégale dès l'import et
fait planter les workers de test. Il faut le désinstaller après chaque
`pip install` :

```bash
pip uninstall pyarrow -y
```

## Configuration

Chaque tournoi peut être décrit dans un fichier YAML placé à côté du projet (ou
de l'exécutable) et choisi au démarrage. Des exemples commentés sont fournis :
`config_badminton_example.yaml`, `config_jeux_insolites_example.yaml`,
`config_poules_40j_example.yaml`, `config_petanque_suisse_example.yaml`,
`config_molkky_melee_example.yaml`. Le détail des clés est dans le
[guide utilisateur](docs/Guide_utilisateur.md#configuration-yaml).

## Ligne de commande (jeux insolites par manches)

```bash
python src/tournament.py generate               # planning complet + Excel dans output/
python src/tournament.py resume fichier.xlsx    # état d'un tournoi commencé
python src/tournament.py validate fichier.xlsx  # contrôle des manches
python src/tournament.py continue fichier.xlsx  # recalcule les manches restantes
python src/tournament.py benchmark
```

## Documentation

- [Guide utilisateur](docs/Guide_utilisateur.md)
- [Guide développeur](docs/Guide_developpeur.md) (architecture et modules)
- [Changelog](CHANGELOG.md)

## Tests

```bash
pytest
pytest -m "not slow"
pytest -m e2e
```

Les scénarios `e2e` pilotent réellement l'interface avec `AppTest` de Streamlit :
configuration, résultats, classement, écran public, sauvegarde/reprise et export
Excel, pour chaque mode. La CI les exécute sous Linux et Windows avec Python 3.12.

## Licence

MIT. Voir `LICENSE`.
