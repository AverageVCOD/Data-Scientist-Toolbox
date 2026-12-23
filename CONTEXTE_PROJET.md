# DATA SCIENCE TOOLBOX (DST)
## Document de référence — vision, périmètre, principes et feuille de route

**Version :** 2.0 (V1, accès anticipé), mise à jour du 20/12/2026. L'historique est en fin de document.  
**Date :** 20 décembre 2026  
**Statut :** document de référence. Il dit ce que DST est **aujourd'hui** et ce qu'il vise : une page à lire en premier (ci-dessous). Le détail daté de chaque choix, les hypothèses et le changelog complet sont dans `DECISIONS.md`.

## Ce qu'est DST aujourd'hui (V1, accès anticipé)

DST est un outil de data science **local** (aucune donnée ne quitte l'ordinateur), **individuel**, **pour Windows**, en français, qui va du fichier de données à l'analyse commentée et au code R. Il s'ouvre dans le navigateur (`127.0.0.1`), le calcul est en Python.

- **Données** : import CSV, TXT, TSV, Excel, SPSS (.sav), Stata (.dta) et Parquet ; ajout d'un fichier à un jeu (empiler, jointure USING ou ON, interne ou externe) ; tableau type tableur et fiche d'une ligne ; vérification et nettoyage (valeurs manquantes, doublons, atypiques, remplacer, regrouper les écritures proches, fusionner deux colonnes) ; découpage entraînement / validation / test.
- **Signalements** : un point jugé normal (vides, atypiques, colonnes proches, doublons) se coche et ne compte plus comme à régler ; les latitudes et longitudes ont le type « coordonnée » (Carte uniquement).
- **Analyse descriptive** : univariée et bivariée (le test est choisi d'après les données, avec l'arbre de décision, la taille d'effet, son intervalle de confiance, l'analyse de sensibilité et une phrase de conclusion calculée) ; ACP, AFCM, t-SNE, corrélations.
- **Analyses spécialisées** : séries temporelles, carte (points), analyse de texte (21 langues).
- **Modèles** : régression (linéaire, Ridge, Lasso, MLP), classification supervisée (régression logistique, MLP, CART, forêt aléatoire, boosting, Naive Bayes, KNN, SVM), clustering (K-means, CAH), architectures (empilement de modèles), avec Optuna facultatif.
- **Exploitation** : code R reproductible de tout ce qui est montré, projets enregistrés, historique.
- **Pas encore là** : code Python (V2 ou V3), module de visualisation (V2), édition manuelle des lignes (V2), génération de données (V3), « Premiers pas » et journal de méthodes (V2.5). Les cours et le lexique sont **temporaires** (rédigés par Claude, signalés « TEMPORAIRE - GÉNÉRÉ PAR CLAUDE ») : ils seront réécrits.

## Ce que DST veut devenir

Un seul outil, du BUT 1 au doctorat, qui rend la data science abordable (de simples boutons à la place de lignes de code), **sans rien cacher ni rien inventer** : chaque résultat vient avec son explication, sa limite et son code. Il reste un **complément au code**, pas un substitut. À terme : des cours rédigés par des humains, un « Premiers pas » guidé, un journal des méthodes (pour le compte rendu d'un travail), l'export Python et la visualisation. L'ordre et les dates ne sont pas figés : voir `ROADMAP.md`.

## 0. Comment utiliser ce document

Ce document rassemble la vision du produit, les décisions prises, les fonctionnalités envisagées, les principes d'interface et les éléments à conserver ou à redéfinir depuis VERIA.

Quatre statuts sont utilisés :
- **Décidé** : explicitement confirmé pour DST.
- **Cible de version** : fonctionnalité souhaitée pour une version donnée.
- **Piste** : proposition cohérente, mais non validée définitivement.
- **À décider / vérifier** : point ouvert qui ne doit pas être arbitrairement tranché.

En cas de contradiction, **la décision datée la plus récente prime** (`DECISIONS.md`), et ce document est corrigé dans la foulée. Les anciens documents VERIA servent de référence historique ou technique uniquement pour les éléments conservés ou à réexaminer (§14 et §15).

---

# 1. Identité et vision

## 1.1. Nom et objectif

**Data Science Toolbox (DST)** est un environnement logiciel de data science destiné à faciliter le traitement, l'analyse, la modélisation et la visualisation des données au moyen d'une interface graphique.

DST doit réunir, dans un environnement cohérent, les principales étapes d'un travail de data science : importation, compréhension et diagnostic des données, préparation, analyse statistique, modélisation, architectures, évaluation et visualisation.

L'ambition est de limiter le recours systématique à plusieurs logiciels distincts : Excel pour manipuler les données, Python ou R pour les analyser, et Power BI pour les visualiser. DST ne cherche pas à reproduire intégralement chacun de ces outils, mais à proposer un parcours de travail intégré.

## 1.2. Public cible

- Étudiants débutants, notamment en première année de licence.
- Étudiants avancés réalisant des analyses et projets plus complexes.
- Enseignants souhaitant illustrer des méthodes et accompagner des travaux pratiques.
- Chercheurs et utilisateurs experts ayant besoin d'explorer des données, comparer des méthodes et construire des architectures.

DST doit être facile à prendre en main, sans plafonner les possibilités méthodologiques.

## 1.3. Positionnement

DST est à la fois un outil d'apprentissage, d'exploration, d'analyse, de prototypage et de construction de modèles. Il doit également permettre de produire du code R ou Python reproductible à partir des opérations réalisées dans l'interface.

DST ne doit pas devenir une boîte noire qui produit des résultats sans exposer les méthodes utilisées.

---

# 2. Philosophie et principes fondateurs

Cette philosophie guide les choix d'interface, de fonctionnalités, d'architecture logicielle et de développement.

## Philosophie de DST (validée par le propriétaire le 16/12/2026)

*Reformulation fidèle du texte du propriétaire ; rien n'y est ajouté. Elle complète les principes 2.1 à 2.10 ci-dessous au lieu de les remplacer.*

**Rendre la data science simple et accessible à tous.** La data science paraît cryptique, voire compliquée. DST la rend abordable : de simples boutons déclenchent des affichages qui demanderaient plusieurs lignes de code, et le code correspondant reste récupérable.

**Pourquoi DST existe.** Des outils très utiles, voire nécessaires, restent souvent inaccessibles à ceux qui ne sont pas du métier. GitHub, utile aux développeurs, n'a jamais été pensé pour les non-développeurs ; ce n'est pas grave pour GitHub, mais l'est davantage pour quelque chose d'aussi important que la culture statistique.

**Centralisé et propre.** Trop d'applications laissent des dépendances dans l'ordinateur longtemps après leur désinstallation. DST centralise : une bibliothèque s'installe d'un clic, se supprime d'un clic, comme si elle n'avait jamais existé.

**Un seul outil plutôt que dix.** Un data scientist jongle entre les langages (DAX, Python, R…) et entre les applications (Excel, Power BI, RStudio, Spyder), chacune avec sa propre interface. DST s'attaque à ce problème. Aucune entreprise ne voudra sans doute des projets DST, et DST ne remplace pas les vrais outils ; il permet un rendu professionnel, de beaux tests, des maquettes et de (re)découvrir le plaisir de travailler en data science.

**Transparent.** Pas de code cryptique ni de test lancé en silence. Les résultats sont à comprendre et à vérifier, et DST affiche les raisons de chaque étape : le processus, le choix d'un test plutôt qu'un autre. Chaque étape est claire, le code produit est lisible (le code de DST aussi, pour les développeurs qui voudraient s'en emparer), les tests sont expliqués et chaque notion est reliée à un cours.

**Du BUT1 au docteur.** DST est conçu pour des étudiants de BUT1 (ou L1), sans que cela l'empêche d'être un vrai outil qui accompagne longtemps : des graphiques de base jusqu'aux empilements de modèles. Prendre par la main est bien, donner accès à l'apprentissage est mieux. Débutant ou docteur, on doit se dire « tiens, c'est intéressant » plutôt que de buter sur un « object not found » alors que l'objet vient d'être créé, quel que soit le niveau d'étude ou d'expertise.

**Ne rien inventer.** DST n'invente rien et n'hallucine rien : tout ce qui est montré est calculé, tout ce qui est calculé est expliqué, et l'explication tient en quelque chose de clair, pas en deux mots.

**Vivable.** Il y a peu d'applications similaires parce que la moindre commande a beaucoup de paramètres et le moindre modèle beaucoup d'hyperparamètres. DST prend tout en charge avec une interface user-friendly, la plus ergonomique possible ; son secret est l'automatisation. Mais l'utilisateur garde la main sur tout : DST est une rivière agréable sur laquelle on se laisse porter, dont le courant n'empêche pas de nager.

**Règle d'or : user friendly**, pour que du néophyte à l'expert chevronné, tout le monde se plaise dans son travail.

**Les huit règles de conception qui en découlent (mêmes titres que la page « Comprendre DST »), de la plus structurante à la plus technique :**
1. **L'ergonomie avant tout.** Ce qui semble impossible doit devenir faisable, sans écran surchargé (2.5).
2. **Comprendre, pas seulement afficher.** Un résultat vient avec son sens, son choix et ses limites (2.3).
3. **Simple ou avancé, tu choisis.** Le mode simple cache le superflu, jamais ce qui sert à décider (2.4, 2.6). Ce qui est utile mais secondaire (conditions de validité, précautions de lecture, réglages techniques, longs tableaux) est replié derrière « En savoir plus ».
4. **Automatiser sans cacher.** Le fichier d'origine reste intact ; chaque correction est listée et réversible (2.7).
5. **Reproductible.** Mêmes données, mêmes réglages, même graine : même résultat (2.7).
6. **Un complément au code, pas un remplacement.** Chaque traitement doit pouvoir devenir du R ou du Python lisible (2.2).
7. **Honnête sur ses limites.** Aucun chiffre simulé, aucune promesse non tenue, chaque limite dite (2.9).
8. **Local, sous Windows, individuel.** Tout reste sur l'ordinateur de l'utilisateur (2.10).

## 2.1. Une plateforme unifiée

DST doit faciliter les principales étapes d'un travail de data science :
1. Importer les données.
2. Comprendre leur structure.
3. Examiner leur qualité.
4. Préparer et transformer les données.
5. Réaliser des analyses statistiques.
6. Construire et entraîner des modèles.
7. Composer des architectures de modèles.
8. Évaluer les résultats.
9. Visualiser et interpréter les résultats.
10. Exporter ou reproduire le travail dans R ou Python.

## 2.2. Un outil complémentaire, et non un substitut au code

DST n'a pas vocation à remplacer Python, R ou les outils spécialisés. Les opérations réalisées dans l'application doivent pouvoir être traduites en code R ou Python afin que l'utilisateur puisse comprendre les traitements, les reproduire hors de DST, modifier le code et intégrer les résultats dans un projet existant.

La génération de code n'est donc pas une simple fonction d'export secondaire : elle doit être prise en compte dès la conception des fonctionnalités.

## 2.3. La compréhension avant le simple affichage

DST ne doit pas seulement exécuter une opération et afficher son résultat brut. Chaque fonctionnalité doit aider à comprendre ce qui a été fait, pourquoi, comment lire le résultat, quelles hypothèses sont nécessaires et quelles sont les limites de l'interprétation.

**Exemple : Shapiro-Wilk.** Au lieu d'afficher uniquement une statistique et une p-value, DST peut présenter une carte synthétique avec le résultat, le seuil retenu, une interprétation accessible, l'hypothèse testée et un accès aux détails statistiques.

La formulation doit rester rigoureuse : « les données ne présentent pas d'écart statistiquement significatif à la normalité au seuil choisi » est préférable à « le test prouve que les données suivent une loi normale ». La simplification de l'affichage ne doit jamais conduire à simplifier abusivement les conclusions scientifiques.

## 2.4. Accessibilité immédiate et puissance

Un étudiant de première année de licence doit pouvoir prendre en main DST sans plusieurs jours de formation. Cela suppose une interface intuitive, des choix par défaut pertinents, des explications accessibles, une navigation logique et une présentation progressive de la complexité.

Cette simplicité ne doit pas limiter les possibilités : DST doit proposer suffisamment de profondeur pour accompagner des utilisateurs avancés et des travaux de recherche de niveau doctoral.

## 2.5. L'ergonomie comme règle d'or

L'ergonomie est le principe directeur de DST, dans l'interface comme dans le code.

**Interface :**
- éviter la surcharge cognitive ;
- ne présenter que les informations pertinentes au bon moment ;
- organiser les fonctionnalités logiquement ;
- utiliser une hiérarchie visuelle claire ;
- conserver des libellés explicites ;
- éviter les écrans surchargés de chiffres et de réglages ;
- rendre les actions et leurs conséquences compréhensibles.

**Code :**
- noms de variables explicites ;
- fonctions et modules aux responsabilités claires ;
- conventions de nommage cohérentes ;
- absence de noms ambigus ;
- séparation claire entre interface, logique métier, calculs et stockage ;
- documentation des comportements non évidents ;
- limitation des dépendances inutiles.

L'ergonomie concerne toute l'expérience de conception, de développement et d'utilisation, pas seulement l'apparence.

## 2.6. Automatisation transparente et maîtrisable

En mode simple, DST doit prendre en charge une part importante des décisions techniques. L'utilisateur ne devrait pas avoir à choisir systématiquement chaque paramètre statistique ou hyperparamètre. Des configurations adaptées au contexte doivent être proposées. L'optimisation automatique pourra notamment s'appuyer sur Optuna lorsque cela est pertinent.

L'automatisation ne doit jamais devenir une boîte noire. DST doit expliquer pourquoi une méthode est proposée, quel critère est optimisé, pourquoi certains paramètres sont retenus et quelles conséquences ces choix peuvent avoir. Le mode avancé doit permettre de reprendre le contrôle.

**Principe : automatiser sans dissimuler, guider sans imposer, simplifier sans empêcher l'approfondissement.**

## 2.7. Transparence, reproductibilité et traçabilité

Toute analyse doit pouvoir être comprise, retrouvée et reproduite. Selon les fonctionnalités, DST doit conserver les données utilisées, transformations, variables retenues, méthodes, paramètres, versions des modèles, résultats, métriques et historiques d'exécution. Les choix automatiques doivent également être traçables.

## 2.8. Pédagogique sans infantiliser

Les explications doivent être accessibles aux débutants sans devenir envahissantes pour les experts. Les détails méthodologiques doivent rester accessibles par des panneaux, fiches, définitions ou un mode avancé. La simplification ne doit jamais sacrifier la rigueur.

## 2.9. Honnêteté *(validé le 16/12/2026)*

DST dit ce qu'il fait réellement. Il n'affiche aucun résultat simulé. Il ne promet pas ce qu'il ne fait pas encore : l'élément grisé du menu porte sa version prévue. Il signale les limites de ses propres conclusions : modèle pire que le hasard, test peu fiable, série trop courte. Une erreur s'écrit en français courant et dit quoi faire.

## 2.10. Travail local et individuel *(validé le 16/12/2026)*

DST s'installe et fonctionne sur l'ordinateur de l'utilisateur (Windows). Les données ne partent nulle part et ne servent à aucun entraînement. Chacun travaille seul, dans des projets qu'il retrouve exactement là où il les a laissés.

---

# 3. Périmètre fonctionnel général

## 3.1. Importation

L'utilisateur importe des fichiers locaux. Formats prévus en V1 :
- CSV ;
- TXT ;
- XLSX.

La gestion des séparateurs, encodages, feuilles Excel, en-têtes, valeurs manquantes et formats particuliers reste à spécifier. Après importation, DST présente un aperçu du jeu de données et de sa structure.

## 3.2. Diagnostic de qualité

La V1 doit fournir un premier diagnostic :
- nombre et proportion de valeurs manquantes (NA) ;
- détection ou signalement des outliers ;
- informations générales sur la structure des données.

Un outlier statistique n'est pas nécessairement une erreur. La V1 doit diagnostiquer sans prétendre corriger automatiquement tous les problèmes.

## 3.3. Préparation et nettoyage

Une première fonctionnalité de nettoyage est envisagée en **V1.5**. Avant son développement, il faut identifier les cas limites, types de nettoyage, risques de perte ou déformation, possibilités d'annulation et présentation des transformations. Le périmètre n'est pas encore arrêté.

## 3.4. Variables et colonnes

L'utilisateur doit pouvoir corriger le type détecté d'une variable et renommer une colonne. Une heuristique doit privilégier un typage qualitatif/catégoriel pour les colonnes dont le nom évoque un identifiant : `ID`, `user_id`, `student_id`, `customer_id`, `uuid`, etc.

Cette heuristique reste modifiable : elle ne doit jamais imposer une interprétation définitive.

## 3.5. Analyse statistique

DST doit proposer des outils statistiques accessibles et expliqués. **L'analyse univariée et les tests statistiques font partie de la V1** : chaque test est suivi de son graphique, afin de montrer par exemple qu'une loi n'est pas « normale » seulement à l'œil, et inversement. Le catalogue exact des tests et méthodes reste à définir. Les analyses factorielles (ACP, AFCM, en V1) sont décrites au §7.5. Chaque résultat important doit être accompagné de son interprétation, de ses conditions d'utilisation et de ses limites.

## 3.6. Modélisation

DST doit permettre de créer, configurer, entraîner et évaluer des modèles pour la classification, la régression et le clustering.

## 3.7. Architectures

DST doit permettre de composer plusieurs modèles dans une architecture structurée. Les architectures sont construites à partir de blocs qui peuvent s'enchaîner et/ou se superposer. Le fonctionnement général est repris de VERIA ; les détails de l'éditeur et les règles de connexion seront adaptés à DST. **Les architectures ne concernent que la classification** (décision du 13/12/2026).

## 3.8. Évaluation et visualisation

Les principes d'entraînement et d'évaluation existants dans VERIA constituent le point de départ. Les métriques et diagnostics devront être généralisés selon le type de tâche. La visualisation doit aider à comprendre les données et le comportement des modèles, pas simplement afficher un score final.

---

# 4. Feuille de route

## 4.1. V1 — socle initial

- Import CSV, TXT, TSV, XLSX, SPSS, Stata et Parquet *(formats ajoutés le 20/12/2026)*.
- Aperçu des données, puis onglet « Tableau » (tri, recherche, filtres, une ligne face à l'ensemble) *(20/12/2026)*.
- Ajout d'un fichier : DST propose d'empiler, de joindre sur la colonne commune (USING) ou sur deux colonnes de noms différents (ON) ; avertissements non bloquants *(20/12/2026)*.
- Diagnostic initial de qualité.
- Nombre de valeurs manquantes.
- Détection ou signalement des outliers.
- Détection initiale du type des colonnes.
- Modification manuelle du type.
- Renommage des colonnes.
- Heuristique de détection des identifiants.
- Création de modèles réutilisables.
- Architectures par blocs héritées de VERIA, après adaptation. *(Au 20/12/2026 : classification et régression ; voir DECISIONS.)*
- Classification, régression et clustering selon le catalogue défini.
- Entraînement et évaluation adaptés aux tâches.
- Optimisation automatique des hyperparamètres lorsque pertinent.
- Analyse univariée et tests statistiques, chaque test étant suivi de son graphique.
- Analyses factorielles : ACP et AFCM ; carte t-SNE des lignes (ajoutée le 20/12, DECISIONS T272).
- Génération de code R (export).
- Fonctionnement individuel, local et sous Windows.

## 4.2. V1.5 — premières fonctions de nettoyage *(réalisé dans la V1)*

Le nettoyage existe depuis la V1 (page « Vérification et nettoyage »). Les cas limites restent à étudier au fil des retours.

## 4.3. V2 — édition manuelle

- Ajout manuel de lignes au jeu de données.
- Modification directe des données selon des règles d'édition à définir.
- Préservation de la cohérence des types et traçabilité des modifications à prévoir.
- Module de visualisation.
- Export de code Python (V2 ou V3, à décider).

## 4.4. V3 — génération de données

Possibilité envisagée de générer des données artificielles. La génération par LLM reste une piste, pas une décision ferme.

Réserves : ressources de calcul importantes, installation alourdie, expérience technique trop complexe pour les débutants, risque d'imposer une infrastructure distante. La génération LLM ne devra être qu'une option si une solution simple et raisonnable existe. Aucune dépendance à un LLM ou à un serveur distant n'est décidée.

---

# 5. Données : principes et exigences

## 5.1. Importation et aperçu

Le jeu de données est importé depuis un fichier local. DST doit ensuite présenter le nombre de lignes et colonnes, les noms de colonnes, les types détectés, les valeurs manquantes et les anomalies potentielles.

La présentation doit respecter le principe « synthèse d'abord, détails ensuite ».

## 5.2. Valeurs manquantes

La V1 doit au minimum compter les NA. Il faudra distinguer le nombre et la proportion par colonne, le nombre de lignes concernées et les différentes représentations des valeurs manquantes rencontrées dans les fichiers.

Le remplacement ou la suppression automatique relève du nettoyage à définir.

## 5.3. Outliers

La V1 doit signaler les valeurs potentiellement atypiques. La méthode doit tenir compte du type de variable. Un outlier n'est pas nécessairement une erreur de saisie. Les méthodes, seuils et visualisations restent à décider.

## 5.4. Modifications

- V1 : importation et diagnostic ; pas d'édition manuelle de lignes confirmée.
- V1.5 : premières opérations de nettoyage envisagées.
- V2 : ajout manuel de lignes prévu.
- V3 : génération de données envisagée.

---

# 6. Variables et typage

DST doit détecter les types de colonnes et proposer une interprétation adaptée. Le système définitif reste à établir, mais doit au minimum distinguer les variables numériques et catégorielles et couvrir les besoins des analyses et méthodes prises en charge.

L'utilisateur peut modifier le type, renommer la variable et corriger une détection incorrecte. Les changements doivent être répercutés dans les analyses et modèles dépendants.

Pour les noms évoquant un identifiant (`ID`, `*_id`, `uuid`…), DST privilégie un typage qualitatif/catégoriel. Cette règle doit être explicable, modifiable et appliquée comme une heuristique, non comme une certitude.

---

# 7. Catalogue des modèles et types de tâches

Le catalogue suivant constitue le socle envisagé, pas une liste exhaustive définitive. **Le fine-tuning de Transformers de VERIA est retiré du périmètre actuel.**

## 7.1. Classification

Méthodes à conserver ou intégrer :
- Régression logistique ;
- MLP (perceptron multicouche) ;
- CART (arbre de décision) ;
- Random Forest ;
- Boosting ;
- Naive Bayes ;
- KNN (k plus proches voisins).

L'orthographe correcte est **Naive Bayes**.

*Mise à jour du 20/12/2026 : une première décision (13/12) avait retiré les SVM (confusion avec SVR) ; les SVM sont ensuite revenus en classification (page SVM), et SVR est confirmé au §7.2.*

## 7.2. Régression

DST doit proposer des méthodes adaptées aux problèmes de régression. Les méthodes exactes restent à sélectionner. La régression linéaire est une candidate naturelle pour le catalogue initial, mais le catalogue définitif doit être décidé selon les besoins et la cohérence de l'interface.

**Confirmés le 13/12/2026 : KNN (variante régression) et SVR à noyau linéaire et à noyau radial (RBF).**

**Précision du 14/12/2026 (propriétaire) : la V1 de la régression contient la régression linéaire, Ridge, Lasso et le MLP** (on commence simple ; Ridge et Lasso servent aussi à tester l'intérêt pédagogique de DST). KNN et SVR restent confirmés mais viennent après.

Il faudra distinguer les variantes de classification et de régression d'une même famille lorsque leurs objectifs, sorties, fonctions de perte ou métriques diffèrent.

## 7.3. Clustering

Méthode explicitement souhaitée : **K-means**. Il s'agit d'une méthode de clustering non supervisé, et non de classification supervisée. D'autres méthodes pourront être étudiées ultérieurement, mais ne sont pas décidées ici.

## 7.4. Fiche fonctionnelle de chaque méthode

Pour chaque méthode, DST devra définir :
- tâches compatibles ;
- types de données acceptés ;
- prétraitements nécessaires ;
- paramètres et hyperparamètres ;
- hyperparamètres optimisables ;
- métriques pertinentes ;
- visualisations possibles ;
- hypothèses et limites ;
- compatibilité avec les connexions d'architecture.

---

## 7.5. Analyses factorielles

Deux méthodes d'analyse multivariée descriptive sont ajoutées au périmètre (13/12/2026) :
- **ACP** (analyse en composantes principales), pour des variables quantitatives ;
- **AFCM** (analyse factorielle des correspondances multiples), pour des variables qualitatives.

Ce ne sont ni de la classification, ni de la régression, ni du clustering. **Elles sont prévues en V1** (décision du 13/12/2026). Les sorties (valeurs propres, contributions, représentations graphiques), l'interprétation pédagogique et le traitement des valeurs manquantes sont à décider.

---

# 8. Modèles réutilisables et architectures

## 8.1. Principe hérité de VERIA

Un modèle est une définition réutilisable. Une architecture est une composition organisée de références à ces modèles et de connexions entre eux.

Il faut distinguer :
- la définition d'un modèle ;
- son utilisation dans une architecture ;
- les liens propres à une architecture ;
- les versions entraînées dans un contexte donné.

Un même modèle doit pouvoir être réutilisé dans plusieurs architectures sans être dupliqué simplement parce que ses connexions diffèrent.

## 8.2. Représentation

Les architectures sont composées de blocs qui peuvent s'enchaîner, être placés en parallèle, être organisés sur plusieurs niveaux et transmettre leurs sorties à d'autres blocs.

La forme exacte de l'éditeur visuel, les interactions de déplacement et les règles de connexion doivent être reprises de la définition VERIA existante. Elles ne sont pas réinventées ici.

## 8.3. Étages, dépendances et signatures

Les règles historiques à conserver comme base :
- les architectures référencent des modèles, elles n'en créent pas des copies ;
- les connexions appartiennent à l'architecture ;
- les entrées d'un modèle peuvent dépendre des sorties de modèles amont ;
- les signatures permettent de repérer les changements de dépendances ;
- une modification peut rendre obsolètes les entraînements des descendants ;
- les versions entraînées peuvent être réutilisées si leur définition et leurs dépendances sont identiques.

Les architectures ne concernent que la classification (décision du 13/12/2026). Ces règles devront être vérifiées et adaptées à des sorties de classification quelconques (binaire ou multiclasse). Les sorties ne peuvent plus être supposées être systématiquement des probabilités humain/IA.

## 8.4. Formes d'architecture historiques

VERIA distinguait notamment :
- **Empilement** : plusieurs modèles en parallèle transmettent leurs sorties à un modèle final.
- **Cascade** : un modèle amont oriente ou informe des modèles des niveaux suivants.

Ce sont des exemples de composition, pas les seules architectures possibles de DST.

## 8.5. Entrées et sorties dynamiques

Les entrées d'un bloc doivent pouvoir être déterminées à partir des variables sélectionnées, des sorties des blocs amont, du type de tâche et des transformations nécessaires. Le système doit vérifier la compatibilité des connexions avec les signatures des blocs.

## 8.6. Entraînement et invalidation

L'entraînement organisé selon les dépendances est conservé comme base. Les problèmes de fuite de données et les conditions de production des prédictions amont devront être traités rigoureusement.

Le principe suivant est à conserver : si une définition ou une dépendance change, les résultats qui en dépendent peuvent devenir obsolètes ; les éléments non concernés ne doivent pas être invalidés inutilement ; une version entraînée n'est réutilisée que si son contexte est compatible.

Les prédictions hors-plis (out-of-fold) ou OOB sont un point technique à réexaminer pour les architectures empilées.

---

# 9. Entraînement, optimisation et évaluation

## 9.1. Héritage

Les principes d'entraînement et d'évaluation de VERIA sont conservés comme point de départ, mais doivent être adaptés à DST. Les métriques spécifiques à la détection humain/IA ne sont pas universelles.

## 9.2. Optuna et optimisation

DST doit pouvoir optimiser automatiquement les hyperparamètres, notamment avec Optuna lorsque pertinent.

En mode simple, l'utilisateur doit pouvoir lancer un entraînement sans régler chaque hyperparamètre. DST doit expliquer les paramètres optimisés, le critère utilisé, le budget de recherche et la configuration retenue. Les nombres d'essais, budgets et méthodes d'élagage restent à définir par méthode et par tâche.

## 9.3. Mode simple et mode avancé

**Mode simple :** réglages recommandés, paramètres par défaut pertinents, automatisation des choix courants, explications, synthèse des résultats et absence de surcharge par les paramètres secondaires.

**Mode avancé :** accès aux hyperparamètres, réglages manuels, choix méthodologiques fins, métriques et diagnostics détaillés, examen des choix automatiques.

Le mode simple ne doit pas être une version artificiellement limitée : il donne accès à la même puissance en masquant la complexité non nécessaire.

## 9.4. Métriques adaptées

Les métriques dépendent de la tâche.

- Classification : accuracy, précision, rappel, F1, matrice de confusion, ROC/AUC lorsque pertinent.
- Régression : MAE, MSE, RMSE, R² et autres métriques pertinentes.
- Clustering : mesures adaptées à l'évaluation interne ou externe, selon la présence de labels.

Cette liste est indicative. Il ne faut pas afficher une métrique simplement parce qu'elle existait dans VERIA.

## 9.5. Diagnostics et historique

Les diagnostics de surapprentissage, sous-apprentissage, stabilité et convergence doivent être adaptés à la méthode et à la tâche. Les seuils historiques de VERIA ne sont pas repris sans validation.

L'historique doit permettre de retrouver les configurations, consulter les résultats, comparer les essais, comprendre les paramètres et repérer les résultats devenus obsolètes.

---

# 10. Visualisation et interprétation

La visualisation doit aider à comprendre les données, les analyses et le comportement des modèles.

Présentation progressive :
1. Synthèse : informations essentielles.
2. Interprétation : signification du résultat.
3. Détails : métriques, paramètres, hypothèses et aspects techniques.
4. Reproductibilité : opérations et code correspondant.

Les cartes KPI peuvent présenter un indicateur principal, un statut contextualisé, une phrase d'interprétation et un accès aux détails. Elles ne doivent pas donner une impression de certitude supérieure à celle permise par la méthode.

Les courbes d'entraînement, visualisations de réseaux, arbres de décision et contributions des entrées de VERIA sont des pistes à adapter, pas une liste obligatoire de la V1.

---

# 11. Génération de code R et Python

Les opérations réalisées dans DST doivent pouvoir être traduites en code R et Python.

**Calendrier (décision du 13/12/2026) :** export de code R en V1 ; export de code Python en V2 ou V3 (à décider).

**Format (décision du 13/12/2026) :** l'export se fait uniquement en Markdown, sans script `.R` seul. **Précision du 14/12/2026 : R Markdown** (`.Rmd`, texte et code R exécutable). L'organisation reste à préciser. **Mise à jour du 20/12/2026 : le script `.R` est le format par défaut (le plus simple), le `.Rmd` reste proposé ; les deux se règlent dans l'export.**

Le code généré doit refléter, selon les fonctionnalités utilisées :
- importation ;
- transformations ;
- variables et typage ;
- tests statistiques ;
- modèles et paramètres ;
- architectures ;
- entraînement ;
- évaluation ;
- visualisations lorsque reproductibles.

Le code doit être lisible, organisé et commenté utilement, sans être opaque ou inutilement verbeux.

Toutes les fonctionnalités d'interface ne se traduiront pas nécessairement à l'identique dans R et Python. Les différences de bibliothèques, algorithmes et visualisations doivent être signalées. DST ne doit pas prétendre à une équivalence parfaite si elle n'existe pas.

---

# 12. Interface et expérience utilisateur

## 12.1. Langue et navigation

Le français est la langue de référence de l'interface initiale. Les libellés, explications, messages d'erreur et aides doivent être rédigés dans un français clair et cohérent.

La navigation doit organiser les grandes étapes du travail et aider l'utilisateur à comprendre où il se trouve et quelles opérations sont disponibles. Les pages spécialisées de VERIA ne sont pas reprises automatiquement.

**Navigation (décision du 13/12/2026).** Il n'y a pas de pipeline imposé : l'utilisateur peut enchaîner les analyses dans l'ordre qu'il veut (par exemple une classification, puis une architecture, puis une analyse univariée). Le menu de gauche est donc organisé en **trois blocs déroulants** qui représentent le chemin de la vie de la donnée, chacun suivi de la liste de toutes les manipulations, avec la version prévue :

- **Données** : Entrée et contrôle (Import, Vérification et nettoyage) ; Préparation (Découpage, Génération V3).
- **Analyse** : Analyse descriptive (Univariée, Bivariée, Multivariée : ACP, AFCM, t-SNE, Corrélations) ; Analyses spécialisées (Série temporelle, Carte, Analyse de texte) ; Modèles (Régression, Classification supervisée, Classification non supervisée : K-means et CAH, Architectures).
- **Exploitation** : Code R (disponible, export `.R` par défaut), Code Python (V2 ou V3), Visualisation (V2). Rubriques : Code, Restitution.

Noms des blocs validés le 13/12/2026 : Données, Analyse, Exploitation.

## 12.2. Modes simple et avancé

Le mode simple masque les réglages avancés et met en avant les choix recommandés sans supprimer les fonctionnalités importantes ni les explications.

Le mode avancé expose les paramètres et options supplémentaires, sans devenir une interface surchargée.

## 12.3. Aide et erreurs

Le lexique et les explications contextuelles de VERIA sont des idées à généraliser. L'utilisateur doit comprendre les termes techniques sans quitter systématiquement l'application.

Une action ne doit pas pouvoir être lancée si les conditions nécessaires ne sont pas remplies. DST doit expliquer pourquoi elle est indisponible et ce qui manque. Les erreurs doivent être précises et utiles, pas remplacées par un message générique.

## 12.4. Direction artistique

- Fond blanc ou très clair.
- Surfaces secondaires gris clair.
- Orange comme couleur d'accent.
- Texte anthracite.
- Bordures fines.
- Ombres discrètes.
- Petits motifs de pixels orange, rares et décoratifs, dans les coins ou à certains endroits intéressants.

L'ensemble doit être sobre, moderne et lisible. Les motifs pixelisés ne doivent pas concurrencer les informations. L'identité bleu nuit/violet de VERIA n'est pas reprise.

---

# 13. Environnement technique et déploiement

## 13.1. Décision : tout en local

Pour la V1 :
- fonctionnement sur l'ordinateur de l'utilisateur ;
- Windows comme système cible ;
- utilisation individuelle ;
- pas de serveur distant obligatoire ;
- pas de connexion OVH obligatoire.

## 13.2. Pourquoi OVH n'est pas repris

Dans VERIA, OVH répondait principalement aux besoins de calcul liés à la génération et à l'annotation de textes par LLM et à certains traitements lourds. Ces besoins ne sont plus au cœur de DST.

Imposer une machine distante, une configuration SSH, des clés, un GPU distant et une gestion de serveur serait une complexité disproportionnée pour le public visé, notamment les étudiants débutants.

L'absence d'OVH est donc un choix d'expérience utilisateur autant qu'un choix technique.

## 13.3. Conséquences

DST doit tenir compte des ressources locales : RAM, CPU, GPU éventuel, espace disque et durée des calculs. Les opérations devront fonctionner raisonnablement sur des machines personnelles. Les tâches lourdes devront être signalées et leur coût estimé lorsque cela est possible.

Aucune configuration matérielle minimale n'est fixée ici.

## 13.4. Architecture logicielle

VERIA utilisait une interface web, un serveur Python/FastAPI local et des scripts Python. Cette organisation peut servir de référence, mais la stack définitive de DST n'est pas arrêtée.

Toute solution devra respecter : fonctionnement local sous Windows, installation simple, séparation interface/logique/calculs/stockage, code maintenable, gestion des tâches longues, erreurs compréhensibles, stockage local cohérent et possibilité de produire du code R/Python.

FastAPI, une interface web locale et des scripts Python sont des pistes héritées, pas des obligations définitivement validées.

## 13.5. Tâches longues

Les importations volumineuses, nettoyages, entraînements et optimisations peuvent durer. L'interface devra pouvoir suivre leur progression et présenter leur état : en attente, en cours, terminé, interrompu ou en erreur. Reprise, annulation et sauvegarde restent à spécifier.

---

# 14. Héritage VERIA : conservé, modifié ou abandonné

DST est un nouveau projet, pas un simple renommage du détecteur VERIA. Le lien principal concerne les acquis de conception et de développement relatifs à la création de modèles et à leur composition en architectures.

## 14.1. Conservé

- Modèles définis comme composants réutilisables.
- Séparation entre définition d'un modèle et utilisation dans une architecture.
- Connexions propres à chaque architecture.
- Réutilisation d'un modèle dans plusieurs architectures.
- Entrées et sorties structurées.
- Dépendances entre blocs.
- Architectures enchaînées et/ou superposées.
- Entraînement selon les dépendances.
- Détection des résultats obsolètes après modification.
- Historique des entraînements.
- Diagnostics et visualisations à généraliser.
- Modes simple et avancé.
- Explications pédagogiques et lexique.
- Suivi des tâches longues et erreurs explicites.
- Optuna comme piste d'optimisation automatique.

## 14.2. Modifié ou généralisé

| Élément VERIA | Traitement DST |
|---|---|
| Détecteur humain/IA | Environnement général de data science. |
| Sorties humain/IA | Sorties selon la tâche : classes, valeurs numériques, groupes, etc. |
| Modèles de détection | Catalogue classification, régression, clustering. |
| Fine-tuning Transformers | Retiré du périmètre actuel. |
| Métriques de détection | Métriques adaptées à chaque tâche. |
| Architectures de détection | Composition conservée, règles généralisées. |
| Variables textuelles spécialisées | Variables issues des jeux de données importés et des traitements DST. |
| Préparation de corpus | Importation et préparation générale des données. |
| Diagnostics d'entraînement | Principes conservés, seuils à réévaluer. |
| Infrastructure distante | Local Windows pour la V1. |
| Identité bleu/violet | Identité blanche, grise et orange. |

## 14.3. Abandonné

Les éléments suivants sont propres à l'ancien détecteur et ne font pas partie de DST :
- détection de textes humains ou générés par IA ;
- collecte de corpus via FineWeb/FineWeb 2 ;
- annotation de textes par LLM pour créer des labels humain/IA ;
- génération de textes IA dans le pipeline de constitution du corpus ;
- comparaison de distributions humain/IA ;
- préparation de corpus équilibrés humain/IA ;
- tests de générateurs jamais vus ;
- tests de textes IA reformulés ou humanisés ;
- Binoculars comme détecteur humain/IA ;
- test de raccourcis destiné spécifiquement à repérer les biais d'un détecteur ;
- pages et scripts exclusivement dédiés à la constitution du détecteur.

Ces éléments peuvent rester dans l'archive VERIA, mais ne doivent pas être repris dans le périmètre actuel de DST.

## 14.4. Infrastructure VERIA à ne pas reprendre automatiquement

Ne pas réintroduire par héritage : connexion OVH, SSH et clés distantes, installation de modèles générateurs, gestion de GPU distant, facturation OVH, mise en veille d'instance, état partagé sur serveur distant, chemins et conventions spécifiques à l'instance VERIA.

---

# 15. Références techniques historiques à réexaminer

Cette section contient des pistes provenant de VERIA, pas des spécifications DST automatiques.

## 15.1. Modèle de données

VERIA utilisait une fiche structurée contenant notamment identifiant, nom, méthode, entrées, sorties, couches, paramètres, statut et informations de version. Le principe d'une fiche réutilisable est pertinent.

Les champs `detector/final`, les sorties humain/IA et les hypothèses binaires doivent être remplacés par un modèle générique.

## 15.2. Signatures et dépendances

Les signatures de VERIA combinaient la définition d'un modèle et ses modèles amont. Ce principe peut permettre de savoir si un entraînement reste valide après modification.

Il faudra définir ce qui entre dans une signature DST : données, transformations, variables, méthode, paramètres, dépendances, versions logicielles ou autres éléments utiles.

## 15.3. Prédictions hors-plis

Dans les architectures empilées, les modèles aval ne doivent pas être entraînés sur des prédictions amont trop optimistes produites sur les mêmes observations ayant servi à entraîner les modèles amont. Les stratégies possibles incluent validation croisée hors-plis ou jeu réservé. Le choix reste à faire.

## 15.4. Calibration et explicabilité

La calibration des sorties doit être réexaminée pour les méthodes qui produisent des probabilités. Les contributions des variables et sorties amont peuvent être reprises comme idée générale d'explicabilité, mais les méthodes doivent dépendre du modèle et de la tâche. Une contribution ne doit pas être présentée comme une preuve de causalité.

## 15.5. Historique

L'historique VERIA conservait configuration, contexte d'architecture, nombre d'entrées, paramètres, durée, métriques, meilleure époque et diagnostic. Cette richesse est une référence, mais le schéma DST doit être adapté aux algorithmes et tâches.

## 15.6. Fichiers et scripts historiques à archiver

Peuvent être conservés comme références, sans reprise directe :
- `creerModeles.py` ;
- `modelutil.py` ;
- `entrainerArchitecture.py` ;
- `testerArchitecture.py` ;
- structures JSON des modèles et architectures ;
- validations, signatures et dépendances ;
- visualisations ;
- suivi des tâches et métriques ;
- documents de décisions et notes techniques VERIA.

Tout ce qui suppose détecteur, humain/IA, corpus textuel, génération ou annotation par LLM est spécifique à VERIA. Les anciens chemins, noms de variables, pages, clés de stockage et paramètres d'infrastructure ne doivent pas être recopiés aveuglément.

---

# 16. Décisions actées à la date du document

## Identité et philosophie
- DST est un nouveau projet, pas une simple évolution du détecteur VERIA.
- DST réunit les principales étapes d'un travail de data science.
- L'ergonomie est la règle d'or, pour l'utilisateur comme pour le code.
- Accessible à un étudiant de L1, mais assez puissant pour les utilisateurs avancés.
- Ne remplace pas R ou Python ; les analyses doivent pouvoir être traduites en code.
- Les opérations et résultats doivent être expliqués.
- Le mode simple automatise les choix courants ; le mode avancé permet de reprendre le contrôle.
- Les automatisations expliquent leur raisonnement.
- Traçabilité et reproductibilité sont fondamentales.

## Données
- V1 : import CSV, TXT et XLSX.
- V1 : diagnostic des NA et signalement des outliers.
- V1.5 : premières fonctions de nettoyage envisagées.
- V2 : ajout manuel de lignes.
- V3 : génération de données envisagée.
- Génération LLM non prioritaire et ne devant pas imposer une infrastructure lourde.

## Variables
- Correction manuelle du type.
- Renommage des colonnes.
- Heuristique de typage qualitatif des identifiants.
- L'utilisateur garde le dernier mot.

## Modèles
- Conserver MLP, CART, Random Forest, Boosting et régression logistique.
- Ajouter Naive Bayes, KNN, K-means et des méthodes de régression (dont SVR linéaire et radial).
- Exclure le fine-tuning Transformers du périmètre actuel.
- Distinguer classification, régression et clustering.

## Architectures et évaluation
- Conserver le principe des architectures VERIA.
- Blocs enchaînés et/ou superposés.
- Adapter les règles détaillées.
- Conserver les principes d'entraînement et d'évaluation en les généralisant.

## Environnement
- V1 individuelle.
- V1 locale, sous Windows.
- Pas d'OVH ni de serveur distant obligatoire.

## Direction artistique
- Blanc, gris clair, orange et anthracite.
- Bordures fines, ombres discrètes.
- Motifs pixel orange rares et décoratifs.

---

## Mises à jour du 13/12/2026
- Le nettoyage est confirmé en V1.5 ; l'ACP et l'AFCM sont en V1 ; les SVM sont retirés de la classification ; le format d'export est Markdown uniquement.
- Ordre de réalisation : Import, puis modèles de classification, puis architectures (reprise de la base VERIA), avant le reste (voir `ROADMAP.md`). **Pour les premiers essais, seul le MLP est disponible en classification.**
- Le bloc « Collecte » s'appelle « Données ».
- Les tests statistiques et le code R sont en V1 ; le code Python est en V2 ou V3 ; la visualisation est en V2.
- Les architectures ne concernent que la classification.
- KNN est ajouté (classification et régression) ; SVR à noyau linéaire et radial est confirmé pour la régression.
- L'ACP et l'AFCM sont ajoutées au périmètre.
- Navigation en trois blocs : Données, Analyse, Exploitation (§12.1).
- Il n'y a plus d'extension web : elle était propre à VERIA.
- Plafond de taille des données : 10 Go à titre indicatif.

# 17. Points ouverts

Les points suivants ne sont pas décidés et doivent faire l'objet de choix explicites.

## Importation
- Séparateurs CSV, encodages, feuilles XLSX, en-têtes.
- Dates et formats particuliers.
- Taille maximale, fichiers invalides.
- Types internes et format de stockage.

## Qualité des données
- Liste complète des indicateurs V1.
- Méthodes de détection des outliers.
- Diagnostic des doublons.
- Seuils et avertissements.
- Distinction entre anomalie statistique et erreur réelle.

## Nettoyage V1.5
- Opérations incluses.
- Gestion des NA et doublons.
- Traitement des valeurs aberrantes.
- Normalisation et standardisation.
- Encodage des variables catégorielles.
- Traitement des dates et textes.
- Retour arrière, historique et prévisualisation.
- Traduction en code.

## Variables
- Liste définitive des types.
- Règles de détection.
- Identifiants ambigus et variables mixtes.
- Conséquences d'un changement de type sur les analyses.

## Statistiques
- ACP et AFCM (en V1) : sorties, interprétation.
- Catalogue descriptif et tests.
- Conditions d'application.
- Interprétations pédagogiques.
- Graphiques et cartes KPI.
- Gestion des tests multiples.

## Modèles
- Méthodes de régression définitives.
- Bibliothèques techniques.
- Hyperparamètres et objectifs Optuna.
- Prétraitements automatiques.
- Classes déséquilibrées.
- Modèles sans probabilités.
- Compatibilité des sorties entre blocs.

## Architectures
- Éditeur visuel et interactions.
- Règles de placement et de connexion.
- Signatures et invalidation.
- Entraînement des architectures mixtes.
- Prédictions hors-plis.
- Réutilisation des modèles entraînés.
- Gestion des erreurs de dépendance.

## Évaluation et visualisation
- Métriques par tâche.
- Diagnostics adaptés.
- Comparaison de modèles et architectures.
- Visualisations par méthode.
- Explicabilité et incertitude.

## Code généré
- Bibliothèques R et Python.
- Organisation des scripts.
- Différences entre bibliothèques.
- Reproduction des graphiques.
- Dépendances et versions.
- Export complet ou par extraits.

## Technique
- Stack définitive.
- Backend local éventuel.
- Stockage.
- Installation et mise à jour Windows.
- Environnements Python.
- Tâches longues et reprise.
- Compatibilité CPU/GPU.
- Configuration matérielle minimale.

## Versions futures
- Édition manuelle des lignes V2.
- Génération de données V3.
- Éventuelle génération LLM facultative.
- Collaboration et partage : non décidés.

---

# 18. Principes de développement

1. **Ne pas complexifier sans raison.** Chaque fonctionnalité répond à un besoin identifiable.
2. **Ne pas exposer tous les paramètres par défaut.** Les options avancées restent accessibles, sans encombrer le parcours standard.
3. **Ne pas automatiser silencieusement.** Les décisions ayant un impact sur les résultats doivent être expliquées.
4. **Ne pas afficher un résultat sans contexte.** Les chiffres doivent être interprétables et méthodologiquement corrects.
5. **Ne pas confondre simplicité et simplisme.** L'interface est simple, les méthodes restent puissantes.
6. **Ne pas créer de dépendance distante inutile.** La V1 reste locale sous Windows.
7. **Concevoir la reproductibilité dès le départ.** Les opérations doivent être structurées pour générer du code.
8. **Préserver la cohérence.** Noms, structures, conventions et comportements doivent être homogènes.
9. **Privilégier la fiabilité.** Ne pas développer prématurément une fonctionnalité dont les cas limites ne sont pas compris.
10. **Distinguer faits et estimations.** DST doit signaler si un résultat est mesuré, estimé, heuristique ou recommandé.

---

# 19. Résumé exécutif

Data Science Toolbox est un environnement local de data science conçu pour réunir dans une interface graphique accessible les principales étapes d'un travail sur les données : importation, diagnostic de qualité, préparation, analyse statistique, modélisation, architectures, évaluation et visualisation.

DST doit être assez simple pour qu'un étudiant débutant le prenne en main rapidement, mais assez puissant pour accompagner des utilisateurs avancés et des travaux de recherche.

Sa règle d'or est l'ergonomie : clarté de l'interface, clarté du code, cohérence des concepts et absence de surcharge inutile.

DST automatise les choix courants dans son mode simple, notamment au moyen de réglages recommandés et d'optimisation d'hyperparamètres lorsque pertinent. Mais il explique ses décisions et laisse les utilisateurs avancés reprendre le contrôle.

DST ne remplace pas R ou Python. Il doit permettre de traduire les opérations réalisées dans l'application en code lisible et reproductible.

La V1 fonctionne individuellement, localement et sous Windows. Elle prend en charge l'import CSV, TXT et XLSX, le diagnostic initial des données, la gestion des variables, les modèles de classification, régression et clustering, ainsi que les architectures de modèles héritées du principe central de VERIA.

Les premières fonctions de nettoyage sont envisagées en V1.5, l'édition manuelle des lignes en V2 et la génération de données en V3. La génération par LLM reste facultative et ne doit pas imposer une infrastructure lourde.

Le principal héritage de VERIA est la logique de création, de réutilisation et de composition des modèles en architectures, ainsi que les mécanismes techniques qui pourront être généralisés. Le détecteur humain/IA et son pipeline de corpus sont abandonnés.

**Finalité de DST : rendre la data science plus accessible sans la rendre moins rigoureuse.**

---

## Historique des modifications
- **1.0 (13/12/2026)** : version initiale rédigée par le propriétaire.
- **1.1 (13/12/2026)** : tests statistiques et code R placés en V1 (§3.5, §4.1) ; code Python en V2 ou V3 et visualisation en V2 (§4.3, §11) ; architectures limitées à la classification (§3.7, §4.1, §8.3) ; KNN ajouté et SVR confirmé (§7.1, §7.2) ; ACP et AFCM ajoutées (§7.5) ; navigation en trois blocs (§12.1) ; décisions du 13/12 (§16) et points ouverts (§17).
- **1.2 (13/12/2026)** : SVM retirés de la classification (§7.1, §16) ; ACP et AFCM placées en V1 (§4.1, §7.5) ; format d'export en Markdown uniquement (§11) ; nettoyage confirmé en V1.5 ; ordre de réalisation (§16).
- **2.0 (20/12/2026)** : réécriture de l'en-tête (état et vocation) ; règles de conception alignées sur « Comprendre DST » ; SVM, CAH, nettoyage et architectures de régression constatés comme présents ; §2.9 et §2.10 validés ; règle de priorité : la décision datée la plus récente prime.
- **1.3 (13/12/2026)** : le bloc « Collecte » devient « Données » (§12.1) ; premiers essais de classification avec le seul MLP (§16).


## Règles de livraison permanentes (S29 à S31, voir DECISIONS.md)
- Toute ligne de décision porte sa date (colonne Date, 5 barres verticales par ligne).
- Tout changement qui touche un résultat, un graphique ou un réglage est reproduit dans le code R exporté.
- `README.md` se termine par un « Changelog depuis le dernier push » qui s'accumule jusqu'au push, puis se vide.
