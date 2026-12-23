"""Code R des analyses descriptives : univariée, bivariée, corrélations, ACP, AFCM."""
import bivarie
import graphiques
import multiples
import multivarie
import reglages as prefs
import univarie
from reglages import ErreurImport
from exportr import col, paquets, rs, rv

ORANGE = "#e9872c"


def assombrir(couleur):
    """Contour d'une barre retouchée : la même teinte, plus foncée (règle identique à celle de
    l'application, voir `assombrir` dans web/graphes.js)."""
    return "#" + "".join(f"{round(int(couleur[i:i + 2], 16) * 0.8):02x}" for i in (1, 3, 5))


def _retouche(page, titre):
    """La retouche faite à la main sur ce graphique dans DST (vide s'il n'y en a pas)."""
    return graphiques.lire().get(f"{page}|{titre}", {})


FORMES_R = [16, 17, 15, 18, 3, 6, 8, 4, 1, 2, 0, 5, 10, 9, 7, 13]   # pch : pleines, puis creuses


def formes_actives(sp):
    """Vrai si les formes en plus des couleurs (daltonisme) sont voulues : choix du graphique,
    sinon réglage général des Paramètres."""
    if "formes" in sp:
        return bool(sp["formes"])
    return bool(prefs.lire_config().get("graphiques_formes"))


def info_masquee(sp, nom):
    """Vrai si l'information `nom` (droite de référence, repère…) est masquée sur ce graphique."""
    return nom in (sp.get("masquer") or {}).get("infos", [])


def _arguments(sp, variable, defaut_titre, defaut_y, couleur_defaut=ORANGE):
    """Titre, libellés et couleur d'un graphique R, d'après la retouche."""
    m = sp.get("masquer", {})
    titre = "\"\"" if m.get("titre") else rs(sp["titre"]) if "titre" in sp else defaut_titre
    x = "\"\"" if m.get("x") else rs(sp["x"]) if "x" in sp else rs(variable)
    y = "\"\"" if m.get("y") else rs(sp["y"]) if "y" in sp else defaut_y
    couleurs = list((sp.get("couleurs") or {}).values())
    return titre, x, y, rs(couleurs[0] if couleurs else couleur_defaut)


def barres_r(variable, objet, sp, las=""):
    """Diagramme en barres de `objet` (une table R), avec les retouches de DST quand il y en a :
    titre, libellés, couleur, barre colorée, éléments gardés, valeurs sur les barres."""
    code = []
    if sp.get("garder"):      # le filtre ne touche que le dessin : les tests gardent tout
        code.append(f"affiche <- {objet}[names({objet}) %in% {rv(sp['garder'])}]"
                    "   # éléments gardés dans DST, pour le dessin seulement")
        objet = "affiche"
    titre, x, y, base = _arguments(sp, variable, f"paste(\"Répartition de\", {rs(variable)})",
                                   "\"Effectif\"")
    couleur = base
    colorees = [u for u in sp.get("un", []) if u.get("k") is not None]
    if colorees:
        code.append(f"couleurs <- rep({base}, length({objet}))")
        code += [f"couleurs[names({objet}) == {rs(u['k'])}] <- {rs(u['c'])}" for u in colorees]
        couleur = "couleurs"
    appel = f"barplot({objet}, main = {titre}, xlab = {x}, ylab = {y}, {las}col = {couleur}"
    if colorees:        # le contour suit la couleur, comme dans DST
        code.append(f"bordures <- rep({rs(assombrir(base[1:-1]))}, length({objet}))")
        code += [f"bordures[names({objet}) == {rs(u['k'])}] <- {rs(assombrir(u['c']))}"
                 for u in colorees]
        appel += ", border = bordures"
    elif sp.get("couleurs"):
        appel += f", border = {rs(assombrir(base[1:-1]))}"
    if sp.get("masquer", {}).get("valeurs") is False:
        code += [f"bp <- {appel})", f"text(bp, {objet}, labels = {objet}, pos = 3)"]
    else:
        code.append(appel + ")")
    return code
