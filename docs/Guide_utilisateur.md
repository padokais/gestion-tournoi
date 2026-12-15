# Guide utilisateur

## Lancer l'application sans Python

1. Télécharger l'archive correspondant à Linux ou Windows.
2. Décompresser toute l'archive dans un dossier accessible en écriture.
3. Double-cliquer sur `Tournoi` sous Linux ou
   `Tournoi.exe` sous Windows.
4. Attendre l'ouverture automatique du navigateur.

Une seule instance est autorisée : un second lancement ouvre l'instance déjà
active. Utilisez **Quitter l’application** dans la barre latérale ou fermez la
fenêtre console pour arrêter le serveur.

Les sauvegardes, exports, configuration et journaux sont conservés dans :

- Linux : `~/.local/share/gestion-tournois/` ;
- Windows : `%APPDATA%\GestionTournois\`.

Au premier lancement, l'ancien dossier (`tournoi-jeux-insolites` ou
`TournoiJeuxInsolites`) est déplacé automatiquement vers ce nouveau dossier.

En cas d'échec au démarrage, consulter `logs/application.log` dans ce dossier.
Le bundle Linux de cette version a été construit et testé sur Ubuntu 24.04
(glibc 2.39). Sa compatibilité avec une distribution Linux plus ancienne n'est
pas garantie ; reconstruire sur la plus ancienne distribution ciblée réduit
les exigences de glibc.

Ce guide s'adresse à l'organisateur du tournoi.

## Présentation

Le gestionnaire de tournois organise des tournois conviviaux : badminton, jeux insolites, pétanque, mölkky, palet breton, bibock ou tout autre jeu. Il suit le tournoi en direct (terrains, file d'attente, classement), le sauvegarde automatiquement et l'exporte dans Excel.

### Choisir un type de tournoi

| Type | Équipes | Pour quoi faire |
|---|---|---|
| Badminton | 2 contre 2, partenaires changeants | Tournoi convivial par manches ou en rotation continue |
| Jeux insolites | 2 contre 2, partenaires changeants | Ateliers de jeux, chacun fait tous les jeux |
| Tournoi par poules | Doublettes fixes | Poules puis phase finale (montée/descente) |
| Mêlée | 1 à 4 joueurs, tirées à chaque partie | Concours « à la mêlée » : on s'inscrit seul, classement individuel |
| Système suisse | 1 à 4 joueurs, fixes | Concours en 4 ou 5 parties : les équipes au même bilan se rencontrent |
| Poules puis tableau final | 1 à 4 joueurs, fixes | Poules en tous contre tous, puis tableau à élimination pour les premiers ; consolante pour les autres |
| Championnat | 1 à 4 joueurs, fixes | Tous contre tous, pour les petits effectifs |
| Élimination directe + consolante | 1 à 4 joueurs, fixes | Tableau à élimination ; les perdants du 1er tour jouent la consolante |

Le générateur de manches historique (2 contre 2 dans Excel) reste disponible :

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

## Badminton : rotation continue

En mode badminton, l'option « Organisation des matchs » propose deux formats :

- **Par manches** : tous les terrains démarrent ensemble ; la manche suivante est générée quand tous les résultats sont saisis.
- **Rotation continue** : dès qu'un match est saisi comme terminé, l'application propose un nouveau match pour ce terrain avec les joueurs qui attendent depuis le plus longtemps, sans attendre la fin des autres terrains (sauf pour bien brasser, voir ci-dessous).

Le niveau et le genre de chaque joueur se choisissent sous la liste des joueurs, ou s'écrivent directement dans la liste et le YAML : `David;confirmé;H`, `Emma;F` (niveau et genre facultatifs, dans n'importe quel ordre).

Un joueur dont on ne connaît pas le niveau reste sur « Inconnu » (ou `Paul;inconnu` dans la liste). En rotation continue, il part intermédiaire puis son niveau s'ajuste selon ses résultats, en tenant compte du niveau de ses partenaires et adversaires : gagner avec un débutant contre deux confirmés compte beaucoup, gagner avec un confirmé contre deux débutants presque rien. Les joueurs dont le niveau a été saisi servent de repères et ne bougent jamais, même après une mauvaise journée. Le bloc **Niveaux estimés**, sous la file d'attente, montre où en est chaque inconnu (↑ monté, ↓ descendu), et le bilan PDF les récapitule pour les noter la fois suivante. En simulation, avec un tiers d'inconnus, environ 3 sur 4 retrouvent leur vrai niveau en 12 matchs, plus de 9 sur 10 en 25 matchs.

En rotation continue :

- la file d'attente est triée par nombre de matchs joués, puis par temps d'attente ; les joueurs qui sortent du terrain passent en fin de file ;
- chaque équipe évite d'abord d'associer deux gagnants ou deux perdants de leur dernier match, comme en mode par manches ;
- les deux équipes ont ensuite, autant que possible, le même total de niveaux déclarés : au tournoi du 13/12, un seul niveau d'écart faisait gagner l'équipe la mieux notée 83 % du temps. Bien renseigner les niveaux compte donc beaucoup ; pour un joueur « Inconnu », c'est son niveau estimé qui compte ;
- les joueurs qui sortent du même match sont ensuite répartis sur des matchs différents, pour bien brasser ;
- si le genre des joueurs est renseigné (H/F), les matchs se jouent de préférence homme + femme contre homme + femme, sinon à composition égale (2 hommes contre 2 hommes, 2 femmes contre 2 femmes) ; 2 hommes contre 2 femmes n'est proposé qu'en dernier recours. Le tirage du 1er tour en tient compte aussi ;
- ensuite, la proposition évite de répéter les mêmes partenaires, les joueurs déjà beaucoup croisés dans la journée, et équilibre les équipes selon les niveaux déclarés et les résultats ;
- après « Match terminé », le match suivant démarre automatiquement sur ce terrain : il suffit d'appeler les joueurs affichés ;
- pour bien brasser, un terrain libéré peut attendre (« ⏳ En attente ») : avec moins de 20 joueurs, jusqu'à la fin de tous les matchs en cours ; à partir de 20 joueurs, jusqu'à ce qu'au moins 10 joueurs soient prêts. « Lancer quand même » passe outre ; sans aucun match en cours, le terrain repart toujours ;
- si un joueur appelé n'est pas là, « Annuler le match » libère le terrain ; « Changer » permet alors de remplacer un joueur ou d'obtenir une autre proposition avant « Lancer le match » ;
- les absences se gèrent en mettant un joueur en pause, puis en le retirant de la pause à son retour ;
- un résultat erroné se corrige dans « Corriger un résultat ».
- « Historique d'un joueur » liste ses matchs : partenaire, adversaires, terrain et résultat.

### Finir avec le même nombre de matchs pour tous

En rotation continue, l'équité se mesure au nombre de matchs joués (et non plus au nombre de repos). Un bandeau indique en permanence l'écart entre joueurs (« de 5 à 6 matchs ») et qui est en retard.

Pour terminer, ouvrez « Terminer la manche à égalité de matchs » : l'application propose les trois prochains nombres de matchs par joueur qui donnent une égalité parfaite, avec pour chacun le nombre de matchs restant à lancer. Dès que quelques matchs sont terminés, l'application mesure le temps moyen par match, appel et saisie compris (affiché en haut de l'écran), et indique sous chaque proposition le temps restant estimé (« Fin dans ≈ 45 min »). Cliquez sur celui qui convient au temps disponible (« Autre nombre » permet une valeur libre). L'application ne propose plus que les matchs nécessaires, laisse les autres terrains libres et annonce quand l'objectif est atteint.

Une fois l'égalité atteinte, trois choix s'affichent :

- **Passer en phase finale** (badminton) : 1 à 5 matchs de plus chacun, pour départager le classement. Seuls les nombres donnant une égalité parfaite sont proposés. Les joueurs sont rangés selon le classement du moment et groupés par 8 voisins : 1er + 8e contre 2e + 7e, 3e + 6e contre 4e + 5e, puis les 8 suivants, etc. (un reste de 4 joue 1er + 4e contre 2e + 3e). Chaque manche se lance d'un bloc quand tous les matchs sont terminés, puisque les groupes dépendent des derniers résultats ; ceux qui ont le moins joué passent en priorité, les autres se reposent. Les matchs comptent comme les autres, et la fin de la phase finale termine le tournoi d'office. Le bandeau indique la manche en cours (« manche 3/7 »), et l'écran public l'affiche aussi. En simulation du tournoi du 13/12, 5 matchs de phase finale rendent le classement nettement plus fidèle au niveau réel (corrélation 0,56 au lieu de 0,31 avec 5 matchs de rotation classique) : la rotation, qui associe un gagnant à un perdant, ramène chacun vers 50 % de victoires et départage mal ;
- **Terminer le tournoi** : le classement actuel devient le classement final, et l'écran public affiche le podium (« Reprendre le tournoi » annule) ;
- **Repartir en mode classique** : la rotation habituelle reprend, et l'on choisit plus tard une nouvelle égalité (par exemple 17 puis 21 matchs).

Un match occupe 4 places : si le total des matchs manquants n'est pas un multiple de 4 (par exemple à cause d'un joueur parti en cours de tournoi), 1 à 3 joueurs — le minimum possible — jouent un match de plus pour compléter le dernier match. L'application l'annonce à l'avance.

Dans le YAML :

```yaml
tournoi:
  mode: badminton
  terrains: 5
  rotation: continue
