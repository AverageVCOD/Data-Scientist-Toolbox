# Plan de réalisation — Data Science Toolbox (DST)
*Version 7 — 14/12/2026. Le périmètre et les versions viennent de `CONTEXTE_PROJET.md` (document de référence). Ce plan ne propose que l'**ordre** de construction de la V1 ; il est à valider (DECISIONS Q7). Les règles de DECISIONS §1 s'appliquent à chaque étape (un morceau à la fois, validation entre chaque).*

## 1. Principes
- **Ergonomie d'abord** (CONTEXTE §2.5) : une étape n'existe dans l'interface que lorsqu'elle est construite (S22).
- **Local, Windows, individuel** (CONTEXTE §13) : aucun serveur distant.
- **Reproductibilité dès la conception** (CONTEXTE §2.2, §2.7) : chaque action est enregistrée comme une étape d'un pipeline déclaratif, ce qui permettra de générer du code R et Python (DECISIONS H8).

```json
{"version": 1, "steps": [
  {"op": "load",     "file": "logements.csv", "sep": ";"},
  {"op": "retype",   "col": "client_id", "to": "categorical"},
  {"op": "target",   "col": "prix", "task": "regression"},
  {"op": "model",    "kind": "ridge", "params": {"alpha": 1.0}},
  {"op": "evaluate", "metrics": ["r2", "rmse", "mae"]}
]}
```

## 2. Ce qui existe déjà
**Actif (livré)** : Import, MLP de classification, Architectures (voir §3), serveur local, accueil, menu de gauche en trois blocs (Données, Analyse, Exploitation, éléments à venir grisés), « Mon ordinateur » (état de la machine, installation des outils en un clic, détection et installation de R), suivi des tâches en arrière-plan, lanceur Windows, DA orange/blanc.

**Archivé** (`archive/ancien-detecteur/`, CONTEXTE §15.6) : l'ancien moteur et les anciennes pages de Veria, qui ont servi de modèle aux nouveaux modules mais ne sont plus utilisés.

## 3. Étapes de la V1 (ordre validé le 13/12 : Import, puis classification, puis architectures)
Il n'y a pas de pipeline imposé à l'utilisateur (DECISIONS T17) ; ce plan ne fixe que **l'ordre de construction**. Chaque élément construit devient cliquable dans le menu.

**0. Socle local** — *livré.* Reste : désinstallation limitée à ce que DST a installé (H4), mise à jour des outils.

**1. Données : Import** (CONTEXTE §3.1, §3.4, §5.1, §6) — *livré le 13/12, à valider.*
CSV, TXT, XLSX ; aperçu ; nombre de lignes et colonnes ; types détectés et correction manuelle ; renommage ; heuristique des identifiants ; décompte des valeurs manquantes. Le **pipeline déclaratif** (H8) naît ici : chaque action est une étape enregistrée, ce qui évitera de tout réécrire quand arrivera le code R. Décisions : T22 à T24. Réalisé : dépôt de fichier avec progression, détection du séparateur, de la virgule décimale et de l'encodage, choix de la feuille Excel, synthèse puis détail des colonnes, types et noms corrigeables, relecture avec d'autres réglages, jeu de données conservé entre deux lancements, `pipeline.json` enregistré, lecture partielle des très gros fichiers.

**2. Analyse : Classification, MLP** — *livré le 14/12, à valider.*
Bibliothèque de modèles (cible, variables, réglages) ; mode simple (DST règle le réseau) et mode avancé (couches, neurones, activations, vitesse, dropout, L2, graine) ; bouton grisé avec les raisons (S13) ; entraînement en tâche de fond avec **réseau et courbes en direct** (poids et activations réels) ; résultats en quatre onglets (synthèse en clair, détail par classe avec matrice de confusion et ROC, le réseau sur 20 exemples, données utilisées) ; avis automatiques en français (H10). Décisions : T25, T26, T28 ; hypothèses : H10 à H15. **Autres méthodes** (T30, H16) : régression logistique, CART, forêt aléatoire, boosting, Naive Bayes et KNN, livrées le 14/12 sur la même page. **Reste pour la classification** : l'optimisation automatique (Optuna).

**3. Analyse : Architectures** — *livré le 14/12, à valider (classification seulement).*
Étages et liens (cases à cocher, « relier à l'étage précédent », déplacer un modèle d'un étage), vérifications en direct, entraînement dans l'ordre des dépendances avec **prédictions hors-plis** (T29), réutilisation des modèles déjà à jour par signature, tableau de comparaison avec une phrase honnête « modèle final contre meilleur modèle seul ».

