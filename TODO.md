# TODO

## Où on en est
- Version en ligne : **v2026.12.17** (17/12/2026). Détail des changements dans `CHANGELOG.md`.
- Liens à donner : programme https://github.com/padokais/gestion-tournoi/releases/latest · code https://github.com/padokais/gestion-tournoi
- Dépôt public, `main` protégée : les autres proposent leurs changements par fork + pull request.
- L'historique a été réécrit le 17/12/2026 : un dossier cloné avant cette date ne doit **jamais** être fusionné avec GitHub ; mettre de côté `config_tournoi_*.yaml` et `state/`, supprimer le dossier, refaire `git clone`.

## Sortir une nouvelle version
1. Noter les changements sous « Non publié » dans `CHANGELOG.md`, puis renommer la section avec la version.
2. Actions → « Construire les exécutables » → Run workflow (les fichiers produits expirent au bout de 3 jours).
3. Créer une Release avec `Tournoi-Windows.zip` et `Tournoi-Linux.tar.gz` (conservée sans limite de durée).

## À décider
- Joueurs qui se croisent trop : au 13/12, 29 paires de joueurs se sont retrouvées 5 fois ou plus sur le même match ; avec les règles actuelles, environ 17 en simulation, surtout des confirmés hommes avec des débutantes (effet de « niveaux égaux » + mixage H/F). Piste : tester la règle « éviter ceux déjà croisés » plus haut, ou un plafond à 4 croisements, en mesurant ce qu'on perd en équilibre.

## Idées en attente
- King of the Court (le gagnant reste sur le terrain) : nouveau mode, pas prioritaire.
- Arbitre tournant : pas d'intérêt pour l'instant.