CENTILES_R = [0, 5, 25, 50, 75, 90, 95]

ELEMENTS_QUANTI = [("resume", "Résumé (moyenne, écart-type, quartiles)", True),
                   ("centiles", "Centiles", True), ("graphique", "Graphiques", True),
                   ("shapiro", "Test de normalité de Shapiro-Wilk et graphique quantile-quantile",
                    True)]
ELEMENTS_QUALI = [("effectifs", "Effectifs et fréquences", True), ("graphique", "Diagramme", True),
                  ("khi2", "Test du khi-deux d'adéquation", True)]


def _choisis(elements, defaut):
    return set(defaut if elements is None else elements)


def _jeu():
    df, types, _partiel, ordres = univarie.jeu_actif()
    return df, types, ordres


def elements_univarie(variable):
    """Cases proposées pour cette variable (identifiant, libellé, cochée par défaut)."""
    df, types, ordres = _jeu()
    genre = univarie.genre_de(variable, types, ordres)
    if genre == "quanti":
        return ELEMENTS_QUANTI
    if genre == "quali":
        return ELEMENTS_QUALI
    if genre == "date":
        return [("effectifs", "Nombre de lignes par mois", True)]
    raise ErreurImport("Une variable de texte libre ou un identifiant n'a pas d'analyse "
                       "univariée.")