**4. À rediscuter ensuite** (CONTEXTE §4.1), dans un ordre à fixer :
- Vérification complète : valeurs atypiques et doublons **livrés le 15/12** (T51).
- Régression : **linéaire, Ridge, Lasso livrés le 15/12** (T50) ; MLP de régression et K-means **livrés le 15/12** (T53, T54) ; Bivariée livré (T52) ; export R Markdown à suivre. Série temporelle : **passée en V1 et livrée le 16/12** (T75 ; ARIMA en V1.5).
- Univariée et tests statistiques, chacun suivi de son graphique ; ACP et AFCM (V1).
- Optimisation (Optuna) : branchée sur le MLP de régression et sur les 7 modèles de classification (T53, T55) ; reste Ridge/Lasso si utile.
- V1.5 : modifier les graphiques (**livré le 16/12**, T129) ; prédire un nouveau cas (à faire, détails repliés) ; nettoyage (renommer, retyper, etc.), dans la page « Vérification et nettoyage » (T111).
- Projets : **livrés le 16/12** (T72). Découpage global : **livré** (T70). Fusion par empilement : **livrée** (T73) ; fusion par jointure : V3/V3.5.
- Architectures mêlant régression et classification (empilement mixte) : **à valider** (conception dans DECISIONS §5).
- Tests multiples (Holm, Bonferroni) : sous-page de Bivariée, exportable en R. Lexique et Guide d'utilisation : première version écrite par Claude (marquée temporaire), à relire avec tes cours. À faire : clustering sur le modèle de la classification (liste de modèles, historique).
- Exploitation : code R en R Markdown (décidé le 14/12).

**Export R livré le 16/12** (T103 à T108), à tester dans R sur un vrai PC. Restent : boutons Python et Visualisation (V2/V3), export des architectures, `renv.lock`, enregistrement des figures. **Rappel** : l'utilisateur doit réécrire la philosophie (T86).
- Régression : plusieurs modèles nommés par méthode et régression dans les architectures, avec l'empilement mixte (à valider).

## 4. Après la V1 (CONTEXTE §4)
Transformations de colonnes : conversions d'unités, centrer et centrer-réduire **livrés le 19/12** (onglet Échelle et unités) ; formules libres entre colonnes et nouvelles colonnes : plus tard (V2).
V1.5 premières fonctions de nettoyage (V2 selon ton souvenir, Q2) · V2 ajout manuel de lignes, visualisation · V2 ou V3 export Python · V3 génération de données (LLM facultatif).

## 5. Risques connus
| Risque | Parade |
|---|---|
| Le lanceur Windows et l'installation de R par `winget` ne sont pas testés sous Windows | Premier essai sur un vrai PC avant la suite ; messages d'erreur explicites (S14) |
| Périmètre très large | Un morceau à la fois, validation entre chaque (S4) |
| Une désinstallation retirerait ce que l'étudiant avait déjà | Manifeste de ce que DST a installé (H4) |
| Fichiers plus gros que la mémoire de l'ordinateur | Seuil lié à la RAM, lecture par morceaux (H6) |
| Les prédictions amont trop optimistes faussent les architectures empilées | Prédictions hors-plis (CONTEXTE §15.3) |

- 15/12 : Vérification livrée en partie (valeurs manquantes, remplacer, supprimer) ; reste : règles d'association, valeurs atypiques.

