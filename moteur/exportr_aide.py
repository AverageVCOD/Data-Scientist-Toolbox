"""Textes des commentaires du code R, en trois niveaux (titre, légère, complète).

Le niveau « complète » est écrit pour quelqu'un qui découvre : il dit à quoi sert la méthode, donne
les formules et explique les mots techniques. Les niveaux sont appliqués par `exportr.niveau`.
"""
from exportr import aide

# type d'analyse -> (description légère, explication complète)
TEXTES = {
    "import": (
        "Lit ton fichier tel qu'il est, donne à chaque variable son type, puis rejoue les "
        "opérations de la Vérification.",
        "Un jeu de données est un tableau : une ligne par individu, une colonne par variable.\n"
        "Le TYPE d'une variable dit ce qu'on a le droit d'en faire : une moyenne n'a de sens que "
        "pour une variable quantitative ; les variables qualitatives deviennent des facteurs "
        "(factor), c'est-à-dire des catégories (modalités) connues de R.\n"
        "Ton fichier d'origine n'est jamais modifié : toutes les transformations se font sur la "
        "copie `df` (data frame), ce qui rend l'analyse reproductible."),
    "univarie": (
        "Résume une seule variable : effectifs ou statistiques, puis graphique.",
        "Univariée = une variable à la fois. Pour une variable quantitative on calcule :\n"
        "  moyenne     x̄ = (1/n) Σ xᵢ\n"
        "  variance    s² = Σ (xᵢ − x̄)² / (n − 1)  et écart-type s = √s²\n"
        "  médiane et quartiles Q1, Q3 (25 % et 75 % des valeurs sont en dessous)\n"
        "  asymétrie (skewness) : > 0 si la distribution s'étire vers les grandes valeurs.\n"
        "Le test de Shapiro-Wilk teste H₀ « les données suivent une loi normale » : si la "
        "p-value est inférieure à 0,05, on rejette la normalité.\n"
        "Pour une variable qualitative on compte les modalités (table) et on dessine des barres."),
    "bivarie": (
        "Compare deux variables et choisit le test adapté à leurs types.",
        "Bivariée = deux variables. Le test dépend des types :\n"
        "  quanti × qualitative (2 groupes) : test t de Student/Welch ou Mann-Whitney ;\n"
        "  quanti × qualitative (≥ 3 groupes) : ANOVA ou Kruskal-Wallis ;\n"
        "  quali × quali : khi-deux d'indépendance χ² = Σ (O − E)² / E (O observé, E attendu "
        "sous l'indépendance) ;\n"
        "  quanti × quanti : corrélation de Pearson r (lien linéaire) ou Spearman ρ (lien "
        "monotone, sur les rangs).\n"
        "La p-value est la probabilité d'observer un écart au moins aussi grand si H₀ (aucun "
        "lien) était vraie. Une p-value petite (< 0,05) signale un lien, pas une causalité.\n"
        "La taille d'effet (η², V de Cramér, r) dit si le lien est important, pas seulement s'il "
        "est détectable."),
    "multiples": (
        "Teste chaque paire de variables choisies, puis corrige les p-values (Bonferroni, Holm).",
        "Avec m tests au seuil α, on s'attend à α × m fausses alertes même si rien ne se passe "
        "(20 tests à 5 % : environ 1 fausse alerte).\n"
        "Bonferroni multiplie chaque p-value par m (prudent). Holm trie les p-values "
        "p(1) ≤ … ≤ p(m) et multiplie p(i) par (m − i + 1) en gardant une suite croissante : "
        "toujours au moins aussi puissant que Bonferroni.\n"
        "Un résultat qui survit à la correction n'est pas « prouvé » : il est seulement difficile "
        "à expliquer par le hasard."),
    "correlations": (
        "Calcule la matrice des corrélations entre plusieurs variables quantitatives.",
        "La corrélation r mesure la force d'un lien linéaire entre deux variables, de −1 à +1 :\n"
        "  r = Σ (xᵢ − x̄)(yᵢ − ȳ) / √[ Σ (xᵢ − x̄)² · Σ (yᵢ − ȳ)² ]\n"
        "Proche de 0 : pas de lien linéaire (un lien courbe est possible). La corrélation de "
        "Spearman remplace les valeurs par leurs rangs : elle repère tout lien monotone et "
        "résiste aux valeurs extrêmes.\n"
        "Corrélation n'est pas causalité : une troisième variable peut expliquer les deux."),
    "acp": (
        "Résume des variables quantitatives par quelques axes (composantes principales).",
        "L'ACP (analyse en composantes principales) cherche les directions dans lesquelles les "
        "données varient le plus. Les variables sont d'abord centrées-réduites :"
        " z = (x − x̄) / s.\n"
        "Les axes sont les vecteurs propres de la matrice de corrélations R ; la valeur propre λ "
        "d'un axe mesure l'inertie (la variance) qu'il porte, et sa part = λ / Σλ.\n"
        "Le cercle des corrélations montre quelles variables construisent chaque axe. Pour "
        "décider du nombre d'axes : éboulis (coude), règle de Kaiser (λ > 1), inertie cumulée."),
    "afcm": (
        "Résume des variables qualitatives : les modalités proches apparaissent chez les mêmes "
        "individus.",
        "L'AFCM (analyse factorielle des correspondances multiples) est l'équivalent de l'ACP "
        "pour des variables qualitatives. Le tableau est recodé en indicatrices 0/1 (tableau "
        "disjonctif complet), puis analysé avec la distance du khi-deux.\n"
        "Sur le plan factoriel, deux modalités proches sont souvent choisies par les mêmes "
        "individus ; une modalité rare s'éloigne du centre."),
    "kmeans": (
        "Regroupe les lignes en k groupes de lignes semblables (K-means).",
        "K-means cherche k centres qui minimisent la somme des carrés des distances de chaque "
        "ligne à son centre :  min Σₖ Σ_{x ∈ groupe k} ‖x − μₖ‖².\n"
        "Algorithme : placer k centres, affecter chaque ligne au centre le plus proche, "
        "recalculer les centres, recommencer jusqu'à stabilité. `nstart` relance l'algorithme "
        "plusieurs fois pour éviter un mauvais départ. set.seed fixe le hasard : même résultat "
        "à chaque exécution.\n"
        "La silhouette s = (b − a) / max(a, b) compare la distance moyenne à son groupe (a) à "
        "celle du groupe voisin (b) : proche de 1, les groupes sont nets."),
    "cah": (
        "Construit un arbre de fusions (dendrogramme) puis le coupe en groupes (CAH).",
        "CAH = classification ascendante hiérarchique. Chaque ligne commence seule ; à chaque "
        "étape on fusionne les deux groupes les plus proches, jusqu'à n'en avoir plus qu'un. "
        "Le dendrogramme (plot de hclust) montre à quelle hauteur chaque fusion se fait.\n"
        "Le critère de Ward fusionne les groupes dont la réunion augmente le moins l'inertie "
        "intra-groupe :  Δ(A, B) = |A||B| / (|A| + |B|) · ‖μ_A − μ_B‖².\n"
        "cutree(arbre, k) coupe l'arbre pour obtenir k groupes. Variables centrées-réduites "
        "(scale) pour qu'aucune ne domine à cause de son unité."),
    "texte": (
        "Mesure le style de textes : longueur, vocabulaire, ponctuation, lisibilité, grammaire.",
        "Chaque comptage est ramené à une même longueur de texte :\n"
        "taux = (occurrences ÷ nombre de mots) × diviseur  (par exemple « pour 1 000 mots »).\n"
        "TTR = mots différents ÷ mots ; Guiraud = mots différents ÷ √mots ; LIX = mots par phrase "
        "+ 100 × part des mots longs.\n"
        "Pour comparer des groupes, on utilise le test de Kruskal-Wallis (sur les rangs, donc "
        "robuste aux valeurs extrêmes), la correction de Benjamini-Hochberg pour les nombreux "
        "tests, et une taille d'effet ε² = (H − k + 1) / (n − k).\n"
        "La grammaire utilise le paquet udpipe : ses étiquettes diffèrent un peu de celles de "
        "spaCy, utilisé dans DST."),
    "serie": (
        "Étudie une variable ordonnée dans le temps : tendance, saison, prévision.",
        "Une série temporelle s'écrit  xₜ = tendance + saisonnalité + reste.\n"
        "L'autocorrélation ρ(h) = corrélation de la série avec elle-même décalée de h pas "
        "révèle une saison (pic à h = 12 pour des mois).\n"
        "On compare des modèles de prévision (naïf, lissage exponentiel, Holt-Winters, ARIMA) "
        "sur la FIN de la série, qu'ils n'ont pas vue ; le meilleur sert ensuite à prévoir. "
        "L'ordre du temps n'est jamais mélangé."),
    "carte": (
        "Pose les lignes du jeu sur une carte, d'après une latitude et une longitude.",
        "Chaque ligne devient un point : x = longitude (−180 à 180, vers l'est), y = latitude "
        "(−90 à 90, vers le nord). Les lignes sans coordonnée, hors de ces plages ou exactement "
        "à (0 ; 0) sont écartées.\n"
        "La couleur suit une variable : une couleur par modalité (les plus rares regroupées dans "
        "« Autres »), ou sept classes à effectifs voisins (quantiles) pour une variable "
        "numérique. Les points se superposent : ils sont semi-transparents.\n"
        "La carte est une projection simple (coord_quickmap) : à grande échelle, les distances "
        "sont déformées, surtout près des pôles."),
    "architecture_reg": (
        "Assemble plusieurs modèles de régression en étages (empilement).",
        "Dans un empilement (stacking), les modèles de l'étage 1 apprennent à partir des "
        "variables ; ceux de l'étage suivant reçoivent EN PLUS leurs prédictions.\n"
        "Pour éviter la fuite de données, les prédictions des lignes d'entraînement sont "
        "« hors-plis » (validation croisée) : chaque ligne est prédite par un modèle qui ne l'a "
        "jamais vue. Le test n'est utilisé qu'à la fin.\n"
        "Scores : R² = 1 − Σ(y − ŷ)² / Σ(y − ȳ)², RMSE = √(moyenne des (y − ŷ)²), MAE = moyenne "
        "des |y − ŷ|. Si le modèle final ne fait pas mieux que le meilleur modèle seul, "
        "l'empilement est inutile."),
}
MODELES = {
    "lineaire": "Régression linéaire : y = β₀ + β₁x₁ + … + β_p x_p. Les coefficients sont ceux "
                "qui minimisent Σ (y − ŷ)² (moindres carrés) : β̂ = (XᵀX)⁻¹ Xᵀy.",
    "ridge": "Ridge : régression linéaire avec une pénalité L2, min Σ (y − ŷ)² + α Σ βⱼ². "
             "Elle réduit les coefficients et stabilise le modèle quand les variables sont "
             "corrélées. α est choisi par validation croisée.",
    "lasso": "Lasso : pénalité L1, min (1/2n) Σ (y − ŷ)² + α Σ |βⱼ|. Certains coefficients "
             "deviennent exactement 0 : le modèle choisit lui-même les variables utiles.",
    "mlp": "Réseau de neurones (MLP) : chaque couche calcule h = φ(W·x + b), φ étant une "
           "fonction d'activation non linéaire ; les poids sont ajustés par descente de "
           "gradient pour minimiser l'erreur.",
    "logreg": "Régression logistique : P(y = 1 | x) = 1 / (1 + e^−(β₀ + β·x)). Les coefficients "
              "maximisent la vraisemblance ; C règle la régularisation (petit C = modèle plus "
              "simple).",
    "cart": "Arbre de décision (CART) : à chaque nœud, on choisit la question « variable ≤ "
            "seuil ? » qui réduit le plus l'impureté de Gini, 1 − Σ pₖ² (pₖ : part de la "
            "classe k dans le nœud).",
    "rf": "Forêt aléatoire : de nombreux arbres, chacun entraîné sur un tirage avec remise "
          "des lignes et un sous-ensemble de variables ; la prédiction est le vote des arbres.",
    "boost": "Boosting : des petits arbres construits l'un après l'autre, chacun corrigeant "
             "les erreurs du précédent : F_m = F_{m−1} + η · h_m (η : vitesse d'apprentissage).",
    "nb": "Naive Bayes : P(classe | x) ∝ P(classe) · Π P(xⱼ | classe), en supposant les "
          "variables indépendantes entre elles à classe fixée.",
    "knn": "KNN : une ligne prend la classe majoritaire de ses k plus proches voisins "
           "(distance euclidienne sur variables centrées-réduites).",
    "svm": "SVM : cherche la frontière qui sépare les classes avec la plus grande marge. C "
           "règle la tolérance aux erreurs ; avec un noyau radial, K(x, x') = exp(−γ‖x − x'‖²), "
           "la frontière peut se courber (γ règle sa portée).",
}
EVALUATION = (
    "Le jeu est découpé : l'ENTRAÎNEMENT ajuste le modèle, le TEST n'est utilisé qu'une fois, "
    "pour une note honnête sur des lignes jamais vues. Un grand écart entre les deux scores "
    "signale du surapprentissage (le modèle a appris le bruit).")


def en_tete(type_, titre, kind=None):
    """Le bloc de commentaires (marqués) placé avant le code d'une analyse."""
    legere, complete = TEXTES.get(type_, ("", ""))
    if type_ in ("regression", "classification"):
        legere = ("Ajuste un modèle de " + ("régression" if type_ == "regression"
                                             else "classification") + " et mesure son score "
                  "sur le jeu de test.")
        complete = MODELES.get(kind, "") + "\n" + EVALUATION
        if type_ == "regression":
            complete += ("\nScores : R² = 1 − Σ(y − ŷ)² / Σ(y − ȳ)² (1 : parfait, 0 : pas mieux "
                         "que la moyenne), RMSE = √(moyenne des (y − ŷ)²) et MAE = moyenne des "
                         "|y − ŷ|, dans l'unité de la cible.")
        else:
            complete += ("\nScores : exactitude = part de bonnes réponses ; précision = VP / "
                         "(VP + FP) ; rappel = VP / (VP + FN) ; F1 = 2PR / (P + R). La matrice de "
                         "confusion croise classe réelle et prédite.")
    return aide(titre, legere, complete)