def univarie_variable(variable, elements=None, centiles=None):
    df, types, ordres = _jeu()
    if variable not in df.columns:
        raise ErreurImport(f"La variable « {variable} » n'existe pas dans le jeu actuel.")
    permis = {e[0] for e in elements_univarie(variable)}
    choix = _choisis(elements, permis) & permis
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    genre = univarie.genre_de(variable, types, ordres)
    v = rs(variable)
    code = [f"x <- {col(variable)}"]
    if genre == "quanti":
        probs = ", ".join(repr(c / 100) for c in (centiles or CENTILES_R))
        if "resume" in choix:
            code += ["", "# Résumé",
                     "cat(\"Valeurs renseignées :\", sum(!is.na(x)), \"; manquantes :\","
                     " sum(is.na(x)), \"\\n\")", "print(summary(x))",
                     "cat(\"Écart-type :\", sd(x, na.rm = TRUE), \"; variance :\", "
                     "var(x, na.rm = TRUE), \"\\n\")",
                     "# Minimum (Q0), Q1, médiane (Q2), Q3, maximum (Q4)",
                     "print(quantile(x, probs = c(0, 0.25, 0.5, 0.75, 1), na.rm = TRUE))"]
        if "centiles" in choix:
            code += ["", "# Centiles", f"print(quantile(x, probs = c({probs}), na.rm = TRUE))"]
        if "graphique" in choix:
            if variable in univarie.discretes():
                sp = _retouche("univarie", f"Diagramme en barres de {variable}")
                code += ["", "# Variable discrète : un diagramme en barres", "eff <- table(x)"]
                code += barres_r(variable, "eff", sp)
            else:
                sp = _retouche("univarie", f"Histogramme de {variable}")
                titre, xl, yl, coul = _arguments(sp, variable,
                                                 f"paste(\"Histogramme de\", {v})", "\"Effectif\"")
                bord = rs(assombrir(coul[1:-1])) if sp.get("couleurs") else rs("white")
                code += ["", "# Histogramme et boîte à moustaches", "par(mfrow = c(1, 2))",
                         f"hist(x, main = {titre}, xlab = {xl}, ylab = {yl}, col = {coul}, "
                         f"border = {bord})",
                         f"boxplot(x, main = paste(\"Boîte à moustaches de\", {v}), "
                         f"ylab = {v}, col = {rs(ORANGE)})", "par(mfrow = c(1, 1))"]
        if "shapiro" in choix:
            if variable in univarie.discretes():
                code += ["", "# Variable discrète : Shapiro-Wilk est conçu pour des variables "
                         "continues, résultat indicatif"]
            code += ["", f"# Shapiro-Wilk : accepte au plus {univarie.MAX_SHAPIRO} valeurs",
                     "xs <- na.omit(x)",
                     f"if (length(xs) > {univarie.MAX_SHAPIRO}) {{",
                     f"  set.seed({prefs.graine()})   # tirage de {univarie.MAX_SHAPIRO} valeurs",
                     f"  xs <- sample(xs, {univarie.MAX_SHAPIRO})", "}",
                     "print(shapiro.test(xs))",
                     f"qqnorm(xs, main = paste(\"Diagramme quantile-quantile de\", {v}), "
                     "xlab = \"Quantiles théoriques\", ylab = \"Quantiles observés\")"]
            if not info_masquee(_retouche("univarie", f"Graphique quantile-quantile de {variable}"),
                                "Droite de référence"):
                code.append("qqline(xs, col = \"red\")")
    elif genre == "quali":
        ordre = ordres.get(variable)
        if ordre:
            code[0] = f"x <- ordinale({rs(variable)})   # ordinale : rangs → modalités"
        eff = "table(x)" if ordre else "sort(table(x), decreasing = TRUE)"
        code += ["", f"eff <- {eff}"]
        if "effectifs" in choix:
            code += ["print(eff)", "print(round(100 * prop.table(eff), 1))   # fréquences en %"]
            if ordre:
                code += ["print(cumsum(eff))   # effectifs cumulés",
                         "print(round(100 * cumsum(prop.table(eff)), 1))   # cumul en %"]
        if "graphique" in choix:
            sp = _retouche("univarie", f"Diagramme en barres de {variable}")
            code += barres_r(variable, "eff", sp, "las = 2, ")
        if "khi2" in choix:
            code += ["", "# Khi-deux d'adéquation à une répartition égale entre les modalités",
                     "print(chisq.test(eff))"]
    else:
        code += ["", "# Nombre de lignes par mois",
                 "par_mois <- table(format(x, \"%Y-%m\"))", "print(par_mois)",
                 f"plot(par_mois, type = \"h\", main = paste(\"Lignes par mois :\", {v}), "
                 "xlab = \"Mois\", ylab = \"Effectif\")"]
    return {"titre": f"Analyse univariée « {variable} »", "section": "UNIVARIÉE",
            "sous": variable, "code": "\n".join(code), "ordre": list(df.columns).index(variable)}


# ------------------------------------------------------------------------- bivariée
ELEMENTS_BIVARIE = [("test", "Test choisi par DST", True),
                    ("complementaires", "Tests complémentaires (normalité, variances…)", True),
                    ("graphique", "Graphique", True)]


