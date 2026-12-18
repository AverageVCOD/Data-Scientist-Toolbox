# Registre des décisions — VERIA v1
*Règle : dès qu'une méthode, une technologie ou un choix de conception est incertain, Claude s'arrête et pose toutes les questions en une fois, puis note ici la réponse. Ce fichier est relu avant chaque étape.*

## Décisions validées
| # | Sujet | Décision | Date |
|---|---|---|---|
| D1 | Version | v1 = plus aucune simulation ; la v6 est la bêta | 29/11 |
| D2 | GPU | Pas de GPU = autorisé, avec petit texte jaune « Aucun GPU détecté » ; les scripts sont préparés pour GPU, l'utilisateur adapte avec de petits modèles sur CPU (b3-16) | 29/11 |
| D3 | Livraison | Ne jamais générer de zip / nouvelle version sans demande explicite | 29/11 |
| D4 | Collecte | Ajouter l'option 50 Mo ; journal « Initialisation… » dès le clic ; curseur mémorisé entre les pages | 29/11 |
| D5 | Menu | Retirer les options de maquette ; menu « Données » tout en bas à gauche pour supprimer des données | 29/11 |
| D6 | Optimisation | Option « Optimisation automatique des hyperparamètres » avec Optuna (si compatible : oui) | 29/11 |
| D7 | Bibliothèques modèles (proposition) | scikit-learn (CART, forêt, boosting, logreg) ; PyTorch (MLP, fine-tuning) | à confirmer |
| D9 | Curseur collecte | Paliers fixes : 50 Mo · 100 Mo · 500 Mo · 1 Go · 2 Go · 5 Go · 10 Go · 20 Go · 50 Go | 29/11 |
| D10 | Page 3, 50 Mo | « Sur le ratio » : on garde ratio × textes humains et on ajoute une **taille maximale** de texte IA (dont 50 Mo) | 29/11 |
| D11 | Menu Données | Peut tout supprimer, **y compris l'environnement** (à réinstaller ensuite) et les modèles téléchargés ; confirmations renforcées | 29/11 |
| D12 | Optuna | Score à maximiser **au choix** (précision globale par défaut ; F1, AUC) ; budget = **nombre d'essais** (20 par défaut) | 29/11 |
| D13 | Moteur LLM | **Ollama** (serveur local sur l'instance, API HTTP ; marche CPU et GPU) | 30/11 |
| D14 | Source des modèles | « Officiel d'abord » : bibliothèque officielle Ollama quand le modèle y existe, sinon `hf.co/<dépôt>` signalé dans la liste ; **identifiants à vérifier puis soumettre** | 30/11 |
| D15 | Précision | Pas de préférence exprimée → **automatique selon la machine** (comme page 3), à confirmer | 30/11 |
| D16 | Scripts annotation/génération | Validé : (a) JSON forcé avec seulement les valeurs des axes de la page 2, Qwen annote tout sauf ses textes (Gemma s'en charge) ; (b) un fichier par générateur et méthode dans data/ia/<langue>/ avec id, text, pair_id, type, ton, generator, family, method ; (c) reprise automatique ; (d) un seul travail LLM à la fois ; (e) premiers essais sur très petit modèle (~1 Mo) | 30/11 |
| D17 | GPT-2 124M | **Retiré** du catalogue (pas de dépôt officiel Ollama) ; SmolLM2 360M reste le plus petit | 30/11 |
| D18 | Précision | **Automatique avec repli** : essaie le tag 8 bits (`-q8_0`, `-it-q8_0`, `-instruct-q8_0`), retombe sur le tag par défaut (4 bits) s'il n'existe pas | 30/11 |
| D19 | Installation Ollama | Script officiel via `sudo -n` ; étape « Installer Ollama » ; modèles dans /usr/share/ollama ; hf (jeton) devient **optionnel** (plus requis pour « Instance prête ») | 30/11 |
| D20 | Confiance d'annotation | **Probabilités des mots (logprobs)** d'Ollama. Risque : dépend de la version d'Ollama / du modèle → vérification à l'installation, à confirmer avec toi si un modèle ne les fournit pas | 30/11 |
| D22 | IA humanisée | **Un autre modèle** (différent du générateur) réécrit les textes | 30/11 |
| D23 | Rythme | Par morceaux avec ton accord : 2a Ollama + modèles + mesure ; 2b annotation ; 2c génération ; point à la fin de chaque morceau, sans zip | 30/11 |
| D8 | Ordre | 1) 5 points + état lu sur l'instance ; 2) annoterTextes, generereDataIA ; 3) créerModèles ; 4) testerArchitecture | 29/11 (implicite) |

## Hypothèses prises (à corriger si faux)
- H1 : longueur de ligne Python ≤ 100 caractères (convention déduite de `server.py`).
- H2 : l'état du projet (avancement des étapes) est **dérivé de l'instance** (fichiers réels), plus du navigateur.

## Questions ouvertes
- Q2 : critère « étiquettes incohérentes » du contrôle qualité (page 2) : l'utilisateur demande une explication avant de choisir (options : retirer en v1 / règles fournies par lui / jugement du modèle).

## Journal de l'étape 1 (30/11)
- Fait : GPU optionnel (jaune), `ENV_CMDS` découpé, jeton HF réel, `/api/data` + suppression, menu Données, collecte (journal, paliers, mémoire, textes réels), plafond de taille page 3, option Optuna (config), projet vierge (clés v2/v3).
- Reste (étapes 2–4) : téléchargement réel des modèles, annoterTextes, generereDataIA, créerModèles (scikit-learn / PyTorch / Optuna), testerArchitecture, état partagé des modèles/architectures sur l'instance, verrou GPU sur l'instance.
- Lignes > 100 caractères restantes dans server.py : 3 (légèrement au-dessus, héritées).

## Journal — étape 2a (Ollama, modèles réels, vitesse réelle)
- Accueil → Installation : nouvelle étape « Ollama installé » (script officiel, `sudo -n`) ; le jeton
  Hugging Face devient **facultatif** (n'empêche plus « Instance prête »).
- « Modèles téléchargés » : vrai téléchargement (précision auto avec repli q8 → défaut), suppression
  des modèles du catalogue qui ne sont plus utilisés, progression réelle. CPU seul → toujours q4.
- Page 3 « Mesurer sur ma machine » : vraie mesure (128 jetons, jetons/s, part GPU) ; exige seulement
  Ollama + environnement, et ne mesure que les modèles déjà téléchargés. Facteur = mesuré / estimé.
- Testé avec faux Ollama + navigateur (repli q8, erreur tag inexistant, suppression, mesure).
- À vérifier en 2b sur la vraie instance : prise en charge des logprobs (D20) par la version d'Ollama.
- **Validé par l'utilisateur (30/11)** : D24 jeton HF facultatif « si nécessaire » (n'est demandé que si un
  modèle l'exige) ; D25 benchmark sans exiger tous les modèles ; D26 facteur de vitesse = mesuré / estimé.
- **D27 (30/11)** Aucun critère « étiquettes incohérentes » en v1 : on ne retire ni ne corrige rien ;
  une étiquette « mal rangée » reste, car statistiquement comparable à sa classe. (Q2 close.)
- **D28** Annotation : échantillon de test en **proportion** (ex. 1 % des textes, réglable) ET possibilité
  d'annoter l'ensemble ; tirage aléatoire reproductible.

## Journal — étape 2b-1 (annotation réelle)
- Script `annoterTextes.py` : échantillon par hachage (id+graine) = proportion `--fraction` (D28),
  pré-filtre doublons/<10 mots/HTML (le contrôle « langue » est retiré : déjà fait à la collecte),
  sortie JSON contrainte, confiance lue dans les logprobs, double annotation (accord obligatoire),
  reprise automatique, aucun critère d'incohérence (D27). Fichiers : `data/annot/<l>/annot.jsonl`
  (une clé par axe + `conf_<axe>` + `side`), travail dans `work/`, rapport dans `state/annot_<l>.json`.
- **D29** « Mis de côté » = désaccord des 2 modèles, réponse « autre », ou confiance < seuil (si
  « Mettre de côté ») : le texte reste dans le fichier avec `side: true` ; preparerData le traite
  comme non étiqueté. Rien n'est supprimé.
- **D30** Contrôle qualité calculé sur les vraies mesures (accord, classe vide, % mis de côté, % « autre »).
  Retirés car non mesurables ou contraires à D27 : « étiquettes incohérentes », « stabilité », « textes trop
  courts » (le pré-filtre les écarte). La « précision à la main » reste « non mesurée » jusqu'à 2b-2.
- **D31** Temperature (0) et taille de lot retirées de la page (non utilisées, annotation texte par texte).
- À faire 2b-2 : vérification/correction à la main réelle (texte + stockage des corrections, exemples
  réinjectés dans la consigne), annotation de tout le corpus après validation du test.
- **D32** Pré-filtre : le contrôle de langue est retiré (déjà fait à la collecte) — à confirmer.

## Journal — étape 2b-2 (vérification / correction à la main)
- **D33** Corrections stockées sur l'instance dans `data/annot/<l>/work/corrections.json`
  `{id: {ok, lab:{axe:classe}, text}}` ; elles remplacent l'étiquette du modèle (le texte n'est plus « mis de
  côté ») dans `annot.jsonl`, et survivent à une ré-annotation.
- **D34** Les textes corrigés à la main (max 6, tronqués à 400 car.) sont ajoutés à la consigne comme exemples
  à la prochaine annotation. La précision vérifiée = textes validés sans changement / textes vérifiés (≥ 4).
- **D35** Textes proposés à la relecture : tirage reproductible parmi les textes annotés (y compris « mis de
  côté », utiles à relire), 12 par série.

## Journal — étape 2c (génération des textes IA)
- **D36** Découpage entraînement/validation/test = **règle fixe par hachage de l'id** (module `common.py`,
  fonction `split_of(id)`), utilisée dès l'étape 3 (sources) ET reprise par l'étape 4. Pas de fichier.
