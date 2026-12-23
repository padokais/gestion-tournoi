# Changelog

## Non publié

## v2026.12.17 (17/12/2026)

Première version publique : code sur https://github.com/padokais/gestion-tournoi, exécutables Windows et Linux dans les Releases. Les configurations réelles (`config_tournoi*.yaml`, prénoms des joueurs) ne sont plus suivies par git. Exécutables de l'intégration continue conservés 3 jours.

- **Badminton, rotation continue, phase finale** : une fois l'égalité de matchs atteinte, trois choix : passer en phase finale (1 à 5 matchs, égalité parfaite), terminer le tournoi, ou repartir en mode classique jusqu'à une nouvelle égalité. En phase finale, chaque manche se lance d'un bloc quand tous les matchs sont terminés ; les joueurs sont groupés par 8 voisins au classement (1er + 8e contre 2e + 7e, 3e + 6e contre 4e + 5e). En simulation du 13/12 (17 matchs puis 5 de plus) : corrélation entre classement et vrai niveau 0,56 au lieu de 0,31, podium juste 1,2/3 au lieu de 0,9 (groupes de 4 : 0,53). La fin de la phase finale termine le tournoi d'office. L'écran public n'affiche plus le podium dès l'égalité, mais quand l'organisateur choisit « Terminer le tournoi ». Bouton renommé « Terminer la manche à égalité de matchs ».
- **Classement** : les pourcentages de départage s'affichent « 48.5 » au lieu de « 48.500000 ».

- **Badminton, rotation continue, niveau « Inconnu »** : un joueur sans niveau saisi part intermédiaire, puis son niveau s'ajuste selon ses victoires et défaites, en tenant compte du niveau de ses partenaires et adversaires (`level_estimate.py`). Les niveaux saisis ne bougent jamais : un tournoi où tout le monde a un niveau se déroule exactement comme avant. Bloc « Niveaux estimés » sur l'écran de rotation continue, tableau dans les statistiques et le bilan PDF ; `Nom;inconnu` accepté dans la liste et le YAML. Sur les 140 matchs du 13/12 en partant de « tous intermédiaires » : 24 niveaux sur 28 retrouvés. En simulation avec un tiers d'inconnus : 58-75 % de matchs vraiment équilibrés au lieu de 45-53 %, 73-97 % des inconnus retrouvés en fin de tournoi. Se baser sur le classement à la place des niveaux a été testé et écarté (44-52 % de matchs équilibrés seulement).

- **Badminton, rotation continue, ordre des règles** : 1. un gagnant avec un perdant ; 2. **niveaux égaux** (nouveau : même total de niveaux déclarés dans les deux équipes) ; 3. pas de retrouvailles avec ceux de son match précédent ; 4. mixage H/F ; 5. pas de partenaire répété ; 6. éviter ceux qu'on a déjà beaucoup croisés. Au 13/12, 99 matchs sur 140 avaient un écart, et un seul niveau d'écart faisait gagner l'équipe la mieux notée 83 % du temps. En simulation avec les joueurs du 13/12, de 16 à 40 joueurs et de 12 à 25 matchs par joueur : 89-98 % de matchs à niveaux égaux (contre 40-46 %), presque aucun match 2 hommes contre 2 femmes. Placer les partenaires avant les niveaux évitait un peu mieux les répétitions, mais tombait à 76-80 % de matchs équilibrés sur les longs tournois.
- **Badminton, genre des joueurs (H/F)** : choix à l'écran à côté du niveau, ou `Nom;niveau;H` dans la liste et le YAML. En rotation continue, les matchs se jouent de préférence mixte contre mixte, sinon à composition égale ; 2 hommes contre 2 femmes seulement en dernier recours (règle placée juste après le brassage). Au 13/12, 14 matchs FF contre HH, tous perdus par les femmes ; en simulation : 0 %, et 97-99 % des matchs à composition égale.
- **Badminton, rotation continue, brassage** (constaté au tournoi du 13/12 : 61 % des joueurs retrouvaient quelqu'un de leur match précédent, 21 % jouaient contre leur ex-partenaire) :
  - les joueurs qui sortent du même match ne sont plus regroupés, puis on évite ceux qu'on a déjà beaucoup croisés dans la journée ; les 4 joueurs sont choisis parmi les 10 premiers de la file (au lieu de 6) ;
  - un terrain libéré attend pour bien brasser : moins de 20 joueurs, la fin de tous les matchs ; à partir de 20, au moins 10 joueurs prêts. Bouton « Lancer quand même » ;
  - règle gagnant + perdant : un joueur qui n'a pas encore fini de match est neutre (seuls deux gagnants ou deux perdants ensemble sont évités) ;
  - en simulation (16 à 40 joueurs) : 1 à 3 % de retrouvailles d'un match à l'autre dès 20 joueurs, gagnant + perdant 99-100 %.
- **Bilan** : plus de records de durée (« Durée moyenne », « Match le plus long ») : l'application mesure le temps entre lancement et saisie, pas le temps de jeu. L'estimation de fin reste, et l'en-tête indique « ≈ X min par match, appel et saisie compris ».
- **Classement badminton** : « Difficulté du parcours » et « Force des partenaires » deviennent le taux de victoires moyen des adversaires et des partenaires, en % (au lieu de sommes qui grossissaient avec le nombre de matchs). Comparable entre joueurs, même avec moins de matchs ; au 13/12, seules 3 paires à égalité de victoires auraient échangé leur place.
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