def bivarie_analyse(a, b, elements=None):
    r = bivarie.analyse(a, b, forcer=True)
    a, b = r["a"], r["b"]
    choix = _choisis(elements, [e[0] for e in ELEMENTS_BIVARIE])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    fin = r["arbre"]["fin"]
    va, vb = rs(a), rs(b)
    code = [f"d <- df[complete.cases(df[, c({va}, {vb})]), ]"]
    if r["cas"] == "qq":
        methode = "pearson" if "Pearson" in fin else "spearman"
        if "test" in choix:
            ex = ", exact = FALSE" if methode == "spearman" else ""
            code += ["", f"# {fin}", f"print(cor.test(d[[{va}]], d[[{vb}]], method = "
                     f"{rs(methode)}{ex}))"]
        if "complementaires" in choix:
            code += ["", "# Normalité de chaque variable (Shapiro-Wilk, 5 000 valeurs au plus)",
                     f"print(shapiro.test(head(d[[{va}]], {univarie.MAX_SHAPIRO})))",
                     f"print(shapiro.test(head(d[[{vb}]], {univarie.MAX_SHAPIRO})))"]
        if "graphique" in choix:
            code += ["", f"plot(d[[{va}]], d[[{vb}]], main = paste({va}, \"et\", {vb}), "
                     f"xlab = {va}, ylab = {vb}, pch = 19, col = adjustcolor({rs(ORANGE)}, 0.5))",
                     f"abline(lm(d[[{vb}]] ~ d[[{va}]]), col = \"red\")"]
    elif r["cas"] == "ll":
        code += ["", f"tab <- table(d[[{va}]], d[[{vb}]])", "print(tab)"]
        if "test" in choix:
            appel = "fisher.test(tab)" if "Fisher" in fin else "chisq.test(tab)"
            if "Spearman" in fin:   # ordinales : les colonnes contiennent déjà les rangs
                appel = (f"cor.test(d[[{va}]], d[[{vb}]], method = \"spearman\", "
                         "exact = FALSE)")
            code += [f"# {fin}", f"print({appel})"]
        if "complementaires" in choix and "Spearman" in fin:
            code += ["", "# Tau-b de Kendall (adapté aux nombreux ex æquo)",
                     f"print(cor.test(d[[{va}]], d[[{vb}]], method = \"kendall\", "
                     "exact = FALSE))"]
        if "complementaires" in choix:
            code += ["", "# Effectifs attendus (le khi-deux est peu fiable sous 5) et V de Cramér",
                     "print(round(chisq.test(tab)$expected, 1))",
                     "khi <- suppressWarnings(chisq.test(tab, correct = FALSE)$statistic)",
                     "v <- sqrt(khi / (sum(tab) * (min(dim(tab)) - 1)))",
                     "cat(\"V de Cramér :\", v, \"\\n\")"]
        if "graphique" in choix:
            code += ["", f"barplot(t(prop.table(tab, 1)), legend.text = TRUE, main = paste({va}, "
                     f"\"selon\", {vb}), xlab = {va}, ylab = \"Part\")"]
    else:
        code += [f"d <- data.frame(y = d[[{va}]], g = factor(d[[{vb}]]))   # y = {a} ; g = {b}"]
        if "test" in choix:
            appel = {"Test t de Student": "t.test(y ~ g, data = d, var.equal = TRUE)",
                     "Test t de Welch": "t.test(y ~ g, data = d)",
                     "Test de Mann-Whitney": "wilcox.test(y ~ g, data = d, exact = FALSE)",
                     "ANOVA à un facteur": "summary(aov(y ~ g, data = d))",
                     "ANOVA de Welch (variances inégales)": "oneway.test(y ~ g, data = d)",
                     "Test de Kruskal-Wallis": "kruskal.test(y ~ g, data = d)"}[fin]
            code += ["", f"# {fin}", f"print({appel})"]
            code += _taille_effet(fin)
            if r.get("post_hoc"):
                code += ["# Quels groupes diffèrent ?"]
                if "ANOVA à un" in fin:
                    code += ["print(TukeyHSD(aov(y ~ g, data = d)))"]
                elif "Welch" in fin:
                    code += [paquets("rstatix"), "print(games_howell_test(d, y ~ g))"]
                else:
                    code += ["print(pairwise.wilcox.test(d$y, d$g, p.adjust.method = \"holm\", "
                             "exact = FALSE))"]
        if "complementaires" in choix:
            code += ["", "# Normalité par groupe et égalité des variances (Levene : paquet car)",
                     "print(tapply(d$y, d$g, function(v) if (length(v) >= 3) "
                     "shapiro.test(head(v, 5000))$p.value else NA))",
                     paquets("car"), "print(leveneTest(y ~ g, data = d))"]
            if fin in ("Test t de Student", "Test t de Welch"):
                code += ["# Test de Fisher : rapport des variances des deux groupes",
                         "print(var.test(y ~ g, data = d))"]
        if "graphique" in choix:
            code += ["", f"boxplot(y ~ g, data = d, main = paste({va}, \"selon\", {vb}), "
                     f"xlab = {vb}, ylab = {va}, col = {rs(ORANGE)}, las = 2)"]
    if "test" in choix:
        code += ["", "# Affichés dans DST mais pas reproduits ici : l'intervalle de confiance",
                 "# de la taille d'effet (ou de la corrélation) et l'analyse de sensibilité",
                 "# (le même test sans les valeurs atypiques)."]
    return {"titre": f"Bivariée « {a} » et « {b} »", "section": "BIVARIÉE", "sous": f"{a} / {b}",
            "code": "\n".join(code), "ordre": 0}