- **D37** Textes sources (début à continuer, réécriture, 3 inspirations) = textes humains **annotés et non
  « mis de côté »** ; le texte IA associé hérite de leurs étiquettes (type, ton…).
- **D38** Humanisation : un 2e modèle (≠ générateur) réécrit « comme une personne ordinaire : tournures
  simples, légères irrégularités, sans changer le sens ni la longueur ».
- **D39** Fuite évitée sans fichier : la règle est `common.split_key(id, train=70, seed=42)`. À l'étape 3,
  les sources d'un texte IA viennent toutes du même jeu, et l'id du texte IA est choisi (suffixe) pour tomber
  dans ce même jeu. Limite : si l'étape 4 change la part d'entraînement (70 %) ou la graine, cette garantie
  n'est plus exacte → l'étape 4 devra le signaler. m1/m3 : texte IA = continuation seule / réécriture
  (le début humain n'est pas recopié dans le texte IA).
- **D40** Page 3 : la « conformité » est mesurée sur un échantillon (300 textes max) ré-annoté par l'annotateur
  qui n'est pas de la famille du générateur ; la méthode libre (m5) est annotée en entier à la génération
  (sinon elle n'aurait pas d'étiquette). Le bloc « Écart Qwen/Gemma » simulé est remplacé par la longueur
  moyenne des textes IA par méthode, comparée aux humains (alerte > 25 %).
- **D41** Humaniseur = dernier modèle sélectionné (≠ générateur des textes réécrits) ; il faut ≥ 2 modèles.
- Fichiers IA : `data/ia/<l>/<modèle>_<méthode>.jsonl` (id, text, pair_id, sources, generator, family,
  method, words, une clé par axe ; m5 : annotator, side) ; `humanise_<modèle>.jsonl` (method=humanise).
- **D39 (révisé, validé le 01/12)** « Continuer » : le texte IA contient l'**intégralité** (début humain + suite
  IA). Le début est limité à 1/5 du texte source (60 mots max) et la suite IA doit faire au moins 3/4 du
  total, sinon le texte est ignoré (compté « ignoré »). Colonne `human_words` pour tracer la part humaine.
  Réécriture (m3) : texte entièrement IA. Validé aussi : D36, D37, D38 (humanisation) et D40/D41.

