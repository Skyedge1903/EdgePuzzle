# EdgePuzzle · deux jeux

Le classement [top3.json](top3.json) référence les CSV dans [records](records).
Chaque grille doit satisfaire les 480 raccords, les bordures, les quatre coins
distincts et les cinq indices. La première occurrence d'une pièce vient de A.
La seconde vient de B. Le coût vaut 256 moins le nombre de pièces distinctes.
Zéro est accepté. Les ex æquo sont départagés par nom de fichier.

## Recherche locale

Compiler depuis la racine avec `cc -O3 -std=c11 engine/search.c -o solver`
(sous Windows, produire solver.exe). Python 3.12 sans dépendance supplémentaire.

- `python hunt.py --jobs 0` reconstruit le classement à partir des CSV.
- `python hunt.py --workers 32 --jobs 128 --nodes 500000000` lance les recherches indépendantes. Par défaut, un seul processus de calcul.
- `python hunt.py --focus --workers 32 --jobs 64 --nodes 300000000` repart du podium.
- `python cross.py` échange les régions compatibles entre paires de grilles.
- `python -m unittest discover -s tests` vérifie la récupération après interruption.

Chaque amélioration remontée par le moteur pouvant entrer dans le top 3
est vérifiée en Python puis écrite dans un fichier temporaire, synchronisée
sur disque et publiée par remplacement atomique avant la mise à jour de
l'index. Les anciens CSV restent disponibles. Les recherches en cours
ne sont pas restaurées au milieu d'un parcours.

## Reproduire les deux premiers B34

Le moteur lit les 256 codes sur son entrée standard dans l'ordre des lignes.
Un code vaut quatre fois le numéro de base diminué de un, plus la rotation.
Passer le fichier des pièces, la graine et le budget de 500 000 000 nœuds.
Le quatrième argument optionnel `stream` diffuse les améliorations.

Depuis la référence B61 (verify.BASELINE), la graine 2490656866 produit
b036_35368fddb1c7aa03.csv. En repartant de cette grille, les graines
3768089536 et 2066634830 ont donné deux B34 distincts. Ces résultats
sont des bornes supérieures obtenues par recherche locale.