def _taille_effet(test):
    """Le R de la taille d'effet que DST affiche sous le test (d, η², r ou ε²)."""
    if test in ("Test t de Student", "Test t de Welch"):
        return ["# Taille d'effet : d de Cohen (le signe dépend de l'ordre des groupes)",
                "gs <- split(d$y[!is.na(d$y)], d$g[!is.na(d$y)])",
                "sp <- sqrt(((length(gs[[1]]) - 1) * var(gs[[1]]) + (length(gs[[2]]) - 1) * "
                "var(gs[[2]])) / (length(gs[[1]]) + length(gs[[2]]) - 2))",
                "cat(\"d de Cohen :\", (mean(gs[[1]]) - mean(gs[[2]])) / sp, \"\\n\")"]
    if test == "Test de Mann-Whitney":
        return ["# Taille d'effet : r = |2U / (n1 n2) - 1|",
                "gs <- split(d$y[!is.na(d$y)], d$g[!is.na(d$y)])",
                "u <- unname(wilcox.test(gs[[1]], gs[[2]], exact = FALSE)$statistic)",
                "cat(\"r :\", abs(2 * u / (length(gs[[1]]) * length(gs[[2]])) - 1), \"\\n\")"]
    if test == "Test de Kruskal-Wallis":
        return ["# Taille d'effet : ε² = H / (n - 1)",
                "h <- unname(kruskal.test(y ~ g, data = d)$statistic)",
                "cat(\"ε² :\", h / (sum(complete.cases(d)) - 1), \"\\n\")"]
    return ["# Taille d'effet : η² = variance entre les groupes / variance totale",
            "dd <- na.omit(d)",
            "ssb <- sum(tapply(dd$y, dd$g, function(v) length(v) * (mean(v) - mean(dd$y))^2))",
            "cat(\"η² :\", ssb / sum((dd$y - mean(dd$y))^2), \"\\n\")"]


# ------------------------------------------------------------------ multivariée
ELEMENTS_CORRELATIONS = [("matrice", "Matrice de corrélations", True),
                         ("pvalues", "p-values", True), ("graphique", "Carte de chaleur", True),
                         ("kmo_bartlett", "KMO et test de Bartlett", False),
                         ("vif", "Facteurs d'inflation de la variance (VIF)", False)]