## Journal — étape 3 (créerModèles)
- **D42 (validé 01/12)** Moteur = scikit-learn (CART, forêt, boosting, régression logistique) + PyTorch (MLP) +
  Optuna. Confirme D7.
- **D43 (validé)** Pas de fine-tuning de modèles de langage en v1 (ni jeton Hugging Face pour ça).
- **D44 (validé)** Sans GPU, les modèles PyTorch sont autorisés : avertissement jaune + durée estimée.
- **D45 (validé)** Variables du modèle = **vraies colonnes** de `data/final/<l>/meta.json` (groupées par famille,
  libellé lisible déduit du nom) ; il faut avoir lancé la préparation avant de créer un modèle.
- **D46 (validé)** Famille « Perplexité » grisée « bientôt disponible » en v1.
- **D47 (validé, formulation libre : « option permettant de choisir »)** Empilement : l'utilisateur **choisit** la
  méthode par modèle final : validation croisée 5 plis (défaut) · prédiction directe (rapide, biaisée) ·
  entraînement sur le jeu de validation.
- **3a (script)** `creerModeles.py` + `modelutil.py` : un modèle = dossier `models/<id>/<version>/` (spec.json,
  model.joblib ou model.pt+scaler.joblib, metrics.json) ; état `state/train_<id>_<l>.json` (courbes en direct,
  essais Optuna, métriques). Serveur : étape `train`, `GET /api/trained`, `POST /api/trained/delete`.
