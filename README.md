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

- **t-SNE** : nouvelle page dans Analyse › Multivariée : une carte en 2 dimensions des lignes qui se ressemblent (limite de 4000 lignes, réglable dans Paramètres), avec son code R.
- **Dyschromatopsie** : plus de formes sur les graphiques où chaque élément porte déjà son nom (boîtes à moustaches, barres rangées…).
- **Série temporelle** : les repères (ligne zéro, zone d'incertitude, séparation passé/prévision, seuils) se masquent comme sur les autres graphiques.
- **Carte** : une palette choisie ne recolore plus les contours du fond.
- **Tests** : tests statiques des pages web, tests du t-SNE ; script `tests/verifier_code_r.py` pour faire exécuter le code R généré par R (hors pytest).
- **Désinstallation** : retirer un outil retire aussi les bibliothèques qu'il avait fait venir, sauf celles dont un autre outil a besoin (aucun orphelin).
- **Analyse de texte** : 21 langues dans la liste (analyse réduite hors français et anglais) ; la lecture annotée affiche des étiquettes en français (lieu, divers, organisation…) au lieu des codes du modèle.
- **Mon ordinateur** : pastille de couleur devant chaque catégorie, barre d'espace sous pip.
- **Graphiques** : « Afficher » permet de masquer des repères (moyenne, médiane, droite de référence, ligne 0, seuil, coupure…) ; les formes de la dyschromatopsie ne s'appliquent que là où elles aident.
- **Code R** : la carte reprend le relief et les niveaux de détail téléchargés ; les groupes de la classification ont leurs formes ; les droites de référence masquées ne sont pas dessinées. Ce code R n'a jamais été exécuté dans R.
- **Carte** : correction de l'erreur « dispo is not a function » après l'installation des départements.
- **Paramètres** : les rubriques sont de vrais onglets comme sur l'Accueil (Affichage, Données, Analyses, Export, Limites et seuils) ; la recherche parcourt tous les onglets. Le réglage des formes se trouve dans la carte « Graphiques » de l'onglet Affichage.
- **Dyschromatopsie (daltonisme…)** : jusqu'à 16 couleurs distinguables (formes pleines, puis creuses à partir de la 9e) ; au-delà, la case est grisée avec la raison.
- **Mon ordinateur** : les outils sont rangés par catégories dépliables (Nécessaire, Lecture de fichiers, Modèles, Analyse de texte, Carte, Export) ; une barre colorée, façon GitHub, montre l'espace pris par DST (outils, projets, ressources de la carte).
- **Analyse de texte** : la langue se choisit dans une liste ; rien ne s'installe au choix de la langue, c'est le clic sur « Analyser » qui propose d'installer le modèle manquant (avec sa taille). Les modèles de langue sont regroupés sous spaCy, dans Mon ordinateur.
- **Carte** : en option, un relief (Natural Earth) et des niveaux de détail (régions du monde, départements de France), open source, à télécharger une seule fois depuis Mon ordinateur ; la carte y renvoie quand une ressource manque. Ils ne sont pas encore repris dans le code R. Le bouton « Tout voir » devient « Recadrer ».
- **Nouvel outil facultatif** : Pillow (catégorie Carte), pour préparer l'image de relief.
- **Tests** : `test_ressources.py` (préparation des fichiers téléchargés avec un serveur local ; liste des ressources, catégories, espace disque). Les vrais téléchargements depuis internet n'ont pas pu être testés.
- **Documentation** : DECISIONS.md (T255 à T275), ROADMAP.md (§9), nouveau terme « dyschromatopsie » dans le lexique et le cours, tableau du contenu de Comprendre DST mis à jour.