def correlations(variables, methode="pearson", elements=None):
    if not isinstance(variables, list) or len(set(variables)) < 2:
        raise ErreurImport("Choisis au moins 2 variables.")
    choix = _choisis(elements, [e[0] for e in ELEMENTS_CORRELATIONS if e[2]])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    m = rs(methode)
    code = [f"vars <- {rv(variables)}", "x <- df[, vars]",
            f"mc <- cor(x, use = \"pairwise.complete.obs\", method = {m})"]
    if "matrice" in choix:
        code += ["print(round(mc, 2))"]
    if "pvalues" in choix:
        code += ["", "# p-value de chaque paire (lignes complètes pour la paire)",
                 "p <- matrix(NA, length(vars), length(vars), dimnames = list(vars, vars))",
                 "for (i in vars) for (j in vars) if (i != j) {",
                 f"  p[i, j] <- cor.test(x[[i]], x[[j]], method = {m}, exact = FALSE)$p.value",
                 "}", "print(signif(p, 3))"]
    if "graphique" in choix:
        code += ["", f"heatmap(mc, Rowv = NA, Colv = NA, symm = TRUE, scale = \"none\", "
                 f"main = {rs('Corrélations (' + methode + ')')}, margins = c(10, 10))"]
    if "kmo_bartlett" in choix:
        code += ["", "# Adéquation à une analyse factorielle", paquets("psych"),
                 "print(KMO(x))", "print(cortest.bartlett(cor(na.omit(x)), n = nrow(na.omit(x))))"]
    if "vif" in choix:
        code += ["", "# VIF : 1 / (1 - R²) en expliquant chaque variable par les autres",
                 "vif <- sapply(vars, function(v) 1 / (1 - summary(lm(reformulate(",
                 "  paste0(\"`\", setdiff(vars, v), \"`\"), paste0(\"`\", v, \"`\")), "
                 "data = x))$r.squared))", "print(round(vif, 2))"]
    return {"titre": f"Corrélations ({methode}, {len(variables)} variables)",
            "section": "MULTIVARIÉE", "sous": "Corrélations", "code": "\n".join(code), "ordre": 0}


ELEMENTS_ACP = [("valeurs_propres", "Valeurs propres et inertie", True),
                ("eboulis", "Éboulis", True), ("variables", "Cercle des corrélations", True),
                ("individus", "Projection des individus", True)]
ELEMENTS_AFCM = [("valeurs_propres", "Valeurs propres et inertie", True),
                 ("variables", "Modalités", True), ("individus", "Individus", False)]


def acp(variables, colorer=None, axes=None, elements=None):
    choix = _choisis(elements, [e[0] for e in ELEMENTS_ACP])
    if not isinstance(variables, list) or len(variables) < 2 or not choix:
        raise ErreurImport("Choisis au moins 2 variables et un élément.")
    code = [f"vars <- {rv(variables)}", "x <- na.omit(df[, vars])   # lignes complètes",
            "acp <- prcomp(x, scale. = TRUE)   # variables centrées-réduites"]
    if "valeurs_propres" in choix:
        code += ["", "# Valeurs propres, part d'inertie et cumul", "vp <- acp$sdev^2",
                 "print(data.frame(valeur_propre = round(vp, 3), inertie_pct = round(100 * vp / "
                 "sum(vp), 1),\n  cumul_pct = round(100 * cumsum(vp) / sum(vp), 1)))"]
    if "eboulis" in choix:
        code += ["", "# Éboulis (la ligne rouge est le critère de Kaiser : valeur propre = 1)",
                 "barplot(acp$sdev^2, names.arg = seq_along(acp$sdev),\n"
                 "  main = \"Éboulis des valeurs propres\",\n"
                 "  xlab = \"Axe\", ylab = \"Valeur propre\")",
                 "abline(h = 1, col = \"red\")"]
    if "variables" in choix:
        code += ["", "# Cercle des corrélations (axes 1 et 2)",
                 "cc <- cor(x, acp$x[, 1:2])",
                 "plot(cc, xlim = c(-1, 1), ylim = c(-1, 1), asp = 1, "
                 "main = \"Cercle des corrélations\",\n  xlab = \"Axe 1\", ylab = \"Axe 2\")",
                 "symbols(0, 0, circles = 1, inches = FALSE, add = TRUE)",
                 "arrows(0, 0, cc[, 1], cc[, 2], length = 0.1)",
                 "text(cc[, 1], cc[, 2], rownames(cc), pos = 3)"]
    if "individus" in choix:
        coul = ""
        if colorer:
            code += ["", f"# Couleur selon « {colorer} »",
                     f"groupe <- factor(df[[{rs(colorer)}]][complete.cases(df[, vars])])"]
            coul = ", col = as.integer(groupe)"
        code += ["", "plot(acp$x[, 1], acp$x[, 2], main = \"Projection des individus\", "
                 f"xlab = \"Axe 1\", ylab = \"Axe 2\", pch = 19{coul})"]
    if axes:
        code += ["", f"# DST affichait {axes} axe(s) ; `summary(acp)` détaille tous les axes."]
    return {"titre": f"ACP ({len(variables)} variables)", "section": "MULTIVARIÉE",
            "sous": "ACP", "code": "\n".join(code), "ordre": 1}


