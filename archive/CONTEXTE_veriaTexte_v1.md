# VERIA — contexte du projet et contrat interface ↔ scripts

Ce fichier résume tout ce qui a été compris du projet et sert à écrire les scripts Python pour qu'ils se branchent directement sur l'interface web (dossier `maquette/`). Les points marqués **[À CONFIRMER]** sont des hypothèses. Les décisions déjà validées avec l'utilisateur sont regroupées au §9.

---

## 1. Objectif et contraintes

- Construire **VERIA** (« L'IA n'a plus de secret. »), un **détecteur de textes générés par IA** (humain vs IA). Projet étudiant : pas de sécurité maximale. L'utilisateur débute : **interface très simple** (réglages recommandés, explications en français, lexique, mode simple).
- Exécution sur une **instance OVH avec GPU** (génération, annotation, fine-tuning). **Uniquement des modèles locaux pour l'instant** (aucun appel à une API externe de LLM). L'**interface tourne sur le PC de l'utilisateur** et peut être partagée avec son groupe ; l'**état du projet doit vivre sur l'instance** (voir §6bis).
- **Humain** : ~**10 Go de texte par langue** (confirmé), FineWeb 2 **antérieur à 2021**. **IA** : texte généré en local avec **Qwen** et **Gemma**.
- **Un corpus par langue** ; la **langue par défaut est toujours le français** (public cible de départ : « français pur »).
- Modèles : surtout des **MLP** sur variables calculées, et du **fine-tuning** de transformers.
- Direction artistique VERIA (fond bleu nuit, dégradé bleu→violet, cadre « scan » en coins). Mode **nuit** par défaut, mode **jour** en variante.

## 2. Les scripts (et leur page) — ordre du pipeline