```

## Trois joueurs de trop : attendre ou 2 contre 1

Avec un nombre de joueurs comme 11, 15 ou 19, il reste trois joueurs quand tous les autres sont sur les terrains. Si un terrain (ou, aux jeux insolites, un atelier) est libre, l'application pose la question :

- **ils attendent** : il suffit de ne rien faire, les trois sont au repos comme d'habitude ;
- **2 contre 1** : choisissez qui joue seul (l'application propose celui qui l'a le moins souvent fait), puis « Lancer le 2 contre 1 ».

En mode par manches, l'encadré apparaît sous les matchs de la manche, et « Annuler le 2 contre 1 » reste possible tant que la manche n'est pas validée. En rotation continue, il apparaît sur le terrain libre. Le 2 contre 1 compte comme un match pour les trois joueurs (victoire ou défaite) ; pour la rotation des repos, ils restent « ceux qui sortaient » cette manche-là, et ce ne sont donc pas eux qui sortent la manche suivante.


Le menu « 📺 Écran public », en haut de l'écran du tournoi en cours, ouvre une page en lecture seule à afficher sur un vidéoprojecteur ou un second écran : matchs en cours par terrain, prochains appelés et classement complet. Elle se met à jour toute seule toutes les 10 secondes à partir de la dernière sauvegarde automatique et ne contient aucun bouton (pas même « Quitter »). Elle fonctionne pour le badminton et les jeux insolites (par manches ou en rotation continue), pour les tournois par poules et pour tous les formats à équipes (mêlée, suisse, championnat, poules puis tableau, élimination). Son titre est le nom du tournoi suivi de sa date.

« Ouvrir dans une fenêtre » ouvre l'écran public dans une fenêtre à part, à glisser sur le projecteur puis à passer en plein écran avec F11. Avec Edge (toujours présent sous Windows), Chrome ou Chromium, cette fenêtre n'a ni onglets ni barre d'adresse ; avec Firefox, c'est une fenêtre classique. « Ouvrir dans un onglet » reste disponible en secours.

À la fin du tournoi, l'écran public n'affiche plus que le classement final (ou le podium), suivi d'une animation « Fin du tournoi ! Bravo à tous ! » (au badminton) ou d'un grand « Bravo à tous ! » animé (autres jeux), dimensionnée pour tenir dans l'écran.

## En cas de plantage

Le tournoi est sauvegardé automatiquement après chaque match validé, chaque match lancé et chaque correction. Si le PC s'éteint, si l'application se ferme ou plante, relancez-la simplement : un bandeau « ⚡ Tournoi interrompu » propose **Reprendre ce tournoi**. Tout ce qui a été validé est retrouvé, matchs en cours compris. Le bandeau apparaît pour le dernier tournoi non terminé sauvegardé depuis moins de 8 heures, quel que soit son type. Au-delà, ou après « Ignorer », la sauvegarde reste disponible dans l'onglet « Reprendre un tournoi ».

Un arrêt brutal pendant l'enregistrement ne peut pas abîmer la sauvegarde : l'ancienne version n'est remplacée qu'une fois la nouvelle entièrement écrite.

L'application n'est accessible que depuis le PC qui la lance : aucun téléphone ni autre appareil du réseau ne peut l'ouvrir. Pour montrer l'écran public, utilisez un vidéoprojecteur ou un second écran branché sur ce PC.

## Jeux insolites : pauses et rotation continue

**Pauses en cours de tournoi (par manches).** Ouvrez « Absences, pauses, retours », cochez les joueurs absents puis « Recalculer les manches restantes ». Les manches déjà validées ne changent pas ; les suivantes sont recalculées sans eux (équipes, adversaires et jeux). Quand un joueur revient, retirez-le de la liste et recalculez.

**Rotation continue.** Choisissez « Rotation continue » dans « Organisation des matchs » : chaque jeu devient un atelier. Dès qu'un atelier se libère, l'application y envoie les joueurs qui attendent le plus, en priorité ceux qui ont le moins pratiqué ce jeu. Tout le reste fonctionne comme en badminton (pauses, corrections, fin à égalité).

## Pétanque, mölkky, palet, bibock : les tournois à équipes

Les modes **Mêlée**, **Système suisse**, **Poules puis tableau final**, **Championnat** et **Élimination directe + consolante** fonctionnent tous de la même façon.

1. Choisissez le **jeu** : il règle le score et la taille d'équipe proposée (pétanque en 13 points et triplettes, mölkky en 50, palet en 12, badminton en 21 avec 2 points d'écart). « Règles du score » permet d'ajuster (partie en 11, par exemple). « Autre jeu (gagnant seulement) » ne demande que l'équipe gagnante.
2. Choisissez le **nombre de joueurs par équipe** : tête-à-tête (1), doublette (2), triplette (3) ou quadrette (4).
3. Saisissez les **équipes**, une par ligne : `Les Pointeurs : Ana, Bob, Céline` (le nom est facultatif), ou bien collez la liste des joueurs et laissez l'application **tirer les équipes au sort** (« Nouveau tirage » pour recommencer). En mêlée, on saisit seulement les joueurs.
4. Indiquez le nombre de **terrains** et, selon le format, le nombre de parties (suisse, mêlée), le nombre de poules et de qualifiés par poule (poules), ou la consolante (élimination, poules).

Pendant le tournoi :

- chaque carte de terrain affiche les deux équipes ; saisissez les deux scores puis « Valider ». Un score impossible est refusé avec la règle du jeu ;
- s'il y a plus de matchs que de terrains, les suivants attendent et prennent le premier terrain libéré : l'application annonce qui appeler ;
- quand tous les résultats d'un tour sont saisis, cliquez sur « Lancer le tour suivant » (suisse), « Tirer les équipes de la partie suivante » (mêlée) ou « Lancer les matchs suivants » (élimination) ;
- « Résultats et corrections » liste tous les scores et permet d'en effacer un pour le ressaisir (en suisse et en élimination, seulement tant que le tour suivant n'est pas tiré) ;
- « Annuler le dernier tirage » supprime les matchs tout juste tirés tant qu'aucun de leurs scores n'est saisi : pratique pour corriger un résultat du tour précédent avant de relancer ;
- **absences** : en mêlée, « Absences, pauses, retours » met un joueur en pause pour les tirages suivants (retirez-le de la liste à son retour). Dans les autres formats, « Forfaits » retire une équipe : ses matchs restants sont donnés à l'adversaire sur le score de victoire (13-0 en pétanque) et elle n'est plus tirée ;
- le tournoi est **sauvegardé automatiquement** à chaque résultat ; « Reprendre un tournoi » le retrouve. « Exporter vers Excel » produit les matchs et le classement.

Classements :

- **Mêlée** : classement individuel (victoires, puis différence de points, puis points marqués) ; les repos sont répartis équitablement et affichés.
- **Système suisse** : victoires, puis Buchholz (somme des victoires des adversaires rencontrés), puis différence de points. Un exempt (nombre impair d'équipes) compte comme une victoire, jamais deux fois pour la même équipe.
- **Championnat** : victoires, puis différence de points, puis points marqués.
- **Élimination** : tableau par tour, puis rang selon le tour atteint (3-4 pour les demi-finalistes…). La consolante a son propre tableau.
- **Poules puis tableau final** : dans chaque poule, victoires, puis différence de points, puis confrontation directe, puis points marqués. Les équipes sont réparties en serpentin. Quand toutes les poules sont finies, « Lancer le tableau final » place les premiers de poule en tête de série (un premier ne rencontre pas un autre premier au premier tour) ; les non-qualifiés peuvent jouer la consolante. Une équipe ne joue jamais sur deux terrains à la fois.

Exemple de YAML (voir aussi `config_petanque_suisse_example.yaml` et `config_molkky_melee_example.yaml`) :

```yaml
tournoi:
  mode: suisse          # melee, suisse, championnat ou elimination
  nom: Concours de pétanque
  date: 2026-12-20
  terrains: 6
  jeu: petanque         # petanque, molkky, palet, bibock, badminton, libre, gagnant
  taille_equipe: 3
  parties: 4