ELEMENTS_TSNE = [("carte", "Carte t-SNE des lignes", True)]


def tsne(variables, colorer=None, perplexite=None, elements=None):
    choix = _choisis(elements, [e[0] for e in ELEMENTS_TSNE])
    if not isinstance(variables, list) or len(variables) < 2 or not choix:
        raise ErreurImport("Choisis au moins 2 variables et un élément.")
    res = multivarie.tsne(variables, colorer, perplexite)
    code = [paquets("Rtsne"), f"vars <- {rv(variables)}",
            "x <- na.omit(df[, vars])   # lignes complètes"]
    if colorer:
        code.append(f"groupe <- factor(df[[{rs(colorer)}]][complete.cases(df[, vars])])")
    if res["echantillon"]:
        code += [f"set.seed({prefs.graine()})   # DST travaille sur un tirage de {res['utilises']} "
                 "lignes (limite réglable)",
                 f"garde <- sort(sample(nrow(x), {res['utilises']}))", "x <- x[garde, ]"]
        if colorer:
            code.append("groupe <- groupe[garde]")
    aspect = ", pch = 19"
    if colorer:
        aspect = ", col = as.integer(groupe)"
        if formes_actives(_retouche("tsne", "Carte t-SNE des lignes")):
            aspect += f", pch = {rv(FORMES_R)}[as.integer(groupe)]"
        else:
            aspect += ", pch = 19"
    code += [f"set.seed({prefs.graine()})",
             "# Rtsne n'est pas l'implémentation de scikit-learn utilisée par DST : la carte a la",
             "# même lecture mais pas exactement le même dessin.",
             f"tsne <- Rtsne(scale(x), perplexity = {res['perplexite']}, check_duplicates = FALSE)",
             "plot(tsne$Y, main = \"Carte t-SNE des lignes\", xlab = \"Dimension 1\", "
             f"ylab = \"Dimension 2\"{aspect})"]
    return {"titre": f"t-SNE ({len(variables)} variables)", "section": "MULTIVARIÉE",
            "sous": "t-SNE", "code": "\n".join(code), "ordre": 1}


def afcm(variables, colorer=None, axes=None, elements=None):
    choix = _choisis(elements, [e[0] for e in ELEMENTS_AFCM if e[2]])
    if not isinstance(variables, list) or len(variables) < 2 or not choix:
        raise ErreurImport("Choisis au moins 2 variables et un élément.")
    code = [paquets("FactoMineR"), f"vars <- {rv(variables)}", "x <- na.omit(df[, vars])",
            f"mca <- MCA(x, ncp = {axes or 5}, graph = FALSE)"]
    if "valeurs_propres" in choix:
        code += ["", "print(round(mca$eig, 3))   # valeur propre, % d'inertie, cumul"]
    if "variables" in choix:
        code += ["", "plot(mca, invisible = \"ind\", title = \"AFCM : modalités\")"]
    if "individus" in choix:
        code += ["", "plot(mca, invisible = \"var\", title = \"AFCM : individus\")"]
    if colorer:
        code += ["", f"# DST colorait selon « {colorer} » : essaie habillage = {rs(colorer)} "
                 "avec plot.MCA(mca, habillage = ...) en ajoutant cette variable à `x`."]
    return {"titre": f"AFCM ({len(variables)} variables)", "section": "MULTIVARIÉE",
            "sous": "AFCM", "code": "\n".join(code), "ordre": 2}


