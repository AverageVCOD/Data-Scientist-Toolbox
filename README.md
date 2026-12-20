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

## Changelog depuis le dernier commit
*(Cette section est remplacée à chaque livraison : elle ne décrit que ce qui a changé depuis le dernier commit.)*

**V1 (accès anticipé)**
- **Nouveau jeu d'exemple « Articles d'archéologues »** (630 textes fictifs liés aux dinosaures par `id_fossile`) : analyse de texte, jointures. Il remplace « Avis de lecteurs ».
- **Message « Il manque l'outil pandas » corrigé** : il s'affichait aussi quand pandas était installé mais ne se chargeait pas (conflit avec le préchauffage ou avec numpy). Le message donne maintenant la vraie cause, et un nouvel essai est fait avant d'abandonner.
- **Texte** : fenêtre du vocabulaire glissant à 50 mots avec un avertissement sur les textes courts ; nouvelle mesure MTLD ; une seule taille de téléchargement par langue.
- **Bivariée** : « Ce que tu peux écrire » (phrase de conclusion à copier), intervalles de confiance des tailles d'effet et analyse de sensibilité (mode avancé).
- **Import** : fichiers SPSS (.sav), Stata (.dta) et Parquet.
- **Multivarié** : le t-SNE démarre sans variable cochée ; changer la couleur ne recalcule ni le t-SNE, ni l'ACP, ni l'AFCM.
- **Mode GIGO** : le refus s'affiche sous le bouton cliqué ; le bandeau « Pas encore prêt » dit quelles analyses sont bloquées.
- **Mode simple** : les longs tableaux sont repliés ; les éléments pas encore construits ne s'affichent plus sur l'Accueil.
- **Carte** : points plus transparents, avec une note. **Interface** : bouton « Aa » pour la taille du texte.
- **Mise à jour** : après une mise à jour, DST dit de le relancer et montre la nouvelle version.
- **Sécurité et qualité** : caches de texte en JSON (plus de pickle) ; erreurs de validation en français ; versions des paquets bornées ; `tests/test_regles.py` vérifie les règles du projet ; code mort retiré.
- **Code R** (depuis le dernier commit) : note RStudio ou Rscript avec choix d'un miroir ; Holt-Winters avec `HoltWinters()` ; `tests/verifier_code_r.py` plus sûr.
- **Documentation** : DECISIONS.md (T277 à T300, retours reçus au §7), CONTEXTE_PROJET.md réécrit en tête (version 2.0), ROADMAP.md §11.
