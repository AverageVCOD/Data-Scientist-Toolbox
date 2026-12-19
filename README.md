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
| `archive/` | Historique d'un ancien projet (jamais chargé par DST) |

## Limites actuelles
- Windows uniquement (Linux et macOS : pas encore).
- Le code R généré n'a pas encore été vérifié dans R sur tous les cas : relis-le et teste-le.
- Les textes pédagogiques sont provisoires.

## Auteur
Projet de **Lancelot MAILLEFERT**. La licence de réutilisation sera précisée prochainement.

## Changelog depuis le dernier commit
*(Cette section est remplacée à chaque livraison : elle ne décrit que ce qui a changé depuis le dernier commit.)*

- **Analyse de texte** : les doublons ne bloquent plus le mode GIGO pour cette page ; les messages de blocage sont corrigés (« il reste 2 lignes en double »).
- **Accueil** : jeux d'exemple toujours visibles, raison écrite sous les boutons grisés, chiffres du jeu après corrections, bandeau « Prêt à analyser » en vert.
- **Vérification** : le lien « Remplacer des valeurs » ouvre toujours la bonne colonne ; « Forcer en nombre » s'ouvre dans une fenêtre de confirmation (désactivable avec « Forcer les types » dans les Paramètres) ; explication des doublons créés par les regroupements.
- **Paramètres** : sections repliées avec une recherche ; les réglages techniques n'apparaissent qu'en mode avancé.
- **Mode simple** : les conditions de la régression et les précautions de lecture de la Bivariée sont repliées (« En savoir plus »).
- **Modèles** : un modèle jamais calculé ni renommé disparaît tout seul de la liste ; la multicolinéarité nomme les variables concernées.
- **Environnement** : bouton « Tout remettre à neuf » (recrée l'environnement Python de DST) ; la désinstallation d'un outil indique que des bibliothèques partagées peuvent rester.
- **Mise à jour** : « Ce qui a changé dans cette version » affiche cette liste dans l'application.
- **Code R** : taille d'effet (d de Cohen, η², r, ε²) et test de Fisher des variances ajoutés à la Bivariée.
- **Entiers** : plus de « 2012,0 » dans l'Import ni dans l'export CSV quand la colonne a des cases vides.
- **Tests** : nouveau dossier `tests/` (pytest). Pour les lancer : `pip install -r requirements-dev.txt` puis `python -m pytest tests`.
- **Documentation** : DECISIONS.md (T225 à T236) et ROADMAP.md (§7 : points à détailler).