ELEMENTS_MULTIPLES = [("tableau", "Tableau des p-values brutes et corrigées", True),
                      ("graphique", "Graphique des p-values corrigées", True)]


def multiples_analyse(variables, elements=None):
    r = multiples.analyser(variables)
    choix = _choisis(elements, [e[0] for e in ELEMENTS_MULTIPLES])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    code = ["# Chaque paire reçoit le test choisi par DST, puis les p-values sont corrigées.",
            "# (Si une paire croise une variable quantitative et une qualitative, la qualitative",
            "# est celle qui définit les groupes.)",
            "pv <- function(a, b, test) {",
            "  d <- df[complete.cases(df[, c(a, b)]), ]",
            "  if (is.numeric(d[[a]]) && !is.numeric(d[[b]])) { z <- data.frame(y = d[[a]], "
            "g = factor(d[[b]])) }",
            "  else { z <- data.frame(y = d[[b]], g = factor(d[[a]])) }",
            "  tests <- list(",
            "    \"Corrélation de Pearson\" = function() cor.test(d[[a]], d[[b]], method = "
            "\"pearson\"),",
            "    \"Corrélation de Spearman\" = function() cor.test(d[[a]], d[[b]], method = "
            "\"spearman\", exact = FALSE),",
            "    \"Corrélation de Spearman (ordinales)\" = function() cor.test(d[[a]], d[[b]], "
            "method = \"spearman\", exact = FALSE),",
            "    \"Test exact de Fisher\" = function() fisher.test(table(d[[a]], d[[b]])),",
            "    \"Khi-deux d'indépendance\" = function() chisq.test(table(d[[a]], d[[b]])),",
            "    \"Test t de Student\" = function() t.test(y ~ g, data = z, var.equal = TRUE),",
            "    \"Test t de Welch\" = function() t.test(y ~ g, data = z),",
            "    \"Test de Mann-Whitney\" = function() "
            "wilcox.test(y ~ g, data = z, exact = FALSE),",
            "    \"ANOVA à un facteur\" = function() list(p.value = "
            "summary(aov(y ~ g, data = z))[[1]][1, 5]),",
            "    \"ANOVA de Welch (variances inégales)\" = function() "
            "oneway.test(y ~ g, data = z),",
            "    \"Test de Kruskal-Wallis\" = function() kruskal.test(y ~ g, data = z))",
            "  tests[[test]]()$p.value",
            "}",
            "paires <- data.frame(",
            "  a = c(" + ", ".join(rs(x["a"]) for x in r["paires"]) + "),",
            "  b = c(" + ", ".join(rs(x["b"]) for x in r["paires"]) + "),",
            "  test = c(" + ", ".join(rs(x["test"]) for x in r["paires"]) + "),",
            "  stringsAsFactors = FALSE)",
            "paires$p_brute <- mapply(pv, paires$a, paires$b, paires$test)",
            "paires$p_bonferroni <- p.adjust(paires$p_brute, method = \"bonferroni\")",
            "paires$p_holm <- p.adjust(paires$p_brute, method = \"holm\")",
            "paires$p_bh <- p.adjust(paires$p_brute, method = \"BH\")   # Benjamini-Hochberg"]
    if "tableau" in choix:
        code += ["print(paires, digits = 3)"]
    if "graphique" in choix:
        code += ["", "barplot(-log10(pmax(paires$p_holm, 1e-300)),",
                 "        names.arg = paste(paires$a, paires$b, sep = \" × \"),",
                 f"        las = 2, col = {rs(ORANGE)}, ylab = \"-log10(p corrigée, Holm)\",",
                 "        main = \"Tests multiples\")",
                 f"abline(h = -log10({prefs.limite('seuil_alpha')}), lty = 2)"]
    return {"titre": f"Tests multiples ({len(variables)} variables, {r['m']} paires)",
            "section": "BIVARIÉE", "sous": "Tests multiples", "code": "\n".join(code), "ordre": 1}
