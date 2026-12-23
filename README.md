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
Les nouveautés sont publiées sur GitHub ; **« Ce qui a changé dans cette version » les résume dans DST**, au même endroit que le bouton de mise à jour.

- **En un clic** : **Accueil › Mon ordinateur › Mettre à jour DST**. Cela demande **git** (DST peut l'installer et le désinstaller pour toi).
- **À la main** : retélécharge le ZIP, dézippe-le, puis **recopie ton ancien dossier `espace`** dans le nouveau dossier pour garder tes projets.

## Ce que contient ce dossier
| Fichier ou dossier | Rôle |
|---|---|
| `lancer.bat` | Lance DST |
| `moteur/` | Le programme (Python) |
| `web/` | L'interface (ce que tu vois dans le navigateur) |
| `exemples/` | Deux jeux de données fictifs pour essayer (dinosaures et articles d'archéologues) |

Les fichiers de développement (`tests/`, `DECISIONS.md`, `ROADMAP.md`, `CONTEXTE_PROJET.md`) sont sur la page GitHub du projet mais pas dans le ZIP : voir la partie suivante.

## Vous voulez vous approprier DST ? Faites-vous plaisir
DST est écrit pour être lu et modifié : du Python simple côté serveur, des pages HTML et JavaScript sans framework ni étape de compilation côté interface. Tout reste en français.

**Récupérer tout le projet** (le ZIP est allégé) : `git clone https://github.com/AverageVCOD/Data-Scientist-Toolbox.git`, ou le bouton **Code** de la page GitHub, puis **Open with GitHub Desktop**.

**Ce qu'il faut installer** : Python 3.10 ou plus, git, et les outils de développement : `pip install -r requirements-dev.txt` (ajoute `pytest` et `httpx` à ce que DST utilise déjà). Un éditeur de code suffit (Visual Studio Code par exemple). Aucun autre outil.

**Lancer DST pendant que tu modifies** : `lancer.bat`, ou à la main depuis le dossier du projet :
`python -m uvicorn server:app --app-dir moteur --host 127.0.0.1 --port 8000 --reload`
puis ouvre http://127.0.0.1:8000. Avec `--reload`, une modification du Python relance le serveur ; une modification de `web/` se voit en rechargeant la page.

**Vérifier que rien n'est cassé** : `python -m pytest tests -q`. Les tests s'exécutent sur une copie de DST et n'abîment pas ton dossier `espace`.

**S'y retrouver**
| Où | Ce qu'on y trouve |
|---|---|
| `moteur/server.py` | Les routes de l'application (une par action de l'interface) |
| `moteur/*.py` | Un module par domaine : `univarie`, `bivarie`, `regression`, `serie`, `carte`, `texte`, `fusion`, `tableau`… |
| `moteur/exportr*.py` | La génération du code R : tout résultat ou réglage de l'interface doit s'y retrouver |
| `moteur/reglages.py` | Les limites et seuils réglables dans Paramètres |
| `web/layout.js` et `web/style.css` | Le menu, la mise en page et les composants partagés |
| `web/graphes.js` | Les graphiques : téléchargement, « Modifier le graphique », formes pour le daltonisme |
| `web/lexique.json`, `web/cours.json` | Le lexique et les cours intégrés |
| `DECISIONS.md` | Le journal daté, les règles du projet (S1, S2…) et les décisions (T…) : à lire avant de changer un comportement |
| `ROADMAP.md`, `CONTEXTE_PROJET.md` | Ce qui reste à faire, la vision et les principes |

**Les règles à garder en tête** (elles sont vérifiées par `tests/test_regles.py`) : lignes Python de 100 caractères au plus, texte lisible (12 px au moins), aucune donnée qui quitte l'ordinateur sans clic explicite, des messages d'erreur en français et jamais de chiffre inventé.

**Travailler proprement avec git** : `main` ne reçoit que des versions qui marchent, le travail courant va sur une branche `dev`, et un gros chantier risqué sur une branche `feature/…` fusionnée dans `dev` quand elle est finie.

**Garder des fichiers pour toi** : tout ce que tu ajoutes dans `.gitignore` reste sur ton ordinateur et n'est jamais envoyé sur GitHub (c'est ce que fait l'auteur pour ses propres outils).

## Limites actuelles
- Windows uniquement (Linux et macOS : pas encore).
- Le code R généré n'a pas encore été vérifié dans R sur tous les cas : relis-le et teste-le.
- Les textes pédagogiques sont provisoires.

## Auteur
Projet de **Lancelot MAILLEFERT**. La licence de réutilisation sera précisée prochainement.

## Changelog depuis le dernier push
### Lot du 22/12, 15 h 10
- **t-SNE** : changer « Colorer les lignes selon » recolorie la carte tout de suite, sans relancer.

### Lot du 22/12, corrections après review
- **Univariée** : la comparaison à une valeur suit le sens des barres ; la phrase du test ne dit plus « 3 est différente de 3 » ; une valeur absente ne déforme plus l'histogramme d'une variable entière.
- **Mode nuit** : étiquettes des graphiques lisibles.
- **Dates** : axes de la série temporelle et numéros d'axes de l'AFCM qui ne se chevauchent plus ; tableau des prévisions replié.
- **Recherche** : plus de titres de catégories vides dans le menu ; réglages mieux espacés et bien comptés.
- **Import** : plus de « 100 % de valeurs différentes » sur un projet déjà importé.

### Lot du 22/12, apparence
- **Page Développeur** : lisible en mode nuit ; incohérences au-dessus de l'arbre ; pense-bête réduit à ses cases, texte complet replié.
- **Analyse de texte** : graphiques lisibles en mode nuit, barres des mots visibles.
- **Largeur** : les pages occupent tout l'écran.

### Lot du 22/12, analyses
- **Univariée** : chaque graphique a son sens (horizontal ou vertical) ; test de Shapiro-Wilk aussi sur les variables entières, avec une mise en garde ; « Pourquoi ce test ? ».
- **Bivariée** : « Que peut-on en conclure ? », replié et aéré.
- **ACP** : case pour masquer les variables mal représentées dans le cercle.

### Lot du 22/12 : Accueil, Vérification, coordonnées
- Accueil et menu : les blocs Données et Exploitation sont rangés par catégories, comme Analyse.
- Accueil : chaque étiquette des trois blocs ouvre sa page ; un groupe ouvre la méthode signalée, sinon Corrélations, Régression linéaire, Régression logistique ou K-means.
- Vérification : une case « c'est normal » (valeurs manquantes, atypiques, colonnes proches, doublons) retire le signalement sans modifier les données ; décocher le rétablit.
- Vérification : chaque onglet de contrôle indique le nombre de points à voir, ou ✓ quand il n'y a rien.
- Vérification : le bouton « Valider tout » des valeurs atypiques est remplacé par cette case.
- Nouveau type « coordonnée » (latitude, longitude) : reconnu à l'import, proposé en premier par la Carte, écarté des analyses.

### Lot du 22/12 : vocabulaire
- Un seul mot par notion : « variable » pour une colonne du tableau, « modalité » pour une valeur d'une variable qualitative ; « colonne » ne reste que pour parler du fichier ou d'un tableau affiché.
