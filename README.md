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
| `tests/` | Les tests automatiques (pour ceux qui modifient DST) |
| `exemples/` | Deux jeux de données fictifs pour essayer (dinosaures et articles d'archéologues) |
| `DECISIONS.md` | Le journal daté des décisions et des modifications |
| `ROADMAP.md` | Ce qui est fait et ce qui est prévu |
| `CONTEXTE_PROJET.md` | La vision et les principes du projet |

## Limites actuelles
- Windows uniquement (Linux et macOS : pas encore).
- Le code R généré n'a pas encore été vérifié dans R sur tous les cas : relis-le et teste-le.
- Les textes pédagogiques sont provisoires.

## Auteur
Projet de **Lancelot MAILLEFERT**. La licence de réutilisation sera précisée prochainement.

## Changelog depuis le dernier push
*(Cette section s'accumule lot après lot et se vide après chaque push : elle décrit ce qui a changé depuis la dernière version envoyée sur GitHub.)*

### Lot du 21/12
- **Vérification et nettoyage** : le bouton cliqué affiche « En cours… » pendant l'opération ; un bouton grisé sans ce texte n'a rien à appliquer.
- **Dépôt** : les fichiers de développement (tests, DECISIONS, ROADMAP, CONTEXTE) ne sont plus dans le zip « Download ZIP » de GitHub.

### Lot du 20/12
- **Jeu d'exemple « Articles d'archéologues »** : 630 textes fictifs (au lieu de 170), qui couvrent plus de 600 spécimens de Dinosaures ; bouton « Astuce » pour les deux jeux, en style hachuré discret.
- **Import, ajouter un fichier** : DST propose d'empiler (mêmes colonnes), de joindre sur la colonne commune (USING) ou de joindre deux colonnes de noms différents (ON) ; jointure interne par défaut, externe en option ; aperçu du résultat et avertissements non bloquants. Le texte « Fichiers empilés » a un bouton « C'est compris ».
- **Import, nouvel onglet « Tableau »** : une ligne face à l'ensemble (les n° de ligne de la Vérification y renvoient) et un tableau type tableur (tri par clic, nombre de lignes en valeur ou en %, recherche, filtres, vides hachurés).
- **Vérification et nettoyage** : nouvel onglet « Fusionner deux colonnes » (taille_cm et taille_m) avec choix de la colonne qui prime et avertissements ; « Regrouper les écritures proches » au-dessus du tableau, et il rapproche aussi les fautes de frappe (Tyrannnosaurus) ; plus de double clic possible sur une étape (page et serveur).
- **Mon ordinateur** : « Utile pour… » ne se replie plus pendant un téléchargement ; titres de catégorie plus visibles ; le message « Il manque l'outil pandas » donne la vraie cause, et DST dit de le relancer après une installation.
- **Carte** : « Régions du monde » couvre 253 pays (fichier plus détaillé : supprime l'ancien puis retélécharge-le dans Mon ordinateur).
- **Types** : nominale affichée « facteur (factor) ».
- **Documentation** : DECISIONS.md (T299 à T310, retours reçus au §7), ROADMAP.md §11.