equipes:
  - "Les Pointeurs : Alice, Bruno, Chloé"
  - "Carreau Club : David, Emma, Farid"
```

En mêlée, remplacez `equipes` par `joueurs` (un nom par ligne). Pour les poules : `mode: poules_tableau`, `poules: 4`, `qualifies_par_poule: 2`, `consolante: true`. Le bouton « Enregistrer cette configuration (YAML) » du formulaire produit ce fichier ; posez-le à côté de l'application pour le retrouver dans « Fichier de configuration ».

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

## Statistiques et bilan PDF

Sous le classement, le bloc **📊 Statistiques et bilan PDF** s'ouvre d'un clic, quel que soit le type de tournoi :

- **Records et anecdotes** : plus longue série de victoires, invaincus, duo le plus efficace, joueur aux partenaires les plus variés, match le plus serré et plus large victoire (quand on saisit des scores). Aucun record de durée : l'application ne connaît que le temps entre le lancement et la saisie, pas le temps de jeu. De quoi animer la remise des prix.
- **Équilibre des matchs** : nombre de matchs de chacun, partenaires et adversaires différents, et combien de fois au plus on a retrouvé le même partenaire ou le même adversaire.
- **Scores** (pétanque, mölkky, poules, tableau…) : points marqués, encaissés, différence et écart moyen.
- **Niveaux estimés** (badminton en rotation continue) : le niveau déduit des résultats pour chaque joueur laissé « Inconnu », à reporter dans la liste des joueurs la fois suivante.

Le bouton **📄 Télécharger le bilan PDF** produit un document à imprimer ou à envoyer aux joueurs : podium, classement complet, critères de départage, statistiques et historique de tous les matchs. Il fonctionne hors ligne, depuis l'exécutable.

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
