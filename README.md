# Data Science Toolbox (DST)

Un outil d'analyse de données **en français**, qui tourne **entièrement sur ton ordinateur** (rien n'est envoyé sur internet), pour **Windows**. Il guide pas à pas : importer un fichier, le vérifier et le nettoyer, l'analyser, construire des modèles, puis récupérer le **code R** correspondant.

> **Accès anticipé (V1).** DST est en cours de construction. Les cours et le lexique intégrés sont des textes provisoires, marqués « TEMPORAIRE - GÉNÉRÉ PAR CLAUDE ». Dis-nous ce qui te gêne : c'est le but.

## Démarrer en 3 minutes (sans connaître GitHub ni git)

1. **Télécharge DST** : sur la page GitHub du projet, clique sur le bouton vert **Code**, puis sur **Download ZIP**.
2. **Dézippe** le fichier (clic droit › *Extraire tout…*) dans un dossier de ton choix, par exemple `Documents`. Évite les dossiers synchronisés (OneDrive) et les chemins très longs.
3. **Double-clique sur `lancer.bat`**. La première fois, DST se prépare tout seul (une minute, connexion internet nécessaire), puis s'ouvre dans ton navigateur.

Windows peut afficher « Windows a protégé votre ordinateur » : clique sur *Informations complémentaires* puis *Exécuter quand même* (le fichier vient d'internet et n'est pas signé).

### Et si Python n'est pas installé ?
`lancer.bat` le détecte et te propose de l'installer (version 3.10 ou plus, via `winget`, présent sur Windows 10/11). Il suffit de répondre **O**, puis de double-cliquer de nouveau sur `lancer.bat` quand c'est fini. Sans `winget`, le message te donne l'adresse pour le télécharger (coche bien « Add python.exe to PATH »).

### Et R ?
R n'est **pas obligatoire** : DST fonctionne sans. Il sert uniquement à exécuter le code R que DST te génère. Tu peux l'installer (et le désinstaller) depuis **Accueil › Mon ordinateur**.

## Où sont mes données ?
Tes projets sont dans le dossier **`espace`**, à côté de `lancer.bat`. Ton fichier d'origine n'est jamais modifié : DST travaille sur une copie corrigée par une liste d'étapes que tu peux annuler.

- Tout remettre à zéro : ferme DST puis supprime le dossier `espace`.
- Supprimer DST complètement : supprime son dossier (et, si tu l'as installé, désinstalle R ou git depuis **Accueil › Mon ordinateur**).

## Mettre à jour DST
Les nouveautés sont publiées sur GitHub ; **chaque modification y est inscrite et datée dans le fichier [`DECISIONS.md`](DECISIONS.md)**.

- **En un clic** : **Accueil › Mon ordinateur › Mettre à jour DST**. Cela demande **git** (DST peut l'installer et le désinstaller pour toi).
- **À la main** : retélécharge le ZIP, dézippe-le, puis **recopie ton ancien dossier `espace`** dans le nouveau dossier pour garder tes projets.

## Ce que contient ce dossier
| Fichier ou dossier | Rôle |
|---|---|
| `lancer.bat` | Lance DST |
| `moteur/` | Le programme (Python) |
| `web/` | L'interface (ce que tu vois dans le navigateur) |
| `tests/` | Les tests automatiques (pour ceux qui modifient DST) |
| `exemples/` | Deux jeux de données fictifs pour essayer |
| `DECISIONS.md` | Le journal daté des décisions et des modifications |
| `ROADMAP.md` | Ce qui est fait et ce qui est prévu |
| `CONTEXTE_PROJET.md` | La vision et les principes du projet |

## Limites actuelles
- Windows uniquement (Linux et macOS : pas encore).
- Le code R généré n'a pas encore été vérifié dans R sur tous les cas : relis-le et teste-le.
- Les textes pédagogiques sont provisoires.

## Auteur
Projet de **Lancelot MAILLEFERT**. La licence de réutilisation sera précisée prochainement.

## Changelog depuis le dernier commit
*(Cette section est remplacée à chaque livraison : elle ne décrit que ce qui a changé depuis le dernier commit.)*

- **Nouvelle page « Carte »** (menu Analyse › Analyses spécialisées) : tes lignes en points sur une carte du monde, à partir d'une colonne de latitude et d'une colonne de longitude. Couleur et taille selon une variable, zoom (molette, glisser, + / −), cadrage sur tes points, le monde, un continent ou un pays, infobulle, légende, échelle en km, téléchargement SVG/PNG, « Modifier le graphique » et ajout au code R.
- **Carte : pays et continent calculés** d'après les coordonnées (contours Natural Earth embarqués) : même si ton jeu n'a pas ces colonnes, les points peuvent être colorés par pays ou par continent.
- **Carte : limites** (écrites dans la page) : seulement deux colonnes de nombres (pas de GeoJSON ni de Shapefile), seulement des points, fond limité aux contours des pays, projection simple. Rien ne sort de l'ordinateur (`web/carte-monde*.json`, licence dans `web/carte-LICENCE.txt`).
- **Carte : navigation** limitée au monde (on ne peut plus s'en éloigner), hauteur de la carte adaptée à la région affichée, plus de bandes horizontales (Russie, Fidji).
- **Fix** : DST ne démarrait pas sous Python 3.11 (« f-string expression part cannot include a backslash », dans `exportr_carte.py`) ; un test vérifie désormais la compatibilité.
- **Paramètres** : deux nouvelles limites (points affichés sur la carte, couleurs distinctes).
- **Tests** : 14 nouveaux tests (`test_carte.py`, `test_syntaxe.py`) ; le jeu d'exemple est rouvert pour chaque fichier de tests.
- **Documentation** : DECISIONS.md (T237 à T247), ROADMAP.md (§8) ; la ligne `archive/` n'apparaît plus dans le tableau du contenu.
