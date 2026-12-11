# Changelog

## Non publié

- **Écran public dans une fenêtre** : « Ouvrir dans une fenêtre » lance Edge, Chrome ou Chromium en fenêtre sans onglets (Firefox : nouvelle fenêtre), sous Windows comme sous Linux. « Ouvrir dans un onglet » reste disponible.
- **Badminton, rotation continue** : chaque équipe proposée associe d'abord un gagnant et un perdant de leur dernier match (déjà le cas par manches), avant d'éviter les partenaires répétés.
- **Statistiques et bilan PDF**, pour tous les types de tournois : records et anecdotes, équilibre des matchs, scores (quand le jeu en a), et bilan PDF complet (podium, classement, départage, statistiques, historique des matchs). Nouvelle dépendance : fpdf2.

- **Plantage du PC** : au redémarrage, un bandeau propose de reprendre le dernier tournoi non terminé (tous les types). Les sauvegardes sont écrites de façon atomique : un arrêt brutal ne peut plus les abîmer. Les sauvegardes de poules et de tableau sont reprises depuis la liste locale.
- **Écran public, fin de tournoi** : classement final (ou podium), critères de départage, puis au badminton un GIF animé « Fin du tournoi ! Bravo à tous ! » qui occupe 75 % de la place restante sous le classement (autres jeux : « Bravo à tous ! » animé avec confettis). Plus de lignes vides sous les classements.
- Jeux insolites : génération du planning environ 33 % plus rapide, à résultats identiques.
- Bandeau de reprise, notice d'appel déplacée sous les terrains, critères de départage toujours visibles sur l'écran public.
- Badminton et jeux insolites : quand il reste trois joueurs et un terrain ou un atelier libre, choix entre les laisser au repos ou lancer un **2 contre 1** (joueur seul proposé à tour de rôle), en manches comme en rotation continue. Remplace la branche « urgence-11-joueurs ».
- Écran public réparé pour les tournois à équipes ; le « Tableau éliminatoire » ne masque plus le format « Élimination directe + consolante ».
- Rotation continue : durée moyenne d'un match mesurée et temps restant estimé pour chaque proposition de fin à égalité.
- Rotation continue : historique des matchs de chaque joueur (partenaires, adversaires, résultats).
- Écran public en lecture seule (`?vue=public`), mis à jour automatiquement : terrains en cours, prochains appelés, classement. Titre « nom du tournoi · date ».
- Écran public réservé au PC : l'application n'écoute plus que sur la machine (127.0.0.1), aucun téléphone ne peut s'y connecter.
- Nouveaux modes à équipes de 1 à 4 joueurs (tête-à-tête à quadrette) : **Mêlée** (équipes tirées à chaque partie, classement individuel), **Système suisse**, **Poules puis tableau final**, **Championnat** et **Élimination directe + consolante**. Jeux prédéfinis : pétanque, mölkky, palet breton, bibock, badminton, score libre ou gagnant seul. Équipes saisies ou tirées au sort, pauses (mêlée) et forfaits, annulation du dernier tirage, terrains attribués automatiquement, sauvegarde automatique, reprise, export Excel, configuration YAML.
- Jeux insolites : pauses et retours en cours de tournoi (manches restantes recalculées) et rotation continue par ateliers, avec la règle du jeu sur chaque atelier.
- Cartes de match en grille pour les modes par manches ; titre « Gestionnaire de tournois ».
- Génération plus rapide à résultats identiques : répartition des jeux ×2,5, optimiseur de matchs ×1,7.
- Dépendances bornées ; ortools, networkx et rich retirés (inutilisés). Testé avec Streamlit 1.68.
- Interface des poules déplacée dans `pool_ui.py`.
- Badminton : nouveau mode « rotation continue » : chaque terrain libéré reçoit aussitôt un match avec les joueurs qui attendent le plus (pauses, correction de résultat, export Excel).
- Rotation continue : indicateur d'équilibre des matchs joués et fin de tournoi « à égalité » sur un nombre de matchs choisi.
- Les fichiers YAML sont lus à la racine du dépôt (et non plus dans `src/`) ; restauration de `config_tournoi.yaml`.
- Les niveaux des joueurs sont conservés dans les sauvegardes JSON.
- Exécutable : les fichiers YAML posés à côté de l'exécutable apparaissent dans « Fichier de configuration ».
- Exécutable renommé `Tournoi` (`Tournoi.exe` sous Windows).
- Écran plus compact : terrains sur une seule ligne, file d'attente repliable, classement en deux colonnes au-delà de 12 joueurs.
- Le logiciel devient « Gestionnaire de tournois » : dossier de données `GestionTournois` (Windows) / `gestion-tournois` (Linux), l'ancien dossier est déplacé automatiquement ; nom par défaut « Tournoi ».

## v6.0

- Ajout d'un lanceur desktop avec port libre, navigateur, journal et verrou d'instance.
- Stockage persistant des sauvegardes, exports et configurations hors du bundle.
- Ajout du bundle PyInstaller one-folder Linux et de la recette Windows.
- Ajout du bouton de fermeture, des tests du lanceur et du test de fumée HTTP.
- Ajout d'un workflow manuel produisant les artefacts Linux et Windows.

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