- **D48** Courbes : arbre = par profondeur ; forêt = par nombre d'arbres ; boosting = par itération ; MLP = par
  époque ; régression logistique = un seul point. Mesurées sur ≤ 20 000 textes.
- **D49** Optuna optimise le score choisi sur le jeu de **validation** (jamais le jeu de test) puis le modèle est
  réentraîné avec les meilleurs réglages ; les réglages retenus sont enregistrés dans la fiche.
- **D50 (révisé, validé 01/12)** Ids de modèles en **camelCase sans accent** (`modeleDetectionParStatistiques`),
  regex `^[a-z][A-Za-z0-9]{1,59}$` ; le nom affiché garde les accents. D48 et D49 validées.
- **D51 (validé 01/12)** Onglet Entraîner : courbes **réelles** (époque/étape), perte par lot et 6 poids réellement
  enregistrés (MLP), réseau dessiné avec les **vrais poids** après l'entraînement, bouton « Exemple » = vraie
  passe avant sur un vrai texte. Le « pas à pas » animé (avant/arrière) est **retiré**.
- **D52 (validé)** Méthode « Fine-tuning » : **grisée « bientôt disponible »** dans la liste.
- **3b-0 (instance)** `creerModeles.py` écrit aussi `viz.json` (poids réels des 12 premiers nœuds par couche, perte par
  lot, 6 poids suivis, arbre CART sur 3 niveaux, importances des variables) ; `exemple.py` = vraie passe avant +
  contributions par « occlusion » de groupes d'entrées. Serveur : `/api/columns`, `/api/models/viz`,
  `/api/models/exemple`.