| # | Script | Rôle | Page |
|---|--------|------|------|
| 1 | `recupDataHumain` | Récupère les textes humains (FineWeb 2, avant 2021), par langue | `donnees-humaines.html` |
| 2 | `annoterTextes` | **Analyse** un échantillon de textes humains : étiquettes (type, ton…) + distribution des longueurs | `annotation.html` |
| 3 | `generereDataIA` | Génère les textes IA **guidés par l'analyse** (Qwen / Gemma), puis les ré-annote | `generation-ia.html` |
| 4 | `preparerData` *(« Data » sans s : data est déjà le pluriel de datum)* | Prépare : équilibre, découpe train/val/test, calcule les caractéristiques, compare humains vs IA | `nettoyage.html` |
| 5 | `créerModèles` | Crée / entraîne UN modèle à la fois (dans un contexte d'architecture si besoin) | `modeles.html` |
| 6 | `testerArchitecture` | Teste la fiabilité d'une architecture entière | `architectures.html` |

Accueil (`index.html`) : **schéma d'avancement** (chaîne cliquable) par langue + corpus par langue, machine, activité, architectures.
Ordre : humains → **analyse/annotation** → **textes IA** → préparation & caractéristiques → modèles → architectures → tests → « détecteur prêt ».
**Raison de l'ordre** : pour faire écrire à l'IA des textes semblables aux vrais, il faut d'abord analyser les vrais textes (types, tons, longueurs).

### 2.1 `recupDataHumain`
Langues (liste), taille cible **par langue** (Go), date limite (défaut 2021-01-01), longueur min/max (mots), score de qualité minimal, dossier de sortie. À vérifier : l'anglais est dans FineWeb, pas FineWeb 2 **[À CONFIRMER]** ; le champ de date permet-il le filtre « avant 2021 » ?

### 2.2 `annoterTextes` — Analyse & annotation des textes humains
**But** : (a) connaître la répartition des textes humains (types, tons, … et **longueur**) pour que l'étape 3 la reproduise ; (b) obtenir des textes étiquetés pour entraîner les modèles « type » et « ton ». Un LLM lit un texte et répond en JSON, p. ex. `{"type":"forum","ton":"familier"}` avec une confiance par champ.
Principes :
1. **Ne traite que les textes humains** (les textes IA n'existent pas encore). Les textes IA sont ré-annotés à l'étape 3 (§2.3).
2. **Échantillon par défaut** (50 000 textes) : les petits modèles apprennent dessus puis étiquettent tout le reste ; « tout le corpus » reste possible mais très long.
3. **Pré-filtre léger avant le tirage** (doublons exacts, langue, < 10 mots, HTML/liens seuls) pour que doublons et spam ne faussent pas la répartition. Affiché **uniquement en mode avancé** (classe `adv`). Ce n'est pas le vrai nettoyage (étape 4).
4. **Étiquettes (`axes`) modifiables** : ajouter une classe ou une étiquette la rend aussi **générable à l'étape 3**. Si l'annotation est déjà faite, il faut **ré-annoter** : l'interface signale quand la signature des étiquettes a changé depuis l'analyse (`pipe[lang].annot.sig`).
5. **Analyse de longueur** : histogramme (classes de nombre de mots), moyenne, médiane ; sert à tirer la longueur cible des textes IA.
Réglages envoyés : annotateurs actifs (Qwen/Gemma + version, 1 ou 2 ; **2 = double annotation**, étiquette gardée seulement si les deux sont d'accord), précision mémoire, langue, mode (`sample` + N ou `all`), pré-filtre (4 options), **étiquettes actives**, analyse de longueur, « si l'IA hésite » (`drop`/`best`), **confiance minimale** (défaut 70 %), température (0), lot.
Consigne générée à partir des étiquettes actives (les exemples corrigés à la main y sont ajoutés) :
```
Tu es un annotateur de textes. Lis le texte, puis réponds uniquement par un objet JSON.
- type : article | forum | blog | e-mail | avis | dissertation
- ton : formel | familier | neutre
Pour chaque champ, ajoute une confiance entre 0 et 1.
Si aucune classe ne convient, réponds "autre".
```
Sorties : `data/annotations/<langue>/labels.parquet` (`text_id`, `corpus`, une colonne par étiquette + `<étiquette>_conf`, `annotateur`, `kept`) et **`data/annotations/<langue>/analysis.json`** (lu par `generereDataIA`) :
```json
{"language":"fr","n_texts":50000,
 "distributions":{"type":{"article":0.27,"forum":0.24,"blog":0.19,"e-mail":0.08,"avis":0.15,"dissertation":0.07},"ton":{"formel":0.31,"familier":0.36,"neutre":0.33}},
 "length":{"bins":["<50","50-100","100-200","200-400","400-800",">800"],"share":[0.14,0.21,0.27,0.22,0.12,0.04],"mean":231,"median":158}}
```
**Contrôle qualité (refait)** : pas de verdict « tout ou rien ».
- ~8 critères, chacun **bloquant** ou **avertissement**, avec valeur et seuil. Bloquants : précision vérifiée à la main ≥ 85 %, accord Qwen/Gemma ≥ 85 % (si double annotation), aucune classe quasi vide. Avertissements : part de textes « incertains » ≤ 10 %, réponses « autre » ≤ 8 %, stabilité entre deux moitiés ≤ 3 pts, étiquettes incohérentes ≤ 5 %, textes trop courts ≤ 3 %.
- **Score global /100** (bloquants pondérés ×3, crédit partiel) et **verdict à 3 niveaux** : *Bon* / *Acceptable avec réserves* (un avertissement raté) / *À corriger* (un bloquant raté).
- Un texte sous le seuil de confiance est **« incertain »** : mis de côté, pas déclaré faux.
- Si le verdict n'est pas *Bon*, solutions proposées dans l'ordre : relever le seuil de confiance ; ne garder que les accords Qwen+Gemma ; tester une consigne corrigée sur 200 textes ; passer à un annotateur plus gros ; **dernier recours** : corriger à la main (~100 textes, qui deviennent des exemples dans la consigne).
- **Panneau de vérification / correction manuelle** : un texte à la fois, **barre d'étiquettes collante** (toujours visible), raccourcis 1–9 / Entrée / flèches, étiquette proposée par l'IA signalée, liste des textes ; ça sert aussi à l'annotation manuelle. Les modèles « type »/« ton » restent mesurés **contre des étiquettes de LLM**, pas une vérité absolue.

### 2.3 `generereDataIA`
La page tient en **3 onglets** (le suivi en direct reste à droite) : ① Modèles · ② Méthodes · ③ Quantité & récapitulatif.

**① Modèles (catalogue local, cases à cocher, plusieurs de chaque famille possibles).** Catalogue de départ (`V.LLMS`, 23 entrées, **tailles et licences [À CONFIRMER] au moment du téléchargement**) : Qwen 3 (4/8/14B), Qwen 3.5 (0,8/2/4/9B), Qwen 3.6 (27B, 35B-A3B MoE), Gemma 3 (4/12/27B), Gemma 4 (E4B, 12B, 26B MoE, 31B), Llama 3.2 3B, Llama 3.1 8B, Mistral Nemo 12B, Mistral Small 24B, Phi-4 14B, SmolLM2 360M, GPT-2 124M. Un modèle qui ne tient pas dans le GPU (24 Go, à la précision choisie : 16/8/4 bits) est grisé. Indicateurs par modèle :
- **Jetons/s** ≈ `min(60000, 20000 / Md_actifs)` (×1,2 en 8 bits, ×1,4 en 4 bits) — estimation, remplacée par le **benchmark rapide** (bouton « Mesurer sur ma machine », 1 minute par modèle) ;
- **Textes/min** = jetons/s × 60 / (mots moyens × 1,5 jeton/mot × facteur de consigne). Les mots moyens viennent de l'analyse de la page 2 (`LEN.mean`, 231 mots dans la maquette) ; facteur de consigne : 1,1 sujet guidé, 1,15 continuer, 1,5 combinaisons (3 textes lus), 1,9 réécriture ;
- **Mémoire GPU** ≈ paramètres totaux (Md) × octets/paramètre × 1,2 (les modèles MoE comptent leurs paramètres **totaux**) ; les modèles sont chargés **l'un après l'autre** : on vérifie la VRAM modèle par modèle ;
- **Qualité rédactionnelle 1–10, indicatif** : `1 + 9·(log10(P·1e9) − 6,7)/(12,3 − 6,7)` + petit bonus de génération, borné à 1–9,5 (P = paramètres ; MoE : √(total·actifs)). 1 ≈ quelques millions de paramètres, 10 ≈ les meilleurs modèles grand public. **Aucun classement public ne mesure l'écriture de textes de type forum/blog** (les classements existants mesurent le raisonnement, le code ou les préférences de chat) : l'indice est donc **éditorial** et affiché comme tel. Il sera **remplacé par des mesures** via le benchmark rapide (200 textes par modèle : conformité à la consigne après ré-annotation, écart de longueur, répétitions, taux de recopie).
- **Récapitulatif sous la liste** : débit mélangé (textes/min pondéré : 1 / Σ(part_i / débit_i)), durée, qualité moyenne pondérée, VRAM max, familles, et **alertes de diversité** : un seul modèle ; une seule famille ; > 30 % des textes issus de modèles de qualité < 4 ; mode « réflexion » (désactivé).
- **Répartition entre N modèles** : curseurs liés (somme = 100 %), boutons « égale » et « proportionnelle à la vitesse ». Mélanger plusieurs modèles/familles aide à reconnaître d'autres IA.

**② Méthodes** (cartes cochables, parts liées = 100 %) :
1. *Continuer un début de texte humain* (paires) · 2. *Sujet guidé par l'analyse* · 3. *Réécrire un texte humain* (paires, décochée) · 4. **Combinaison de 3, guidée** · 5. **Combinaison de 3, libre**. Défaut : 30 / 30 / 0 / 20 / 20.
Prompts (en français ; `{nb_mots}` vient de la distribution de longueur humaine, **y compris pour la version libre**) :
```
Guidée : Tu es un rédacteur. Voici trois textes écrits par des personnes réelles ; ils servent uniquement d'inspiration pour le style et les idées.
<texte_1>…</texte_1> <texte_2>…</texte_2> <texte_3>…</texte_3>
Écris un NOUVEAU texte de type « {type} », d'environ {nb_mots} mots, sur le thème « {thème} », avec un ton {ton}.
Règles : ne recopie aucune phrase des trois textes, ne les cite pas, pas de titre ni de commentaire. Réponds uniquement par le texte, en {langue}.
Libre : mêmes trois textes, puis « Écris un NOUVEAU texte d'environ {nb_mots} mots qui pourrait appartenir au même genre d'écrits. Choisis librement le type, le thème et le ton. » + mêmes règles.
```
- Les 3 sources viennent de l'**échantillon annoté**, du **même type** par défaut (option avancée : mélanger). **Anti-fuite** : attribuer train/val/test aux textes humains **avant** la génération (hash stable de l'identifiant) et tirer les 3 sources **dans le même découpage** que le texte généré.
- **Contrôle de recopie** au nettoyage (§2.4) : recouvrement de n-grammes (par ex. 8-grammes) entre texte généré et sources ; au-delà d'un seuil, texte écarté.
- **Échantillonnage** (`V.llmSampling`, **[À CONFIRMER] dans les fiches officielles au moment du script**) : Gemma ≈ température 1,0, top-p 0,95, top-k 64 (valeurs recommandées pour Gemma 4) ; Qwen ≈ 0,7 / 0,8 / 20 sans réflexion, 0,9 en méthode libre ; autres ≈ 0,7 (guidée) / 0,9 (libre), top-p 0,95. **1,0 n'est pas trop élevé pour Gemma, même en libre ; pour les autres modèles on reste ≤ 0,9–1,0, et ≤ 0,8 sous 2 Md de paramètres** (au-delà, textes incohérents). **Désactiver le mode réflexion de Qwen** pour générer. Température réglable par méthode et par modèle en mode avancé.
- Paires (méthodes 1 et 3) : à garder du même côté au découpage (§2.4).

**③ Quantité & récapitulatif.** Langue ; « suivre la répartition humaine » (types, tons lus dans `analysis.json`) ou types manuels ; longueur calquée sur les humains ; **unité = nombre de textes** (ratio × textes humains, défaut 1,2, ou nombre précis ; ~4,2 ko/texte indicatif) ; jeu « IA humanisée » optionnel (10 000, réservé au test). Récapitulatif méthodes × modèles, durée, **coût estimé = durée × €/h** (tarif modifiable sur l'accueil, exemple fictif 1,5 €/h) et rappel de la mise en veille automatique si activée. Lancement **grisé** si : aucun modèle, aucune méthode, analyse de la langue non faite (si on suit les humains), pas de textes humains, quantités invalides, **GPU occupé** ou **non connecté** (§6bis).
- Par texte, garder : `text_id`, modèle, famille, méthode, `source_text_ids` (paires / combinaisons), types/tons **demandés**, longueur cible, découpage de la source.
- **Conformité après génération (ré-annotation)** : **Qwen annote tout sauf ses propres textes, que Gemma annote**. Sorties : taux « consigne demandée vs étiquette détectée » (méthode libre : on compare la répartition obtenue à la répartition humaine) ; **écart d'annotateur** sur un échantillon annoté par les deux (alerte > 3 points).
- Volumétrie : 10 Go ≈ 2,4 M de textes humains ; générer autant en IA peut prendre **plusieurs jours**. L'utilisateur **ne mettra pas l'instance en veille** pendant les longs calculs : la veille est une information, pas un mode de fonctionnement.

### 2.4 `preparerData` — page « Préparation & caractéristiques »
*(ancien nom : nettoyerEtMettreEnFormeDatas / « Nettoyage et mise en forme », devenu faux : la page calcule aussi des statistiques, et l'essentiel du nettoyage des textes humains est déjà fait aux étapes 1–2.)*
**Opération « recopie »** (`copy`) : certaines opérations peuvent simplement recopier les données sans les modifier. Le générateur mis de côté pour le test final se choisit parmi les générateurs de la page 3 (`V.gen`). Étape bloquée tant que l'environnement n'est pas installé (`data-need="env"`).
**Comparateur humains vs IA** (colonne de droite, `#cmpCard`) : choix de la dimension de comparaison — **axes d'analyse de la page 2 (liste dynamique : type, ton… tout axe ajouté ou retiré page 2 apparaît)**, longueur des textes, générateur, méthode — et affichage de deux distributions superposées (humain / IA) avec écart par catégorie ; option « rééquilibrer » (`#cmpBal`). Sert à repérer un biais avant l'entraînement. Le script devra écrire `data/pret/<langue>/compare.json` : `{"dim":"axe|longueur|generateur|methode","bins":[{"label","humain","ia"}]}`.
Opérations (interrupteurs ; **seules les opérations cochées s'appliquent**) : doublons exacts, quasi-doublons, longueur, vérification de langue, retrait HTML/liens/e-mails, normalisation, **équilibrage humain/IA par type et par ton** (inclut l'équilibrage au total, qui se grise) , équilibrage au total. Découpage train/val/test (70/15/15), graine, **générateur mis de côté pour le test final**, **« garder ensemble un texte humain et ses réécritures IA »** (case avancée, activée : évite la fuite train→test via les paires de l'étape 3), jeu « IA humanisée » exclu de l'entraînement. Rapporte le nombre de textes retirés **à chaque étape** (entonnoir, proportions bornées à 100 %).
**Caractéristiques à calculer** (familles de variables) ; en mode avancé, la liste des indicateurs de chaque famille (la maquette montre 4 indicateurs puis « Pas disponible dans la maquette ») ; la même liste est utilisée dans la page Modèles (choix des variables une à une). La famille « ton » s'appelle **« Indices de registre »** (ne pas la confondre avec l'étiquette d'annotation « ton »).

### 2.5 `créerModèles`
**Familles de méthodes** (`m.kind`, `V.KINDS`) — toutes « variables → probabilité humain/IA », donc **interchangeables** dans une architecture (une sortie d'arbre ou de forêt peut alimenter un MLP, et inversement ; la sortie est une probabilité, pas forcément un softmax au sens strict, mais un MLP binaire en sort un) :
| `kind` | Texte affiché | Hyperparamètres (`m.tp`) |
|---|---|---|
| `mlp` | « Réseau de neurones : des couches de petits calculs enchaînés qui ajustent leurs poids lot après lot » | couches, neurones, dropout, L2… |
| `cart` | « Arbre de décision : une suite de questions oui/non sur les variables qui évolue au fil des lots (il pousse) » | `maxDepth` 6, `minLeaf` 20 |
| `forest` | « Forêt aléatoire : plusieurs arbres qui votent » | `nTrees` 200, `maxDepth` 12, `minLeaf` 5 |
| `boost` | « Boosting (arbres en série) : chaque arbre corrige les erreurs des précédents » | `nTrees` 300, `maxDepth` 5, `minLeaf` 20, `lr` 0,1 |
| `logreg` | « Régression logistique : une somme pondérée des variables, la plus simple » | `C` 1 |
| `finetune` | transformer affiné (pas de variables calculées) | modèle de base, taux, époques, LoRA |
`V.varBased(m)` = `kind ≠ finetune`. **Règle de la page : toujours visualisable** — MLP (réseau + poids qui bougent) et CART (arbre qui pousse, `treeSvg`/`treeView`) ont une vraie visualisation ; forêt / boosting / régression logistique ont une version simplifiée (nombre d'arbres, courbes) ; l'étiquette « Époque » devient « Étape » pour les arbres. Ajout recommandé : **TF-IDF + régression logistique** (baseline texte brut) et **CamemBERT / XLM-R** pour le fine-tuning **[À CONFIRMER]**.
**Équivalences pour le diagnostic** (`V.capEq` « paramètres équivalents » : cart/forêt = feuilles×40 ; boosting = arbres×feuilles×lr×8 ; logreg = max(2000, entrées×k)) ; `V.steps` (cart = profondeur max, forêt 12, boosting 20, logreg 12) ; `V.hpFor` traduit un arbre en hyperparamètres du simulateur de courbes ; solutions propres aux arbres (`V.treeSolutions`) — surapprentissage : arrêter à la meilleure étape, `minLeaf`×3, profondeur −3, `lr`/2, passer à une forêt, plus de données ; sous-apprentissage : profondeur +2, arbres ×2, `minLeaf`/2 ; régression logistique : C×5 ou passer à un arbre. Les arbres s'entraînent **sur CPU** : ils ne prennent **pas** le verrou GPU (§6ter). Un essai de l'historique garde `kind` et `tp`. **Calibration** : les probabilités d'arbres/forêts sont souvent mal calibrées → prévoir une calibration (Platt / isotonique) avant de les donner à un autre modèle, et des **prédictions hors-plis (out-of-fold) ou OOB** pour les entrées amont (§4). Modèles de départ de la maquette : `m_cart`, `m_forest`, `m_gbm`, `m_final_gbm` ; architecture `a_C` (modèle final de type boosting sur des sorties amont).
Un modèle à la fois : lit la **fiche du modèle** (§3) **et le contexte d'architecture** s'il reçoit des sorties amont, entraîne, émet les métriques (§6), enregistre poids + `status`/`acc` (ou `tr` de l'architecture, §4). Réglages MLP : optimiseur (Adam/SGD/RMSprop), taux d'apprentissage (0,003), lot (32), époques (12), dropout (0,1), **régularisation L2** (0). Fine-tuning : modèle de base, taux (2e-5), époques (3), LoRA.
Fonctions de la page, à alimenter côté script :
- **Premier avis rapide** (éditeur) : mini-entraînement sur ~5 % des données (≈ 15 s) → fourchette de précision, diagnostic (trop petit / correct / surapprentissage) et, si le modèle reçoit des softmax amont, **comparaison « valeurs brutes (toutes les variables) » vs « softmax des modèles amont »**.
- **Contributions** : pour un exemple, part de chaque **famille de variables** et de chaque **entrée softmax amont** dans la décision (méthode suggérée : gradient × entrée, ou ablation par groupe), avec 2ᵉ niveau (un modèle amont → ses propres familles) ; avertissement si une entrée pèse > 60 % (« possible raccourci », p. ex. le type de texte décide seul). MLP uniquement ; explication du calcul, pas une preuve de cause. Format `{"type":"contrib","example_id","pred","items":[{"kind":"family|model","id","share"}]}`.

**Surapprentissage : diagnostic, solutions, historique.** Le **meilleur point d'arrêt est sauvegardé** (poids de la meilleure époque en validation, pas de la dernière). Après chaque entraînement : `diagnose(metrics) → {état, preuves, actions}` avec 4 états :
- `unstable` : perte de validation en dents de scie (écart moyen entre époques > 0,08) **et** taux d'apprentissage > 0,03 ;
- `over` (surapprentissage) : (écart entraînement − validation > 4 points **et** perte de validation remontée de > 0,02 depuis son minimum) **ou** écart > 8 points **ou** (remontée > 0,06 et meilleure époque ≥ 3 époques avant la fin) ;
- `under` : précision de validation < 86 % **et** écart < 3 points (aucune couche cachée ou très peu de paramètres) ;
- `ok` sinon.
Solutions classées par efficacité estimée, chacune applicable en un clic (« Appliquer ») : surapprentissage → arrêter à la meilleure époque · augmenter le dropout (+0,2, max 0,5) · réduire de moitié les neurones · retirer une famille de variables très nombreuse · ajouter L2 0,001 · annoter plus de textes (page 2, sans bouton) ; sous-apprentissage → ajouter des neurones/une couche · plus d'époques · dropout 0 · taux ×3 ; instable → taux ÷10 · lot ×2. **« Essayer automatiquement »** : essai de départ + jusqu'à 3 corrections successives (une solution déjà essayée n'est jamais rejouée), tableau comparatif, bouton « adopter la meilleure configuration » — aperçu du futur programme, qui lancera de vrais entraînements courts. **Réalisme** : les modèles type/ton (~35 000 exemples) surapprennent bien plus vite que les détecteurs humain/IA (~2,36 M) ; le risque dépend du rapport paramètres/exemples, du dropout, du nombre d'époques (`V.simCurves`).
**Historique des essais par modèle** (liste dépliable, `runs[model_id]`) : date, contexte d'architecture, nombre d'entrées, couches, neurones, paramètres, dropout, L2, époques, meilleure époque, précision entraînement/validation, écart, diagnostic, durée ; **tri** par colonne, **filtre** par diagnostic, **comparaison de 2 essais**, « revenir à cette configuration », marquer le meilleur, supprimer, petit nuage « précision vs nombre de paramètres ». Un essai garde sa configuration même si le modèle est modifié ensuite. Si le nombre d'entrées a changé, la restauration le signale. Format d'un essai : `{id,t,ctx,ctxName,nin,hidden:[{n,act}],dropout,l2,epochs,lr,opt,batch,params,trAcc,vaAcc,bestEpoch,diag,gap,dur,best,manual,auto}`.

### 2.6 `testerArchitecture`
Voir §5.

## 3. Modèles, variables et étiquettes

### 3.1 Variables (familles) — 155 au total
`stats` 32 · `ponct` 18 · `ppl` 12 · `burst` 9 · `ton` 40 (« Indices de registre ») · `ngram` 44. Un modèle choisit des familles entières, ou des variables une par une (mode avancé). Identifiant : `famille.index` (ex. `stats.3`).

### 3.2 Fiche d'un modèle = **définition réutilisable**
Nom (unique), langue, **rôle** (`detector` / `final`), **méthode** (`mlp` / `finetune`), **variables d'entrée**, **sorties**, **couches**. **Une fiche ne contient plus de liens vers d'autres modèles** : ceux-ci appartiennent à l'architecture (§4), donc un même modèle peut servir dans plusieurs architectures avec des entrées différentes.
- **Taille d'entrée dans une architecture** = nb de variables + somme des nb de sorties des modèles amont **de cette architecture**.
- **Sorties** : liste de noms ; **un nom = un neurone** de la dernière couche, toujours en **softmax**. Un modèle `final` a toujours `["humain","IA"]`. Jeux proposés : humain/IA + chaque étiquette active.
- **Couches** : 0 à 8 couches cachées (1–2048 neurones ; linéaire, ReLU, Leaky ReLU, sigmoïde, tanh) ; paramètres par couche = `entrées × neurones` poids + `neurones` biais.
- **Fine-tuning** : texte brut ; seules les sorties comptent.
```json
{
  "id": "m_stats", "name": "Détection par statistiques", "language": "fr",
  "role": "detector", "method": "mlp",
  "architecture_context": "a_B",
  "inputs": {"size": 56, "variable_ids": ["stats.0", "...", "ponct.17"], "from_models": ["m_type"]},
  "outputs": ["humain", "IA"],
  "layers": [{"neurons": 32, "activation": "relu"}, {"neurons": 16, "activation": "relu"}],
  "output_activation": "softmax", "parameters": 2610
}
```
`architecture_context` = `null` pour un entraînement sur les seules variables (`from_models` vide).
Statut : pour un modèle **sans amont**, `status` (`trained`/`todo`), `stale`, `acc` dans la fiche. Pour un modèle **avec amont**, l'état est stocké **dans l'architecture** (§4).

### 3.3 Étiquettes d'annotation (`axes`)
Liste modifiable : `type` (article, forum, blog, e-mail, avis, dissertation), `ton` (formel, familier, neutre), optionnelles `intention`, `sentiment`, `thème`, et **personnalisées**. Chaque étiquette active : (a) devient un « jeu de sorties » pour créer un modèle, (b) devient un **critère de génération** à l'étape 3 (la répartition humaine mesurée est reproduite). Changer les classes de `type`/`ton` change les sorties des modèles (ré-entraînement) et impose de ré-annoter.

## 4. Architectures

Un **étage** = un niveau de l'organisation (≠ couches de neurones). Une architecture = des étages contenant des **références** à des modèles de la bibliothèque (jamais des copies) + les **liens** + les **versions entraînées**.
- **Liens propres à l'architecture** : `ins[idModèle] = [ids des modèles amont]` (amont dans un étage **strictement antérieur**). La taille d'entrée de chaque modèle se recalcule seule.
- **Signature** d'un modèle dans une architecture = empreinte de sa définition **+ celle de tous ses amonts**. `tr[idModèle] = {acc, sig}` mémorise la version entraînée.
  - modèle **sans amont** (niveau 1) : entraîné **une seule fois**, valable dans toutes les architectures ;
  - modèle **avec amont** : une version par signature ; si une **autre architecture a déjà la même signature**, la version est **réutilisée** (« entraîné, réutilisé depuis X ») ;
  - modifier un modèle rend automatiquement « à ré-entraîner » **ses descendants** (signature différente) ; les autres modèles restent valides.
  - Un même modèle (ex. `m_stats`) est donc niveau 1 dans l'empilement et niveau 2 dans la cascade : deux versions entraînées, une seule définition.
- **Type A (empilement)** : étage 1 = détecteurs en parallèle (type, statistiques, ton, perplexité) → étage 2 = classification finale (13 entrées = 6+2+3+2).
- **Type B (cascade) — lecture confirmée** : étage 1 = **aiguilleur** (modèle « type de texte ») → étage 2 = **spécialistes communs** (statistiques, ton, perplexité) qui reçoivent **leurs variables + les softmax du type** → étage 3 = classification finale. Le type **informe** les spécialistes ; il n'y a **pas un spécialiste par type** (cela ferait exploser le nombre de modèles — types × tons × familles — et diluerait les données ; l'aiguilleur + l'empilement évitent cela).
- **Vérifications** (avec bouton de correction) : un seul final, dans le dernier étage ; aucun étage vide ; dépendances dans des étages antérieurs ; modèle qui n'alimente personne ; langue cohérente ; modèles à entraîner.
- **Entraîner l'architecture** : entraîne dans l'ordre des étages **uniquement** les modèles non entraînés (les réutilisés sont sautés).
- **Prédictions hors-plis (à discuter avec l'équipe, encart dans la page)** : dans un empilement, le modèle final ne doit pas être entraîné sur les prédictions que les modèles amont font sur **leurs propres données d'entraînement** (trop optimistes). Il faut des prédictions sur des textes **jamais vus** par le modèle qui les produit : découpage dédié (jeu réservé à l'étage final) ou validation croisée « hors-plis » (K parts, chaque texte prédit par un modèle qui ne l'a pas vu ; coût : K entraînements par modèle amont). **[À TRANCHER]**.
```json
{
  "id": "a_B", "name": "Type B — Cascade", "language": "fr",
  "stages": [
    {"index": 1, "name": "Aiguillage", "models": [{"id": "m_type", "role": "detector", "input_size": 94, "status": "trained"}]},
    {"index": 2, "name": "Spécialistes", "models": [{"id": "m_stats", "input_size": 56, "status": "todo"}]},
    {"index": 3, "name": "Décision finale", "models": [{"id": "m_final", "input_size": 7, "status": "todo"}]}
  ],
  "links": [{"from": "m_type", "to": "m_stats", "kind": "softmax"}],
  "trained": {"m_stats": {"acc": 0.967, "sig": "to9r9y"}}
}
```

## 5. Test de fiabilité d'une architecture (`testerArchitecture`)
Prérequis : architecture valide **et** tous ses modèles entraînés **dans cette architecture**. Fait passer des textes **jamais vus** dans toute l'architecture et compare au vrai label. Situations (cochables ; **seul le test standard est coché par défaut**, les autres sont décochées) :
1. **Test standard** : part de test mise de côté (toujours actif) ;
2. **Textes courts** (< 100 mots) ; 3. **textes longs** (> 800 mots) : simples filtres du jeu de test ;
4. **Générateur jamais vu** : requiert l'option « mettre un générateur de côté » du nettoyage ;
5. **IA reformulée** : requiert le **jeu « IA humanisée »** produit à l'étape 3 (réservé au test).
Résultats : bonnes réponses, **faux positifs** (humains accusés à tort), rappel IA, précision, **AUC**, matrice de confusion, **ROC**, **seuil réglable**, fiabilité par situation (vert ≥ 95 %, orange ≥ 88 %), chaque modèle seul vs architecture, **comparaison des architectures**, verdict (bon si standard ≥ 95 %, pire situation ≥ 88 %, faux positifs ≤ 5 %) ; **si seul le test standard a été lancé, le libellé est « Bon sur le test standard, robustesse non vérifiée »** ; rapport JSON. Résultats « obsolètes » si l'architecture a changé depuis le test (signature d'architecture).
Le script doit produire, par situation, les **probabilités « IA »** par texte (pas seulement la classe). *Dans la maquette ces résultats sont simulés ; une case « faire comme si tout était entraîné » permet de voir l'écran.*

## 6. Contrat de communication scripts ↔ interface
Les scripts lisent un fichier de config et écrivent des fichiers de suivi. Le backend (FastAPI **[À CONFIRMER]**) les lance en sous-processus.
```
python <script>.py --config runs/<run_id>/config.json
```
`config.json` = réglages de la page en `snake_case` + `language`. Fichiers dans `runs/<run_id>/` : `status.json` (`state` running/done/error/stopped, `progress` 0–1, `message`, `eta_seconds`), `log.txt`, `metrics.jsonl`, `result.json`. Arrêt/pause : fichiers `STOP` / `PAUSE` vérifiés à chaque lot.
Données : `data/humain/<langue>/`, `data/annotations/<langue>/{labels.parquet,analysis.json}`, `data/ia/<langue>/`, `data/pret/<langue>/{train,val,test}.parquet`, `models/<langue>/<model_id>/<signature>/`, `architectures/<id>.json`, `tests/<arch_id>/<run_id>.json`.
Métriques d'entraînement : par lot `{"type":"batch","batch","loss","seen","elapsed_ms"}` ; par époque `{"type":"epoch","epoch","loss","val_loss","acc","val_acc"}` ; paramètres suivis `{"type":"params","batch","values":[6]}` ; poids échantillonnés `{"type":"weights","batch","layers":[…]}` ; exemple `{"type":"example","id","proba":{"classe":x},"correct"}` ; contributions (§2.5).
Annotation : `{"docs","speed","kept_pct","per_class":{…}}`. Génération : `tokens_per_s`, `vram_used_gb`, `last_text`, `generator`, `method`.
**Avancement (accueil)** : chaque script écrit en fin de run l'état de son étape par langue (`pipe[langue][etape] = {p: 0–100, d: "détail"}`, avec `sig` pour l'annotation) ; modèles / architectures / tests sont déduits des fiches, de `tr` et des rapports.

## 6bis. Connexion OVH, état partagé, GPU, coût
- **Accueil** : carte « Connexion à OVH » (clés d'application / secret / consommateur de l'API OVH, identifiant de projet Public Cloud, adresse et clé SSH — saisies dans l'interface, **boutons non fonctionnels dans la maquette**). **Connecté par défaut** ; on peut se déconnecter à la main ; « Tout supprimer » déconnecte aussi. Déconnecté : bandeau rouge + pastille « Non connecté » et **tous les lancements sont grisés** (`data-gate`).
- **Première installation** (assistant en 5 étapes, sans terminal) : connexion · carte graphique détectée (équivalent `nvidia-smi`) · environnement Python installé · jeton Hugging Face (FineWeb 2 + modèles ; certains modèles demandent d'accepter une licence) · modèles téléchargés.
- **Où vit l'état ?** L'interface tourne sur le PC de l'utilisateur et peut être partagée avec son groupe : pour que **chaque interface voie le même projet**, l'état (étapes, modèles, architectures, tests, historiques, réglages) doit être stocké **côté instance** (fichiers JSON + backend), pas dans le navigateur. `localStorage` n'est qu'un substitut de maquette. Conséquence : l'export/import de projet devient inutile (au mieux une sauvegarde).
- **Concurrence** : un seul travail GPU à la fois. Verrou `gpu` (`{label, owner, t}`) : tant qu'un travail tourne, les boutons de lancement affichent « GPU occupé : <travail> » et sont grisés pour **tous** les utilisateurs. Évolution possible : file d'attente. Plusieurs personnes modifiant le même objet (modèle, architecture) : prévoir un verrou d'édition ou un « dernier enregistrement gagne » avec avertissement.
- **Facturation OVH** (hors maquette) : seule la **mise en veille (« shelve »)** arrête la facturation du calcul d'une instance horaire (l'instantané de disque reste facturé) ; arrêt, pause et suspension restent facturés. L'utilisateur ne mettra pas l'instance en veille pendant les gros calculs. La maquette propose : tarif €/h modifiable (valeur d'exemple fictive), **estimation de coût par lancement** (durée × tarif) et option **« mettre en veille à la fin des longues tâches »** (désactivée par défaut).
- **Boutons « maquette uniquement »** (à retirer en production) : « Remettre les valeurs par défaut » (données de démonstration) et « Tout supprimer » (confirmation en tapant SUPPRIMER ; vide modèles, architectures, tests, historiques, étapes ; remet les étiquettes de départ ; déconnecte). **Tous les écrans doivent fonctionner avec un projet vide.**

## 6ter. Machine cible, installation, mode rapide, disque
**Profil par défaut = OVH `rtx5000-28`** (Gravelines) : 1 × Quadro RTX 5000, **16 Go de VRAM**, **28 Go de RAM**, **4 vCPU**, disque **400 Go** ; réseau 4 Gbit/s privé / 2 Gbit/s public. Modifiable sur l'accueil (« Machine » : préréglages `PRE`, `readHw`).
**Tenue d'un modèle en mémoire** (`V.llmPlan(m, précision)`) : précisions 16 bits (2 o/paramètre), 8 bits (1), 4 bits (0,5) ; « auto » essaie 16 → 8 → 4. Besoin = paramètres totaux × précision × 1,2. Modes : **GPU** si besoin ≤ VRAM − 2 ; **mixte** (GPU + RAM) si besoin ≤ (VRAM − 2) + (RAM − 5) et VRAM − 2 > 4 ; **CPU** si besoin ≤ RAM − 5 ; sinon **impossible**. Vitesse estimée : GPU = min(60 000, 20 000/paramètres actifs) × (bande passante/300) × (×1,4 en 4 bits, ×1,2 en 8 bits) × marge VRAM ; CPU = 0,85 × bande passante RAM / (paramètres actifs × précision) ; mixte = mélange. Disque d'un modèle = paramètres × précision × 1,05. Ce sont des **estimations de maquette [À CONFIRMER par un vrai benchmark]**.
**Pourquoi Gemma 4 12B a tourné sur un CPU 16 Go** (question de l'utilisateur) : en 4 bits, 12 Md de paramètres ≈ 7–8 Go, ça tient dans 16 Go de RAM ; la vitesse (≈ 4–5 jetons/s observés, 4,3 mesurés) est limitée par la **bande passante mémoire** (chaque jeton relit les poids), pas par le calcul. La maquette ne déclare donc plus « impossible » ce qui tient en CPU, juste « lent ». **[À VÉRIFIER]** : la Quadro RTX 5000 (Turing) gère le fp16 mais pas le bf16 natif, et seulement 4 vCPU limitent le CPU/mixte (tokenisation, offload).
**Installation et verrouillage** (accueil en **sous-pages** : Connexion · Machine · Installation · Modèles/Disque · Activité) : les étapes qui ont besoin de l'environnement (`data-need="env"`) ou des modèles (`data-need="env,models"`) sont **grisées tant que l'installation n'est pas faite** ; la raison s'affiche. **Modèles requis** `V.required()` = modèles générateurs choisis page 3 (`V.gen.models`) ∪ annotateurs page 2/3 (`V.gen.annot`). La tuile « Modèles téléchargés » compare `V.modelsSync()` à la liste installée (`conn.dl`) : si la sélection change, le bouton **« Relancer » remplace « fait »** ; relancer **télécharge les modèles manquants ET supprime ceux qui ne sont plus sélectionnés**. Budget disque `V.diskUse()` affiché (barre) contre 400 Go.
**Mode rapide** *(retiré dans la v6 réelle, §6quater)* (interrupteur dans l'en-tête, à côté du Mode simple, au style des commandes « maquette uniquement » : bordure pointillée orange + étiquette) : accélère les durées fictives **et ne vérifie pas l'état d'installation** (ne bloque plus rien). `veria.fast`. À retirer en production.
**CPU / GPU** : un seul travail **GPU** à la fois (verrou `gpu`), mais les travaux **CPU** (entraînement d'arbres, préparation des données, calcul de caractéristiques) ne bloquent pas le GPU et inversement — deux files **[proposition validée]**. Attention à la RAM partagée (28 Go) et aux 4 vCPU.

## 6quater. Version « non maquette » (v6) : architecture réelle
Dossier `veria_v6/` : `server.py` (FastAPI, tourne **sur le PC**), `web/` (les pages), `remote/` (scripts envoyés sur OVH), `lancer.bat`, `requirements.txt` (PC : fastapi, uvicorn, paramiko) et `remote/requirements.txt` (instance : datasets, pandas, pyarrow, datasketch, py3langid, spacy). **Deux fichiers de dépendances distincts** (un seul mélangeait les deux et oubliait paramiko).
- **Connexion** : SSH (paramiko) avec clé privée ; la phrase secrète n'est jamais enregistrée (`config.json` garde adresse, utilisateur, chemin de clé). À la connexion, `remote/scripts/*.py` et `remote/requirements.txt` sont copiés dans `~/veria/` sur l'instance.
- **Travaux** : lancés détachés (`setsid nohup`) avec un fichier `.pid`, `.rc` (code de retour), `.meta`, `.log` par travail dans `~/veria/logs/` ; arrêt = SIGTERM sur le processus fils (les scripts s'arrêtent proprement via `common.Stop`). Les travaux survivent à la déconnexion et sont retrouvés (`adopt()`). Un seul travail par étape ; verrou GPU pour les étapes `gpu=True` (aucune pour l'instant).
- **État** : chaque script écrit `~/veria/state/<étape>_<langue>.json` (`common.write_state`), lu par `/api/state/<étape>`. Au lancement, seuls les états **des langues relancées** sont effacés.
- **Interface** : `api.js` ; `API.syncConn()` copie l'état réel (SSH, GPU, environnement installé) dans `VERIA.conn` toutes les 20 s et à chaque action : les pastilles et le verrouillage des boutons (`data-gate`/`data-need`) reflètent donc la réalité. Après un rechargement, les pages 1 et 4 **reprennent le suivi** d'un travail en cours (`API.active`). « Environnement installé » = fichier `~/veria/.env_ok` (écrit à la fin de l'installation : venv + dépendances + modèles spaCy fr/en/es/de/it).
- **Encore fictif** (reste dans le navigateur) : avancement des étapes (`V.setStep`), étapes « jeton » et « modèles » de l'accueil, boutons « maquette uniquement », pages 2, 3, 5, 6. **Mode rapide retiré** (sans objet avec de vrais travaux). Le suivi partagé entre interfaces n'existe donc pas encore pour ces parties.
- **`preparerData.py` par lots** : passe 1 nettoyage fichier par fichier (textes gardés écrits dans `data/tmp/`, seules les métadonnées restent en mémoire) ; passe 2 équilibrage / mise de côté / découpage sur les métadonnées ; passe 3 caractéristiques + écriture dans `data/final/<langue>.partial/` puis renommage (publication atomique). Sorties : `train/val/test/test_heldout.parquet` + `meta.json` (colonnes par famille, médiane de référence, avertissements). L'équilibrage par type et ton conserve les colonnes `type`/`ton` (l'ancien `groupby.apply` les perdait avec pandas 3). Les textes humains non annotés (`type = ton = inconnu`) n'ont pas de partenaire IA : avertissement. Après mise de côté d'un générateur, l'entraînement peut être déséquilibré : avertissement.
- **`caracteristiques.py`** remplace `csv_generator.py` (ancien script interactif qui lisait des `.txt` et écrivait un CSV) : fonction `Extracteur(langue, familles).calculer(textes)`, spaCy par lots multi-processus, colonnes `<famille>_<indicateur>` ; familles `stats`, `ponct`, `burst`, `ton` (listes de mots **français** seulement), `ngram` ; `ppl` (perplexité, LLM) **pas encore implémentée** ; « ratios de phrases courtes/longues » avec une **médiane de référence fixe** (échantillon) au lieu d'une médiane courante dépendante de l'ordre. La liste `ERREURS_LEXICALES` est **provisoire** (« développer » retiré : mot correct) **[À REMPLACER]**. **[À CONFIRMER]** débit : spaCy `sm` ≈ plusieurs heures pour ~2,4 M textes sur 4 vCPU ; décocher des familles accélère.
- **Points connus** : quasi-doublons (`near`) = index MinHash en mémoire (~1 Go / million de textes) ; les fichiers finaux ne sont pas mélangés (humains puis IA) : mélanger à l'entraînement ; `recupDataHumain` suppose `language_score` et `date` présents dans FineWeb.

## 6quinquies. v1 : fin de la simulation (étape 1 sur 4)
Ordre de travail : **1)** socle réel (cette section) ; **2)** `annoterTextes`, `generereDataIA` (+ téléchargement des modèles) ; **3)** `créerModèles` ; **4)** `testerArchitecture`. Les décisions sont tenues dans `DECISIONS.md` (règle : en cas de doute, Claude s'arrête et pose toutes ses questions d'un coup).
- **Sans GPU** : pas bloquant. Le test affiche « ⚠ Aucun GPU détecté » en jaune ; l'étape « Carte graphique » est considérée faite avec un avertissement (`cpu_only`). Cible provisoire : OVH b3-16 (4 vCPU, 16 Go, 100 Go) ; scripts prévus pour GPU, petits modèles sur CPU.
- **Installation** : commande `env` écrite en liste `ENV_CMDS` (une commande par ligne, `server.py`) ; installe `python3-venv` via `sudo -n apt-get` si absent, supprime un `.venv` à moitié créé, puis dépendances + modèles spaCy ; `.env_ok` en dernier. **Jeton Hugging Face réel** (`POST /api/hf`) : écrit dans `~/.cache/huggingface/token` (droits 600) et vérifié par `whoami` si l'environnement existe. **Téléchargement des modèles : pas encore réel** (étape 2) ; le bouton l'indique.
- **Erreurs** : toute exception serveur renvoie son vrai message (plus de « Erreur 500 » muet). Correctif conservé : phrase secrète de la clé passée en octets.
- **Données réelles** : `GET /api/data` (tailles par catégorie et langue, disque, nombre de textes via `meta.json` / état de collecte) ; `API.syncPipe()` en déduit l'avancement des étapes (`V.pipe`), donc plus aucune valeur gardée dans le navigateur pour 1 et 4. Clés localStorage passées en `v2/v3` (aucune donnée de démonstration : projet vierge au départ). Outils maquette, mode rapide, activité factice et jauges GPU/RAM factices retirés (activité = vrais travaux, utilisation = vrai disque).
- **Menu « Données »** (bas du menu latéral) : liste ce qui occupe le disque et supprime par catégorie/langue (`POST /api/data/delete`, chemins validés `data/...`, refusé si un travail concerné tourne). Peut aussi supprimer **l'environnement** et **les modèles téléchargés** (saisie de « SUPPRIMER » obligatoire). Supprime aussi l'état lié.
- **Collecte (page 1)** : journal « Initialisation de la collecte… » dès le clic ; curseur à **paliers** 50 Mo · 100 Mo · 500 Mo · 1 · 2 · 5 · 10 · 20 · 50 Go ; réglages **mémorisés** (`veria.humain.prefs`) ; encart « Déjà sur l'instance » lu sur les fichiers (le « aucun texte » venait d'un état gardé dans le navigateur et seulement mis à jour pendant que la page était ouverte). **Page 3** : plafond « Taille maximale du texte IA » (50 Mo…10 Go) appliqué au ratio ; nombre de textes humains et Ko/texte lus sur l'instance.
- **Optuna (page 5)** : option « Optimisation automatique des hyperparamètres » enregistrée dans le modèle (`opt: {on, score: accuracy|f1|auc, trials: 20}`) ; compatible scikit-learn et PyTorch (CPU), élagage possible pour le MLP, budget = nombre d'essais. Le script `créerModèles` (étape 3) la lira. **Encore simulés** : pages 2, 3 (génération), 5 (entraînement), 6 et le verrou GPU (voir étapes 2 à 4).

## 7. Interface (maquette)
Pages : Accueil (5 sous-pages) · 1 Textes humains · 2 Analyse & annotation (répartition et longueur des textes humains dans la colonne de droite) · 3 Textes IA · 4 Préparation & caractéristiques · 5 Modèles (*Mes modèles*, *Créer/modifier*, *Entraîner*) · 6 Architectures & tests (mêmes familles de méthodes que la page 5, gabarit « Type C », pictogrammes par famille). Transversal : menu avec pastilles d'avancement, **Mode simple** (masque la classe `adv`), **Mode rapide** (§6ter), **Nuit / Jour** (variables CSS), **Lexique**.
Règles à conserver : le lancement reste **grisé tant qu'un réglage est invalide** (avec la liste de ce qui manque) ; une répartition n'a de sens qu'avec ≥ 2 éléments actifs ; les listes reflètent exactement la sélection ; les parts de méthodes totalisent toujours 100 % ; français par défaut.
Stockage de la maquette : `localStorage` (`veria.models.v2`, `veria.archs.v2`, `veria.tests.v2`, `veria.axes.v1`, `veria.pipe.v1`, `veria.conn.v1` connexion/installation/tarif, `veria.runs.v1` historiques d'essais, `veria.gen.v1` réglages de la page 3 (modèles + parts, méthodes, ratio), `veria.gpu.v1` verrou GPU, `veria.theme`, `veria.simple`, `veria.fast` mode rapide ; `veria.conn.v1` contient aussi le profil machine `hw`, la liste `dl` des modèles installés, `eurHour`, `autoSleep`) → à remplacer par le backend. La fiche modèle (§3.2) et le plan d'architecture (§4) sont au bon format.

## 8. Idées validées pour plus tard (à ne PAS mettre dans la maquette)
- **Score Binoculars** *(à rappeler lors d'une prochaine session)* : détection **sans entraînement** par le rapport entre la perplexité d'un modèle et la **perplexité croisée** de deux LLM proches (p. ex. Qwen et Gemma locaux). Utilisable comme **variable supplémentaire** pour les modèles ou comme détecteur de référence à comparer. Coût : deux passes de LLM sur 10 Go de texte (à planifier sur la file GPU). **[À CONFIRMER : méthode et seuils à relire dans la publication d'origine]**.
- **« Test des raccourcis »** *(à rappeler à l'utilisateur lors d'une prochaine session)* : entraîner un **mini-modèle sur une seule caractéristique** (longueur, ponctuation, présence de listes…). S'il atteint ≥ 60 % de bonnes réponses (hasard = 50 %), le jeu de données contient un **biais exploitable** : le détecteur risque d'apprendre ce raccourci plutôt que le style. Résultat attendu : tableau « caractéristique → précision seule », alerte au-dessus de 60 %. À brancher après le nettoyage (§2.4).

## 9. Points ouverts

1. **Quantité d'IA** : ratio réel par rapport aux textes humains (2,4 M ≈ plusieurs jours de calcul).
2. Langues exactes (fr, en, es, de, it dans la maquette) ; l'anglais vient de FineWeb, pas FineWeb 2.
3. Versions exactes de Qwen/Gemma, runtime (vLLM, llama.cpp, transformers) ; GPU : profil `rtx5000-28` (16 Go) — vitesses/tenue en mémoire à benchmarker, précision fp16 vs bf16 sur Turing **[À VÉRIFIER]**.
4. Fine-tuning : quel(s) transformer(s) de base ?
5. Méthode « humanisation » : quel prompt/modèle pour produire le jeu « IA humanisée » ?
6. **Prédictions hors-plis** (§4) : découpage dédié ou validation croisée ?
7. Backend : FastAPI proposé.

## 10. Décisions validées avec l'utilisateur
- 10 Go **par langue** ; français par défaut.
- Annotation/analyse **avant** la génération IA ; les textes IA sont ré-annotés ensuite (Qwen annote tout sauf Qwen, annoté par Gemma).
- Longueur : distribution des textes humains appliquée aux textes IA.
- Pré-filtre de l'échantillon d'analyse : conservé, masqué en mode simple.
- Génération : plusieurs **méthodes** à parts liées (100 %) ; unité = nombre de textes ; la réécriture de texte humain est gardée en option (utile pour les textes « humanisés »).
- Contrôle qualité d'annotation : critères bloquants/avertissements, score, solutions, correction manuelle (barre d'étiquettes collante) en dernier recours.
- Modèle = définition réutilisable ; **liens propres à chaque architecture** ; entrées déterminées dynamiquement par les sorties des modèles amont.
- Type B : **lecture 1** (spécialistes communs informés par le type, via l'aiguilleur).
- Scénarios de test supplémentaires (courts, longs, générateur jamais vu, IA reformulée) conservés.
- Contributions des entrées : suggestion acceptée (MLP, par famille et par modèle amont).
- **Tour du 23/11** : modèles **locaux uniquement** ; page 3 en 3 onglets avec catalogue + indicateurs + récapitulatif, 5 méthodes (dont combinaisons de 3 guidée/libre, nombre de mots donné aussi en libre) ; indice de qualité **éditorial** tant qu'aucun classement public ne mesure l'écriture de forum/blog ; page 5 : surapprentissage rencontrable, diagnostic, solutions en un clic, essais automatiques, historique déroulant ; page 6 : scénarios non standard décochés par défaut ; accueil : connexion OVH, installation guidée, deux boutons « maquette uniquement » ; coût estimé par lancement + veille auto optionnelle ; verrou GPU ; benchmark rapide des générateurs ; « test des raccourcis » **uniquement dans ce fichier**.
- **Tour du 24/11 (v5)** : profil machine `rtx5000-28` (16 Go VRAM / 28 Go RAM / 4 vCPU / disque 400 Go) avec trois modes de tenue (GPU, mixte, CPU) ; **Mode rapide** dans l'en-tête ; accueil en sous-pages, étapes verrouillées tant que l'installation n'est pas faite, bouton **Relancer** (télécharge les manquants, supprime les non-sélectionnés), mode rapide sans vérification ; page 2 : répartition et longueur dans la colonne de droite ; page 4 renommée **« Préparation & caractéristiques »**, script `preparerData`, comparateur humains/IA à axes dynamiques ; pages 5 et 6 : MLP, CART, forêt, boosting, régression logistique, fine-tuning, avec un texte récapitulatif par méthode ; **toujours visualisable** (au minimum MLP et CART « arbre qui évolue au fil des lots ») ; file CPU/GPU séparée et budget disque validés ; **Binoculars** et « test des raccourcis » : uniquement dans ce fichier (§8).
- **Tour du 26/11 (v6)** : relecture de la version « non maquette » : corrections (api.js complet, deux fichiers de dépendances, `lancer.bat`, équilibrage sans perte de colonnes, `preparerData` par lots, `caracteristiques.py`, reprise des travaux après rechargement, états par langue, index.html restauré : sous-pages et `drawLangs` avaient disparu) ; voir §6quater.
- **Tour du 29–30/11 (v1, étape 1)** : voir §6quinquies.


## 6sexies. v1 — étape 2a (Ollama, modèles, vitesse)
- Scripts instance : `llm.py` (client Ollama), `modeles.py` (--plan JSON : télécharge/supprime, état
  `state/models_all.json`), `mesurerModeles.py` (--modeles id=nom ; `state/bench_all.json`).
- server.py : étapes `ollama` (script officiel), `models`, `bench` ; `/api/models` ; `info()` détecte Ollama.
- Front : étape Ollama + modèles réels (index.html), `API.modelsPlan()`, `V.conn.dl/dlNames` remplis
  depuis `/api/models`, benchmark réel (generation-ia.html). Décisions D13–D23 dans DECISIONS.md.

## 6septies. v1 — étape 2b-1 (annotation réelle)
`annoterTextes.py` (voir DECISIONS.md D27–D31), étape serveur `annot`, page 2 branchée (lancement,
suivi, répartition/longueur et contrôle qualité réels). `V.annotRep`/`V.rep()` portent le rapport ;
`V.LEN` et `V.humanDist` lisent le rapport réel (valeurs d'exemple si pas encore annoté).

## 6octies. v1 — étape 2b-2 (relecture à la main)
`revue.py` (liste / corriger), endpoints `/api/annot/revue` et `/api/annot/corriger` (recalcule le rapport via
`annoterTextes.py --fusion-seule`), corrections dans `data/annot/<l>/work/corrections.json` (D33–D35),
panneau de correction de la page 2 réel, « précision vérifiée » du contrôle qualité mesurée.

## 6nonies. v1 — étape 2c (génération IA)
`generereDataIA.py` (plan JSON : modèles/parts/échantillonnage, méthodes, annotateurs, humanisation),
`common.split_key` (règle de découpage fixe, reprise par preparerData), étape serveur `ia`, page 3 branchée
(lancement, suivi par modèle et méthode, dernier texte, conformité réelle). Décisions D36–D41.

## 6decies. v1 — étape 3a (créerModèles, script)
`creerModeles.py` (arbre/forêt/boosting/logistique sklearn, MLP PyTorch, Optuna, empilement cv5/direct/val),
`modelutil.py` (chargement/prédiction partagés avec l'étape 4), requirements : scikit-learn, joblib, optuna ;
torch installé à l'étape env (version CPU sans NVIDIA). Décisions D42–D50. Reste 3b : page Modèles réelle.

## État étape 3b
Page Modèles = entraînement réel (job `train` sur l'instance, courbes réelles, viz.json, exemple réel, Optuna, diagnostic réel). Reste : étape 4 (page Architectures encore simulée, empilement), nettoyage.html, état projet partagé/verrou GPU.

## État étape 4
4a projet partagé sur l'instance (api.js `projectSync`, server `/api/project`) ; 4b `entrainerArchitecture.py` (step `archtrain`) ; 4c `testerArchitecture.py` (step `archtest`, `/api/tests/<id>`). architectures.html n'a plus de simulation. Reste : nettoyage.html (panneau comparaison simulé), tests sur vrai OVH.

## État final v1 (2 déc.)
Toutes les pages sont branchées sur l'instance (plus de simulation) : annotation, génération IA, préparation (+ comparaison réelle `comparerHumainIA.py`), modèles (`creerModeles.py`), architectures (`entrainerArchitecture.py`, `testerArchitecture.py`), projet partagé (`/api/project`). Découpage réglé à l'étape 3 (D67). Reste : tests réels par l'utilisateur sur OVH/Ollama, perplexité et fine-tuning (grisés), D32 à confirmer.

- Préparation (D69) : le jeu final garde toutes les étiquettes actives ; équilibrage par axe au choix.
