# Changelog

## v5.16

- Ajout d'une recette AppTest pour les parcours badminton et jeux insolites.
- Validation centralisée des exports Excel par rapport à l'état Python.
- Tests de sauvegarde/reprise JSON, absences, classement et ordre des jeux.
- Désactivation sûre de `streamlit-sortables` sur le backend HTML sans PyArrow.
- Ajout des catégories `ui`, `e2e`, `slow` et d'une CI Linux/Windows Python 3.12.

## v5.15.1

- Ajout d'un backend HTML responsive pour les classements sans import PyArrow.
- Détection sûre de PyArrow dans un sous-processus et conservation de
  `st.dataframe` sur les machines compatibles.
- Conservation de `numpy<2.4` et de `streamlit-sortables` dans les dépendances.
- Documentation de la compatibilité anciens processeurs et de la matrice de tests.

## v4.0.0

- Ajout du mode dynamique de tournoi.
- Reconstruction de l'état depuis un fichier Excel.
- Régénération des manches restantes.
- CLI unifiée avec `generate`, `resume`, `validate`, `continue` et `benchmark`.
- Documentation finale, licence MIT et fichiers d'exemple.

## v3.0.0

- Configuration externe via `config_tournoi.yaml`.
- Support des tournois 2 contre 2 de 8 à 28 joueurs.
- Gestion des repos pour les effectifs non multiples de 4.
- Nombre de manches configurable.
- Quotas de jeux calculés automatiquement selon l'ordre de priorité.

## v2.0.0

- Moteur de classement Excel plus complet.
- Ajout des critères de départage.
- Calcul de la difficulté du parcours.
- Calcul de la force des partenaires.
- Feuilles de statistiques et de règles.

## v1.0.0

- Génération initiale d'un tournoi 2 contre 2.
- Création du planning.
- Affectation des jeux.
- Export Excel de base.
- Premiers tests automatisés.