## Étape 3b — page Modèles branchée sur l'entraînement réel
- **D53** Le « Premier avis rapide » (estimation simulée) est supprimé : l'entraînement réel est assez rapide sur de petits jeux, et plus aucun chiffre n'est inventé.
- **D54** Les sorties d'un modèle viennent des classes de l'annotation (choix « Humain / IA » ou un axe) : plus de sorties « personnalisées » libres (le script a besoin d'une colonne cible réelle).
- **D55** Le modèle enregistré est celui de la **dernière** étape (pas la meilleure). Le diagnostic le dit et propose de réentraîner en s'arrêtant à la meilleure étape (ancienne promesse « on garde les meilleurs poids » retirée : elle était fausse).
- **D56** L'optimiseur du réseau est Adam (seul proposé) ; le choix SGD/RMSprop de la maquette est retiré.
- **D57** « Essayer automatiquement » de la maquette est retiré ; la recherche automatique réelle = option Optuna. Les essais Optuna s'affichent dans un tableau.
- **D58** L'historique des essais est alimenté par les vrais entraînements (relus depuis l'instance) ; la bibliothèque démarre vide, sans modèle de démonstration.
- **D59** Les courbes, essais et métriques sont aussi conservés dans viz.json (par version) : on peut les revoir après rechargement.
- **D60** Pas de GPU + réseau PyTorch : encadré jaune avec durée estimée (grossière) ; un seul entraînement à la fois.
- **D53–D60 validées par l'utilisateur** (2 déc.).