## 6. Vision de l'export R (exposée par l'utilisateur le 16/12, **résumé à valider**)
- Page « Exploitation » : un lecteur de code (aperçu du .Rmd) et une pile de blocs.
- Chaque page ou graphique : bouton « Ajouter à l'exploitation » → fenêtre R / Python / Visualisation / Annuler (seul R pour l'instant), avec des cases pour désélectionner des éléments (par exemple le test du khi-deux).
- Un clic crée un bloc (ex. « analyse univariée espèce ») ; la page « Toutes les variables » peut en créer plusieurs d'un coup.
- Blocs réordonnables (par défaut : ordre d'ajout) ; bloc « import + nettoyage » toujours en tête ; bouton « trier automatiquement » (ordre des pages, puis des variables).
- Trois modes : un seul fichier R ; un seul .Rmd (un bloc DST = un chunk) ; projet R (dossiers, scripts nommés .R ou .Rmd, `source()` entre scripts, zip à télécharger). Le script de nettoyage fait partie du projet, avec option pour le remplacer par un script déjà propre.
- Séparateurs par défaut dans un script : bandeau `#####` avec le titre de la section puis un sous-bandeau par modèle ; dans un .Rmd, un chunk nommé (`{r mlp_class_supervise}`). Personnalisable plus tard.

## Ajouts du 17/12
- Fait : CAH, SVM (linéaire et radial), régression à modèles nommés, cours « ? » temporaires.
- À faire : régression dans Architectures (empilement numérique), SVR, « Dupliquer un modèle », compteur de traitements restants, prédire un nouveau cas (modèles enregistrés), Rapport de synthèse.
- Régression dans Architectures : FAIT (voir T145) ; reste l'export R, l'historique et l'architecture mixte (V1.5). Ancienne note : demandait un second circuit complet (préparation, empilement sur valeurs numériques, métriques R²/RMSE à la place de F1/matrice de confusion/ROC, diagnostics, export R), car tout le moteur d'architectures raisonne en probabilités de classes. Dupliquer et compteur sont faits.

- Export R : CAH et architecture de régression faits (17/12 après-midi) ; reste à valider le code dans R, l'historique et l'architecture mixte (V1.5).

## Soir du 17/12
- Fait : analyse de texte (page, 72 mesures, comparaison de groupes, mots, lecture en couleurs, listes de mots, export R).
- À faire : régression et clustering calqués sur la classification (avec historique) ; pistes pour le texte : sentiment (nécessite un lexique), plusieurs colonnes concaténées, ajouter les mesures comme colonnes du jeu de données pour les utiliser dans les modèles, autres langues.

## 6. Retours des premiers testeurs (19/12)
- **Linux** : DST est pour Windows seulement. **Portage prévu en V2, après l'export Python** (lanceur `.sh`, installation des outils, locale UTF-8 pour le code R).
- **Trop d'informations pour la L1** : le mode simple cache déjà les réglages techniques ; à étudier : moins de texte d'aide visible par défaut, parcours guidé, pages avancées repliées.
- **PC personnels sans Python** : `lancer.bat` propose de l'installer par `winget` ; à tester sur de vrais PC, et à rendre plus simple si `winget` manque (installeur autonome ?).
- **Licence** : MIT (code) et CC BY 4.0 (cours, lexique, guide) proposées ; en attente de la réponse du propriétaire, et de l'accord de l'artiste pour l'identité visuelle.
- **Clustering** sur le modèle de la classification (liste de modèles, historique) : **fait le 19/12**.

## 7. À détailler à l'itération suivante (relecture ae4911c, 19/12)
Ce qui n'a pas été retenu pour cette itération. Chaque point sera repris avec le propriétaire, avec son détail.
- **T02 / proposition 08 : versions figées** (`requirements.txt` avec versions, versions écrites en tête du code exporté). Mis de côté jusqu'à l'itération suivante.
- **05** « Ce que tu peux écrire » (phrase de conclusion prête pour un compte rendu) ; **06** parcours « Premiers pas » sur Dinosaures ; **07** fichier de séance pour l'enseignant.
- **10** journal de méthodes ; **11** intervalles de confiance des tailles d'effet ; **12** analyse de sensibilité en un clic ; **13** validation croisée ; **14** formats SPSS, Stata, Parquet ; **15** export Python.
- **16** installateur Windows sans fenêtre noire ; **21** taille du texte réglable.
- **T05** cache de l'analyse de texte sans `pickle` ; **T06** découper `server.py` ; **T07** prévenir avant d'écraser des fichiers du programme modifiés lors d'une mise à jour.
- **X14** page de résultat en une seule colonne ; **U17** graphique d'abord dans l'Univariée.
- **Tests** : la suite `tests/` (pytest) existe depuis le 19/12 ; elle couvre la lecture, l'Univariée, la Bivariée, les corrélations, la régression, K-means, l'export CSV, le GIGO et le code R. Reste à couvrir : texte, série temporelle, ACP/AFCM, CAH, MLP et architectures, mise à jour.


## 8. Carte (SIG minimal), faite le 19/12 (T237 à T243)
Page `carte.html` construite après maquette. Limites à expliquer dans la page et dans « Comprendre DST » : la carte ne lit que **deux colonnes numériques, latitude et longitude** (pas de GeoJSON, Shapefile ni polygones) ; points seulement ; fond hors ligne limité aux contours de pays (ni villes, ni routes, ni régions) ; ce n'est pas un remplaçant de QGIS. Rien ne sort de l'ordinateur (pas de fond en ligne). Le fond est dans `web/carte-monde110.json` et `carte-monde50.json` (licence : `web/carte-LICENCE.txt`).
À faire plus tard si besoin : filtrer les lignes par pays (point dans polygone), boutons « voir sur la carte » depuis le clustering ou les résidus de régression, fond de régions ou départements, lecture de GeoJSON (convertir en latitude et longitude).
Précisions (20/12) : « Couleur selon » et « Taille selon » restent sur la page ; par défaut « aucune » et seules les colonnes réelles du jeu sont proposées (rien n'est supposé : « continent » n'existe que dans l'exemple dinosaures). Qualitative : une couleur par modalité, au-delà de 12 (limite réglable) les plus rares en « Autres » ; numérique : dégradé ; manquants en gris avec compteur. Palette, taille des points, opacité, titre et libellés : dans « Modifier le graphique » (comme les autres graphiques), et reproduits dans le code R exporté.

## 9. Demandes du 19/12 (22h16 et 22h26), faites
Fait : désinstallation sans orphelins, 21 langues, formes ciblées, infos masquables, code R du relief et des détails, étiquettes du texte (T264 à T270) ; accessibilité des graphiques (T251 à T254), Paramètres en onglets (T255), « Recadrer » (T256), dépendances par catégories, barre d'espace disque, spaCy au clic sur Analyser, relief et niveaux de détail de la carte (T257 à T263).

À faire :
- **Code R** : les formes des graphiques autres que la classification et la carte (aucun autre graphique R de DST ne colore par groupe pour l'instant) ; les repères moyenne et médiane n'existent pas dans le code R, rien à reprendre.
- **À vérifier sur un vrai PC** : les téléchargements du relief, des régions et des départements (adresses, tailles réelles) ; la disponibilité des 19 modèles spaCy ajoutés (T265) ; le code R du relief et des détails (jamais exécuté dans R) ; l'affichage de chaque type de graphique en mode dyschromatopsie.
- **Analyse de texte réduite** : lexiques, négations et lisibilité par langue pour les langues autres que le français et l'anglais.
- **Niveaux de détail supplémentaires** : communes, régions françaises… même principe de téléchargement.
- **Plus tard** : accessibilité de l'application elle-même (clavier, lecteur d'écran, contrastes), après la finalisation.

## 10. Reporté le 20/12 (décisions de l'utilisateur)
- **Deuxième relecture externe** : plus tard (opération lourde).
- **Licence du dépôt** : repoussée (projet peu visité pendant les vacances).
- **Accessibilité de l'application** (clavier, lecteur d'écran, contrastes) : V3 ou 3.5.
- **Vérification du code R dans R** : `tests/verifier_code_r.py`, à lancer sur un PC avec R ; rien n'a encore été exécuté dans R.
- **Analyse de texte réduite** pour les 19 langues ajoutées : à décider.

## 11. Après la relecture dc60bb9 (20/12) : V1, puis V2.5
- **V2.5** : « Premiers pas » guidé ; **journal de méthodes** (pour rédiger le compte rendu d'un travail) ; (le fichier de session pour le professeur est refusé).
- **Validation croisée à k plis** (acceptée, pas faite dans la V1) : à ajouter côté entraînement, avec son code R, sans toucher au calcul existant.
- **Code R des intervalles de confiance et de l'analyse de sensibilité** : à écrire (exception à S30 ouverte, H47 et H48).
- **Code R des jointures et des empilements** : aujourd'hui le code relit le fichier fusionné (H52) ; à écrire : relire les deux fichiers et refaire la jointure (`merge()`), exception à S30 ouverte. À vérifier aussi avec `tests/verifier_code_r.py` : la fusion de deux colonnes (T309).
- **Tableau** : sélection de cellules, copie vers Excel, colonnes masquables, tri sur plusieurs colonnes : non faits.
- **Régions du monde** : un contour déjà téléchargé en 50m doit être supprimé puis retéléchargé (T302) ; une vérification automatique de la version du fichier est à ajouter.
- **Page développeur** : à tester chez le propriétaire : le push contre GitHub (identifiants Windows), Pas d'actions de conflit (pull, rebase) : la page donne la commande à taper.
- **Bouton « Ça ne marche pas »** : seulement s'il reste compact.
- **Intégration continue (GitHub Actions)** : abandonnée pour l'instant ; les contrôles tournent avec `pytest tests`.
- **Installateur Windows** : refusé. Signer le `.bat` : méthode à étudier.
- **Mode simple** : replier les colonnes déjà confirmées (Import) et les blocs R (Exploitation).
- **Export Python** : V2 ou V3 ; statsmodels et Matplotlib restent dans la liste des outils facultatifs pour lui.
- **Lancer `tests/verifier_code_r.py`** avec l'environnement de DST (scikit-learn installé) pour le t-SNE, la série et les formats SPSS, Stata et Parquet.

## 12. Après la relecture du 22/12 (décisions du propriétaire)
- **V1.5** : paragraphe « Méthodes » à copier sous un résultat ; ouvrir l'Import sur la vue Tableau (à voir).
- **V2** : tableau croisé ; jointures dessinées ; tableau récapitulatif ; ligne de total et somme par groupe.
- **Après la V1** : découper `server.py` page par page.
- **Non tranché** : exemple de jeu de gestion ; calcul de puissance.


## 13. Après le review du 22/12
- Revoir le Guide un jour (propriétaire, sans échéance).
