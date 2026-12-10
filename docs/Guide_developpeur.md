# Guide développeur

Ce guide présente l'architecture du projet et les points d'extension principaux.

## Architecture générale

Le projet est organisé autour de trois flux :

1. Charger et valider la configuration.
2. Générer un tournoi 2 contre 2.
3. Exporter, relire ou continuer le tournoi via Excel.

## Construire l'application autonome

Le lanceur `launcher.py` crée les dossiers persistants, réserve un port libre,
empêche les doubles instances, lance Streamlit comme processus enfant et ouvre
le navigateur. En bundle, il force le backend HTML sans PyArrow. Le bouton de
fermeture dépose une demande dans le dossier utilisateur ; le lanceur arrête
alors proprement le serveur. Une fermeture brutale de la console peut toutefois
interrompre le processus avant son nettoyage normal.

Sous Linux :

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
./build_linux.sh
.venv/bin/python scripts/smoke_binary.py \
  dist/Tournoi/Tournoi
```

Sous Windows, créer le venv, installer `requirements-dev.txt`, puis exécuter
`build_windows.bat`. PyInstaller ne fait pas de compilation croisée : le bundle
Windows doit être produit et validé sous Windows. Le workflow manuel
`build-bundles.yml` construit et publie les deux dossiers comme artefacts.

Le bundle est volontairement au format one-folder. Les ressources sous
`sys._MEIPASS` restent en lecture seule ; `app_paths.py` redirige les états vers
`state`, les exports vers `output`, la configuration et les journaux dans le
dossier persistant de la plateforme. Le binaire Linux construit sur Ubuntu
24.04 dépend potentiellement de glibc 2.39 : pour viser une distribution plus
ancienne, construire sur cette distribution ou dans un conteneur compatible.

La CLI `tournament.py` sert de point d'entrée unique.

## Rôle des modules

- `tournament.py` : commandes `generate`, `resume`, `validate`, `continue`, `benchmark` ; `main.py` : génération complète depuis le YAML.
- `config.py` : chargement YAML, constantes de format, calcul des quotas de jeux.
- `validation_config.py` : validation des joueurs, jeux, manches, dates et absences.
- `models.py` : dataclasses `Player`, `Team`, `Match`, `Round`, `Tournament`. Une `Team` a un ou deux joueurs (un seul : joueur seul d'un 2 contre 1) ; parcourir `team.players()` / `team.ids()` plutôt que `player2`.
- `planning_generator.py` : génération des manches, des binômes et des repos.
- `match_optimizer.py` : optimisation des matchs pour limiter les répétitions d'adversaires.
- `game_allocator.py` : affectation des jeux selon les quotas.
- `validator.py` : contrôles du tournoi généré.
- `excel_export.py` : création du classeur Excel.
- `excel_import.py` : reconstruction d'un tournoi depuis Excel.
- `dynamic_tournament.py` : état du tournoi et régénération des manches restantes.
- `benchmark.py` : mesure de performance du moteur.
- `badminton_continuous.py` : rotation continue (badminton, et jeux insolites où chaque jeu est un atelier).
- `team_formats.py` : tournois à équipes de 1 à 4 joueurs (mêlée, suisse, poules puis tableau, championnat, élimination + consolante) : modèles, tirages, scores, classements, JSON, Excel, YAML. Sans dépendance à Streamlit.
- `team_formats_ui.py` : formulaire et écran de suivi de ces tournois.
- `pool_ui.py` : interface du mode poules (moteur dans `pool_*.py`).
- `continuous_ui.py` : écran de la rotation continue ; `ui_components.py` : cartes de match partagées.
- `public_view.py` : écran public en lecture seule (`?vue=public`) construit à partir de la dernière sauvegarde.
- `celebration.py` : fin de tournoi sur l’écran public, sous le classement final. Au badminton, GIF `src/assets/joueurs_epuises.gif` (embarqué dans l’exe via `tournoi.spec`), dimensionné sur 75 % de la hauteur restante (`ranking_table_height` dans `table_rendering.py`) ; autres jeux, « Bravo à tous ! » animé en HTML/SVG.
- `streamlit_app.py` : point d'entrée de l'interface ; `streamlit_config.py` : formulaire → configuration → tournoi.
- `base_workflow.py`, `badminton_workflow.py`, `unusual_games_workflow.py` : validation d'une manche, classement, export, pour les modes par manches.
- `badminton_rounds.py` : calcul du nombre de manches (durée, temps de jeu, repos par joueur) ; `badminton_ranking.py`, `unusual_games_ranking.py` : classements.
- `two_vs_one.py` : 2 contre 1 quand trois joueurs sont au repos et qu'un terrain ou atelier est libre (manches et rotation continue).
- `game_catalog.py` : catalogue des jeux insolites et de leurs règles.
- `state_persistence.py` : sauvegarde et reprise JSON de tous les modes (manches, équipes, poules, tableau). L'écriture est atomique (`write_json_atomically`) : un plantage pendant l'écriture laisse intacte la sauvegarde précédente. Au démarrage, `streamlit_app.py` propose de reprendre le dernier tournoi non terminé sauvegardé depuis moins de 8 h.
- `pool_models.py`, `pool_generator.py`, `pool_ranking.py`, `pool_workflow.py`, `pool_excel_export.py` : tournoi par poules en doublettes fixes.
- `knockout_models.py`, `knockout_generator.py`, `knockout_workflow.py`, `knockout_ui.py` : tableau éliminatoire seul.
- `tournament_report.py` : bilan commun à tous les types de tournois (matchs joués ramenés à des `PlayedMatch`, équilibre, scores, records) ; `report_ui.py` : bloc « Statistiques et bilan PDF » sous chaque classement ; `pdf_export.py` : bilan PDF avec fpdf2 et la police DejaVu Sans de `src/assets/fonts` (licence jointe).
- `html_export.py` : export HTML imprimable (poules, tableau) ; `table_rendering.py` : classement en tableau Streamlit ou HTML.
- `app_paths.py`, `launcher.py` : dossiers de données et lancement de l'exécutable ; `type_utils.py` : petits utilitaires.

## Fonctionnement du moteur

Le moteur génère des matchs 2 contre 2 ; seul l'organisateur peut ajouter un 2 contre 1 (`two_vs_one.py`).

Pour chaque manche :

- il crée le maximum de matchs possible ;
- il place les joueurs restants au repos ;
- il limite les répétitions de partenaires ;
- il optimise les adversaires ;
- il répartit les jeux selon les quotas calculés.

Le générateur de jeux insolites est testé de 8 à 28 joueurs.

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

### Backend des tableaux Streamlit

`table_rendering.py` isole le rendu des classements. En mode automatique, un
sous-processus tente uniquement `import pyarrow`. Un code de sortie non nul,
y compris un arrêt par `SIGILL`, sélectionne le rendu HTML. Le processus du
serveur n'importe donc jamais PyArrow sur ce chemin. Le HTML échappe les noms et
les valeurs avant d'activer `unsafe_allow_html`.

Ce choix évite de figer toutes les machines sur une vieille roue PyArrow : les
PC compatibles gardent le rendu `st.dataframe`, tandis que Linux et Windows
peuvent utiliser le repli. `TOURNOI_TABLE_BACKEND=html` rend les tests et le
diagnostic reproductibles.

Matrice de validation manuelle : dans un environnement virtuel neuf, tester
`python -c "import numpy"`, `python -c "import streamlit_app"`, le démarrage du
serveur, les deux modes, le classement, la génération, la sauvegarde JSON et
l'export Excel. Répéter avec `TOURNOI_TABLE_BACKEND=html`, puis avec le backend
automatique sur une machine moderne. Un test sur matériel/OS absent ne doit pas
être annoncé comme exécuté.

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
pytest -m "not slow"  # boucle de développement
pytest -m e2e         # recette fonctionnelle Streamlit et Excel
```

Les tests de `tests/e2e/` utilisent `streamlit.testing.v1.AppTest`. Ils isolent
les sauvegardes dans un répertoire temporaire et forcent le backend HTML pour
simuler l'ancien processeur sans importer PyArrow. Le comparateur
`assert_excel_matches_tournament` valide le classeur contre l'état Python et
signale le contexte métier (manche, terrain, joueur ou rubrique) en cas d'écart.

`streamlit-sortables` n'est pas construit en backend HTML, car les composants
Streamlit nécessitent PyArrow. Les boutons Monter/Descendre restent disponibles
et leur logique, leurs identifiants et leur propagation YAML/Excel sont testés.

## Ajouter une fonctionnalité

Avant d'ajouter une fonctionnalité :

1. Identifier si elle touche la configuration, le moteur, Excel ou la CLI.
2. Ajouter ou adapter les tests au plus près du comportement attendu.
3. Garder le moteur indépendant d'Excel quand c'est possible.
4. Préserver la compatibilité de `python tournament.py generate`.
5. Lancer toute la suite `pytest`.

Pour une fonctionnalité dynamique, privilégier `dynamic_tournament.py` afin de ne pas fragiliser le générateur complet existant.