## Étape 4 — testerArchitecture (décisions validées 2 déc.)
- **D61** Modèles, architectures, historiques d'essais et résultats de tests sont stockés **sur l'instance** (`~/veria/project/`), partagés par tout le groupe ; le navigateur n'en garde qu'une copie de travail.
- **D62** « Entraîner l'architecture » = un script sur l'instance qui enchaîne les modèles étage par étage (empilement D47) ; il continue si la page est fermée.
- **D63** Test de fiabilité : tous les textes de test de chaque situation (plafond 20 000 par situation).
- **D64 (révisé, validé)** Aucune architecture de départ : un seul bouton « + Nouvelle architecture » (numérotée automatiquement) et un bouton « Renommer ».
- **D65** 4a : projet partagé = `~/veria/project/project.json` (rev + données) ; écriture refusée si quelqu'un a modifié entre-temps (la version de l'autre est rechargée, une copie locale est gardée dans le navigateur).
- **D66** 4b : `entrainerArchitecture.py` ; un modèle déjà entraîné (même id + version) est réutilisé. 4c : `testerArchitecture.py` ; « générateur jamais vu » = test_heldout hors « humanise », « IA reformulée » = test_heldout « humanise », humains = test standard ; situations sans données = « non testée » avec la raison.
- **D67 (révisé, validé)** Le découpage (part d'entraînement, graine) se règle à l'étape 3 (Textes IA, « Découpage »), verrouillé dès que des textes IA existent ; la page 4 reprend ces valeurs en lecture seule ; generereDataIA.py reçoit `split` dans son plan.
- **À faire (hors étape 4)** : le panneau « comparaison humain / IA » de nettoyage.html est encore simulé ; « Premier avis », perplexité, fine-tuning, vérification sur un vrai Ollama / OVH.
- **D68** Panneau « Comparer humains et IA » (page 4) = chiffres réels (`comparerHumainIA.py`). Le curseur « Après équilibrage » (impossible à simuler honnêtement) est remplacé par le choix de données : « Avant préparation » (textes annotés + textes IA, IA humanisée exclue) ou « Jeu final préparé » (échantillon ≤ 70 000 textes par fichier, rangs moyens des variables). Le jeu final contient toutes les étiquettes actives (voir D69).
- **D69** Préparation généralisée : `--axes` (toutes les étiquettes actives sont gardées dans le jeu final) et `--bal-axes` (cases à cocher sous « Équilibrer », au moins une) ; une étiquette absente d'un texte = « inconnu ». Les modèles peuvent donc prédire n'importe quel axe. Noms réservés ignorés (id, text, label, generator, family, method…).
- **D70** Compteurs réels : « Récupéré », « Textes annotés », « Textes générés » affichent ce qui est déjà stocké sur l'instance (lu via /api/data) quand aucun travail ne tourne.
- **D71** Taille cible humaine : augmenter la cible COMPLÈTE le corpus (reprise, mêmes filtres) ; si les filtres changent, on repart de zéro ; une cible plus petite que l'existant ne supprime rien (le front le dit au lieu de lancer). Option « réduire » proposée à l'utilisateur, non implémentée.
- **D72** Robustesse : l'état gardé dans le navigateur est réparé au chargement (store.js) ; bouton « Réparer l'affichage » si une page plante ; le formulaire de connexion n'est plus redessiné quand rien n'a changé (les champs ne s'effacent plus).
- **D73** Répartition/longueur des textes humains : plus de valeurs fictives ni de rapport d'une autre langue ; longueurs mesurées sur TOUS les textes analysés (avant : seulement ceux non mis de côté, donc biaisé). Annotateurs : même catalogue que les générateurs, 2 maximum.
- **D74** Bouton « Réduire à la cible » (page 1, choix validé) : `recupDataHumain.py --reduire` tronque le corpus aux premiers textes, après confirmation ; une relance ultérieure reprend sans doublon.
- **D75** Aperçu des textes récupérés : vrais textes lus sur l'instance (`/api/humains/apercu`), message vide tant que rien n'est récupéré.
- **D76** Étiquettes personnalisées : 3 champs distincts (consigne pour l'annotateur = `label`, nom de variable = `id` non modifiable après création, classes). Switch par étiquette « Autoriser autre » (`other`, défaut oui) : sans « autre », il n'est ni dans le schéma JSON ni dans la consigne.
- **D77** (revu) Mode debug uniquement à la collecte (page 1) : 300 textes valides, un sur 10 pour la variété (`--max-textes 300 --pas 10`). Aucune option debug ailleurs : l'annotation « tout le corpus » prend ces 300 textes et la génération IA applique le même ratio. Reprise normale ensuite sans doublon.
- **D78** Serveur : en-tête no-cache sur les pages (après une mise à jour, plus d'ancienne page gardée par le navigateur).
- **D79** PyTorch : installé automatiquement au premier entraînement/test s'il manque (environnements créés avant son ajout), sans refaire l'environnement.
- **D80** Réactivité : envoi des scripts à OVH seulement s'ils ont changé (empreintes md5), caches courts côté serveur (états 1 s, jobs 1 s, données 8 s), sondage du verrou GPU toutes les 3 s, retour immédiat au clic (bouton grisé, curseur, message).
- **D82** Mode local (page Connexion) : bouton « Utiliser cet ordinateur » ; sous Windows via WSL2 (Ubuntu) tenu éveillé, sous Linux/macOS via bash. Les mêmes scripts, jobs et dossiers `~/veria` que sur OVH ; commandes passées en base64 (pas de souci de guillemets Windows). Limites : WSL2 doit être installé ; `sudo` sans mot de passe nécessaire pour apt ; CPU = très lent pour LLM.
- **D81** Modèle en direct : la boucle PyTorch écrit toutes les ~1,5 s un instantané des poids réels (`live` dans l'état d'entraînement, y compris à chaque essai Optuna) ; la page redessine le réseau, la perte et les 6 poids suivis en direct. Avant le lancement : aperçu de la structure (réseau sans poids, squelette d'arbre).
- **D83** Installations (Ollama / environnement / modèles) : l'état de suivi vit en mémoire de la page (la barre ne disparaît plus aux redessins), vraie progression (`@@PCT` dans le journal), reprise du suivi après rechargement, erreur affichée dans un cadre persistant avec les dernières lignes du journal ; Ollama : installe curl/zstd/pciutils/lshw si absents (Ubuntu WSL neuf). Messages « OVH » rendus neutres.
- **D84** Mode local Windows : la distribution WSL est choisie explicitement (la première « Ubuntu* » de `wsl -l -q`) et affichée dans la connexion, au lieu de la distribution par défaut.
- **D85** Lancement d'un job : vérifie que le processus a bien démarré (sinon erreur lisible avec la réponse de la machine) ; « Tester la connexion » en mode local affiche utilisateur, dossier, sudo, Internet et ~/veria.
