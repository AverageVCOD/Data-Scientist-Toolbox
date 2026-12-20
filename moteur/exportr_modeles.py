"""Code R des modèles : régression, classification, K-means, série temporelle."""
import archi_regression
import cah
import clustering
import modeles
import reglages as prefs
import regression
import serie
import univarie
from reglages import ErreurImport
from exportr import col, lignes_decoupage, paquets, rs, rv
from exportr_stats import FORMES_R, _retouche, formes_actives, info_masquee
from exportr_stats import ORANGE, _choisis

FORMULE = ('formule <- reformulate(paste0("`", vars, "`"), response = paste0("`", cible, "`"))')

# les modèles qui travaillent sur des nombres : variables qualitatives en 0/1,
# puis centrées-réduites
MATRICE = '''x_train <- model.matrix(formule, train)[, -1, drop = FALSE]
x_test <- model.matrix(formule, test)[, -1, drop = FALSE]
centre <- colMeans(x_train); echelle <- apply(x_train, 2, sd); echelle[echelle == 0] <- 1
x_train <- scale(x_train, centre, echelle); x_test <- scale(x_test, centre, echelle)
colnames(x_train) <- colnames(x_test) <- make.names(colnames(x_train))'''

ACTIVATIONS_R = {"relu": "function(x) log(1 + exp(x))", "gelu": "function(x) log(1 + exp(x))",
                 "leaky": "function(x) log(1 + exp(x))", "tanh": "\"tanh\"",
                 "sigmoid": "\"logistic\"", "linear": "function(x) x"}


def _pch_groupes(k):
    """Une forme par groupe quand les formes (dyschromatopsie) sont voulues, sinon des ronds."""
    if formes_actives({}) and 2 <= k <= len(FORMES_R):
        return "c(" + ", ".join(str(f) for f in FORMES_R[:k]) + ")[km$cluster]"
    return "19"


def _activation(couches):
    act = couches[0]["act"] if couches else "relu"
    note = "" if act in ("tanh", "sigmoid", "linear") else \
        "   # ReLU n'existe pas dans neuralnet : softplus, une version lissée"
    return ACTIVATIONS_R[act], note


# ------------------------------------------------------------------------ régression
ELEMENTS_REGRESSION = [("modele", "Ajustement du modèle", True),
                       ("metriques", "Erreurs sur le jeu de test", True),
                       ("graphique", "Valeurs observées et prédites", True)]


def regression_modele(mid, elements=None):
    res = regression.lire(mid)
    if not res:
        raise ErreurImport("Entraîne d'abord cette méthode : DST écrit le code du modèle que "
                           "tu as réellement obtenu.")
    choix = _choisis(elements, [e[0] for e in ELEMENTS_REGRESSION])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    if not res.get("split"):
        raise ErreurImport("Relance ce modèle : le code R reprend le découpage exact utilisé "
                           "par DST, et ce résultat est antérieur à cette fonction.")
    kind = res["kind"]
    cible, variables = res["cible"], res["variables"]
    graine = res["graine"]
    code = [f"cible <- {rs(cible)}", f"vars <- {rv(variables)}", FORMULE,
            "d <- df[, c(cible, vars)]",
            "d <- d[complete.cases(d), ]   # lignes incomplètes ignorées",
            lignes_decoupage(res["split"]),
            "train <- parts$train; test <- parts$test", ""]
    if kind == "lineaire":
        code += ["fit <- lm(formule, data = train)", "print(summary(fit))",
                 "pred <- predict(fit, newdata = test)"]
    elif kind in ("ridge", "lasso"):
        a = 0 if kind == "ridge" else 1
        code += [paquets("glmnet"), "x_train <- model.matrix(formule, train)[, -1, drop = FALSE]",
                 "x_test <- model.matrix(formule, test)[, -1, drop = FALSE]",
                 f"# lambda choisi par validation croisée (glmnet n'a pas la même échelle que le "
                 f"alpha de DST : {res['alpha']})",
                 f"cv <- cv.glmnet(x_train, train[[cible]], alpha = {a}, nfolds = 5)",
                 "print(coef(cv, s = \"lambda.min\"))",
                 "pred <- as.numeric(predict(cv, newx = x_test, s = \"lambda.min\"))"]
    else:
        rg = (res.get("reseau") or {}).get("reglages") or {}
        couches = rg.get("couches", [16, 8])
        code += [paquets("neuralnet"), MATRICE,
                 "y_mu <- mean(train[[cible]]); y_sd <- sd(train[[cible]])",
                 "dtrain <- data.frame(y = (train[[cible]] - y_mu) / y_sd, x_train)",
                 "f <- reformulate(colnames(x_train), response = \"y\")",
                 f"set.seed({graine})",
                 "# Le réseau de DST est un MLP PyTorch : neuralnet s'en approche",
                 f"nn <- neuralnet(f, data = dtrain, hidden = {rv(couches)}, linear.output = TRUE,",
                 "                stepmax = 1e6, act.fct = \"tanh\")",
                 "pred <- as.numeric(predict(nn, as.data.frame(x_test))) * y_sd + y_mu"]
    code += ["", "y <- test[[cible]]"]
    if "metriques" in choix:
        code += ["rmse <- sqrt(mean((y - pred)^2)); mae <- mean(abs(y - pred))",
                 "r2 <- 1 - sum((y - pred)^2) / sum((y - mean(y))^2)",
                 "cat(\"RMSE :\", rmse, \"; MAE :\", mae, \"; R² :\", r2, \"\\n\")"]
    if "graphique" in choix:
        code += [f"plot(y, pred, main = paste(\"Valeurs observées et prédites :\", cible), "
                 f"xlab = \"Observé\", ylab = \"Prédit\", pch = 19,\n     col = adjustcolor("
                 f"{rs(ORANGE)}, 0.5))"]
        page = "mlpreg" if kind == "mlp" else kind
        if not info_masquee(_retouche(page, "Prédit contre observé"),
                            "Droite idéale (prédit = observé)"):
            code.append("abline(0, 1, col = \"red\")")
    nom = res["nom"]
    return {"titre": f"{nom} : « {cible} »", "section": "RÉGRESSION",
            "sous": nom, "code": "\n".join(code), "kind": kind,
            "ordre": list(regression.KINDS).index(kind)}


# --------------------------------------------------------------------- classification
ELEMENTS_CLASSIFICATION = [("modele", "Ajustement du modèle", True),
                           ("matrice", "Matrice de confusion et réussite", True),
                           ("reference", "Comparaison avec la réponse la plus fréquente", True)]


def _hp(spec, mid):
    res = modeles.resultat(mid)
    if res and res.get("reglages"):
        rg = res["reglages"]
        return rg.get("hp") or rg, bool(res.get("reglages", {}).get("optuna", {}).get("essais"))
    return spec["hp"], False


def _code_classe(kind, hp, spec, k):
    """Lignes R qui ajustent le modèle et créent `pred` (jeu de test) et `fit`."""
    if kind == "logreg":
        return [paquets("nnet"), f"# decay ≈ 1 / (C × lignes) : approximation de la régularisation "
                f"C = {hp['C']} de scikit-learn",
                f"fit <- multinom(formule, data = train, maxit = {int(hp['max_iter'])}, "
                f"decay = 1 / ({hp['C']} * nrow(train)), trace = FALSE)",
                "pred <- predict(fit, newdata = test)"]
    if kind == "cart":
        prof = int(hp["max_depth"]) or 30
        return [paquets("rpart"), f"fit <- rpart(formule, data = train, method = \"class\", "
                f"control = rpart.control(maxdepth = {prof}, minbucket = {int(hp['min_leaf'])}, "
                "cp = 0))", "plot(fit, main = \"Arbre de décision\"); text(fit, cex = 0.7)",
                "pred <- predict(fit, newdata = test, type = \"class\")"]
    if kind == "rf":
        note = "   # R n'a pas de profondeur maximale" if int(hp["max_depth"]) else ""
        return [paquets("randomForest"), f"set.seed({prefs.graine()})",
                f"fit <- randomForest(formule, data = train, ntree = {int(hp['n_arbres'])}, "
                f"nodesize = {int(hp['min_leaf'])}){note}",
                "pred <- predict(fit, newdata = test)"]
    if kind == "boost":
        prof = int(hp["max_depth"]) or 6
        base = (f"n.trees = {int(hp['n_iter'])}, shrinkage = {hp['lr']}, "
                f"interaction.depth = {prof}")
        if k == 2:
            return [paquets("gbm"), f"set.seed({prefs.graine()})",
                    "lev <- levels(train[[cible]])",
                    "train$y01 <- as.numeric(train[[cible]] == lev[2])",
                    "fit <- gbm(reformulate(paste0(\"`\", vars, \"`\"), response = \"y01\"), "
                    f"data = train,\n  distribution = \"bernoulli\", {base})",
                    f"p <- predict(fit, newdata = test, n.trees = {int(hp['n_iter'])}, "
                    "type = \"response\")", "pred <- factor(ifelse(p > 0.5, lev[2], lev[1]), "
                    "levels = lev)"]
        return [paquets("gbm"), f"set.seed({prefs.graine()})",
                f"fit <- gbm(formule, data = train, distribution = \"multinomial\", {base})",
                f"p <- predict(fit, newdata = test, n.trees = {int(hp['n_iter'])}, "
                "type = \"response\")[, , 1]",
                "pred <- factor(colnames(p)[max.col(p)], levels = levels(train[[cible]]))"]
    if kind == "nb":
        return [paquets("e1071"), "fit <- naiveBayes(formule, data = train)",
                "pred <- predict(fit, newdata = test)"]
    if kind == "svm":
        noyau = "radial" if hp.get("noyau") else "linear"
        gamma = f", gamma = {hp['gamma']}" if hp.get("noyau") and hp.get("gamma") else ""
        return [paquets("e1071"), f"set.seed({prefs.graine()})",
                f"fit <- svm(formule, data = train, kernel = \"{noyau}\", cost = {hp['C']}"
                f"{gamma}, probability = TRUE)", "pred <- predict(fit, newdata = test)"]
    if kind == "knn":
        return [paquets("class"), MATRICE,
                f"pred <- knn(x_train, x_test, cl = train[[cible]], k = {int(hp['k'])})"]
    couches = spec.get("hidden") or [{"n": 16, "act": "relu"}, {"n": 8, "act": "relu"}]
    act, note = _activation(couches)
    return [paquets("neuralnet"), MATRICE,
            "niveaux <- levels(train[[cible]])",
            "Y <- sapply(niveaux, function(n) as.numeric(train[[cible]] == n))",
            "colnames(Y) <- make.names(niveaux)", "dtrain <- data.frame(Y, x_train)",
            "f <- reformulate(colnames(x_train),",
            "  response = paste(colnames(Y), collapse = \" + \"))",
            f"set.seed({prefs.graine()})",
            "# Le MLP de DST est écrit avec PyTorch : neuralnet s'en approche (pas d'Adam)",
            f"fit <- neuralnet(f, data = dtrain, hidden = {rv([c['n'] for c in couches])}, "
            f"linear.output = FALSE,\n  stepmax = 1e6, act.fct = {act}){note}",
            "p <- predict(fit, as.data.frame(x_test))",
            "pred <- factor(niveaux[max.col(p)], levels = niveaux)"]


def classification_modele(mid, elements=None):
    spec = modeles.modele(mid)
    erreurs = modeles.problemes(spec)
    if erreurs:
        raise ErreurImport("Ce modèle n'est pas complet : " + erreurs[0])
    choix = _choisis(elements, [e[0] for e in ELEMENTS_CLASSIFICATION])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    df = univarie.jeu_actif()[0]
    res = modeles.resultat(mid)
    if not res or not res.get("split"):
        raise ErreurImport("Entraîne d'abord ce modèle (ou relance-le) : le code R reprend le "
                           "découpage exact utilisé par DST.")
    cible, variables = spec["cible"], spec["vars"]
    k = int(df[cible].dropna().nunique())
    hp, optuna = _hp(spec, mid)
    code = [f"cible <- {rs(cible)}", f"vars <- {rv(variables)}", FORMULE,
            "d <- df[, c(cible, vars)]",
            "d <- d[complete.cases(d), ]   # lignes incomplètes ignorées",
            "d[[cible]] <- factor(d[[cible]])",
            lignes_decoupage(res["split"]),
            "train <- parts$train; test <- parts$test", ""]
    if optuna:
        code.insert(0, "# Réglages retenus par la recherche automatique (Optuna) de DST.")
    code += _code_classe(spec["kind"], hp, spec, k)
    if "modele" in choix and spec["kind"] in ("logreg", "rf", "nb"):
        code += ["print(fit)"]
    if "matrice" in choix:
        code += ["", "reel <- test[[cible]]", "print(table(Reel = reel, Predit = pred))",
                 "cat(\"Réussite sur le jeu de test :\", round(mean(pred == reel), 3), \"\\n\")"]
    if "reference" in choix:
        code += ["# Un modèle qui répondrait toujours la classe la plus fréquente (apprentissage)",
                 "plus_frequente <- names(which.max(table(train[[cible]])))",
                 "cat(\"Réponse la plus fréquente :\", round(mean(test[[cible]] == "
                 "plus_frequente), 3), \"\\n\")"]
    ordre = list(modeles.KINDS).index(spec["kind"])
    return {"titre": f"{spec['nom']} : « {cible} »",
            "section": "CLASSIFICATION SUPERVISÉE", "sous": spec["nom"],
            "code": "\n".join(code), "ordre": ordre, "kind": spec["kind"]}


# ------------------------------------------------------------------------ clustering
ELEMENTS_KMEANS = [("choix_k", "Choix de k (silhouette)", True),
                   ("groupes", "Groupes et profils", True)]


def kmeans(mid, elements=None):
    res = clustering.lire(mid) if mid else None
    if not res:
        raise ErreurImport("Lance d'abord K-means : DST écrit le code de l'analyse que tu as "
                           "réellement obtenue.")
    choix = _choisis(elements, [e[0] for e in ELEMENTS_KMEANS])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    code = [paquets("cluster"), f"vars <- {rv(res['variables'])}",
            "x <- na.omit(df[, vars])", "xs <- scale(x)   # variables centrées-réduites",
            f"set.seed({res['graine']})", ""]
    if "choix_k" in choix:
        code += ["# Silhouette moyenne selon k (sur 2 000 lignes au plus)",
                 "idx <- if (nrow(xs) > 2000) sample(nrow(xs), 2000) else seq_len(nrow(xs))",
                 "d <- dist(xs[idx, ])",
                 "sil <- sapply(2:10, function(k) mean(silhouette(kmeans(xs[idx, ], k, nstart = 10)"
                 "$cluster, d)[, 3]))",
                 "plot(2:10, sil, type = \"b\", main = \"Silhouette moyenne selon k\", "
                 "xlab = \"k\", ylab = \"Silhouette\")", ""]
    if "groupes" in choix:
        code += [f"k <- {res['k']}   # nombre de groupes retenu dans DST",
                 "km <- kmeans(xs, centers = k, nstart = 10)", "print(table(km$cluster))",
                 "print(aggregate(x, list(groupe = km$cluster), mean))   # profil des groupes",
                 f"plot(prcomp(xs)$x[, 1:2], col = km$cluster, pch = {_pch_groupes(res['k'])}, "
                 "main = \"Groupes projetés sur les 2 premiers axes\", xlab = \"Axe 1\", "
                 "ylab = \"Axe 2\")"]
    return {"titre": f"{res['nom']} ({len(res['variables'])} variables, k = {res['k']})",
            "section": "CLASSIFICATION NON SUPERVISÉE", "sous": res["nom"],
            "code": "\n".join(code), "ordre": 0}


# ------------------------------------------------------------------------------------ CAH
ELEMENTS_CAH = [("arbre", "Arbre des fusions (dendrogramme)", True),
                ("groupes", "Groupes et profil", True)]
LIEN_R = {"ward": "ward.D2", "complete": "complete", "average": "average", "single": "single"}


def cah_modele(mid, elements=None):
    res = cah.lire(mid) if mid else None
    if not res:
        raise ErreurImport("Lance d'abord la CAH : DST écrit le code de l'analyse que tu as "
                           "réellement obtenue.")
    choix = _choisis(elements, [e[0] for e in ELEMENTS_CAH])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    code = [f"vars <- {rv(res['variables'])}", "x <- na.omit(df[, vars])",
            "xs <- scale(x)   # variables centrées-réduites",
            f"arbre <- hclust(dist(xs), method = {rs(LIEN_R[res['lien']])})", ""]
    if "arbre" in choix:
        code += [f"plot(arbre, labels = FALSE, hang = -1, "
                 f"main = \"Dendrogramme ({res['lien']})\", xlab = \"\", sub = \"\")",
                 f"rect.hclust(arbre, k = {res['k']}, border = \"red\")   # la coupure", ""]
    if "groupes" in choix:
        code += [f"k <- {res['k']}   # nombre de groupes retenu dans DST",
                 "groupe <- cutree(arbre, k = k)", "print(table(groupe))",
                 "print(aggregate(x, list(groupe = groupe), mean))   # profil des groupes",
                 "library(cluster)   # paquet livré avec R",
                 "cat(\"Silhouette moyenne :\", round(mean(silhouette(groupe, dist(xs))[, 3]), "
                 "3), \"\\n\")"]
    return {"titre": f"{res['nom']} ({len(res['variables'])} variables, {res['k']} groupes)",
            "section": "CLASSIFICATION NON SUPERVISÉE", "sous": res["nom"],
            "code": "\n".join(code), "ordre": 1}


# ------------------------------------------------------ architecture de régression (étages)
ELEMENTS_ARCHI_REG = [("modele", "Entraînement des étages et scores", True)]
AJUSTER_R = '''ajuster <- function(kind, X, y, Xnew) {   # ajuste un modèle, prédit `Xnew`
  if (kind == "lineaire") {
    return(predict(lm(y ~ ., data.frame(y = y, X)), data.frame(Xnew)))
  }
  if (kind %in% c("ridge", "lasso")) {
    cv <- cv.glmnet(X, y, alpha = if (kind == "ridge") 0 else 1, nfolds = 5)
    return(as.numeric(predict(cv, Xnew, s = "lambda.min")))
  }
  m <- nnet(X, y, size = 8, linout = TRUE, decay = 1e-4, maxit = 300, trace = FALSE)
  as.numeric(predict(m, Xnew))
}

hors_plis <- function(kind, X, y, plis = 5) {   # prédictions « hors-plis » du jeu d'entraînement
  pli <- sample(rep(seq_len(plis), length.out = length(y)))
  oof <- numeric(length(y))
  for (k in seq_len(plis)) {
    oof[pli == k] <- ajuster(kind, X[pli != k, , drop = FALSE], y[pli != k],
                             X[pli == k, , drop = FALSE])
  }
  oof
}

scores <- function(y, p) c(R2 = 1 - sum((y - p)^2) / sum((y - mean(y))^2),
                           RMSE = sqrt(mean((y - p)^2)), MAE = mean(abs(y - p)))'''


def architecture_reg(aid, elements=None):
    import modeles as M
    a = M.architecture(aid)
    res = archi_regression.lire(aid)
    if not res or res.get("sig") != archi_regression._signature(a):
        raise ErreurImport("Entraîne d'abord cette architecture : DST écrit le code de ce que "
                           "tu as réellement obtenu.")
    inscrits = {m["id"]: m for m in regression.modeles()}
    code = [paquets("glmnet", "nnet"), f"cible <- {rs(a['cible'])}",
            f"vars <- {rv(a['variables'])}",
            "d <- df[complete.cases(df[, c(cible, vars)]), c(cible, vars)]",
            f"set.seed({prefs.graine()})", "ordre <- sample(nrow(d))",
            f"nt <- round(nrow(d) * {regression.part_test()})",
            "test_i <- ordre[seq_len(nt)]; train_i <- ordre[-seq_len(nt)]",
            "y <- d[[cible]]",
            "X <- model.matrix(reformulate(paste0(\"`\", vars, \"`\")), d)[, -1, drop = FALSE]",
            "centre <- colMeans(X[train_i, , drop = FALSE])   # centrage-réduction (entraînement)",
            "echelle <- apply(X[train_i, , drop = FALSE], 2, sd); echelle[echelle == 0] <- 1",
            "X <- scale(X, centre, echelle)", "", AJUSTER_R, "", "sorties <- list()",
            "resultats <- list()", ""]
    alimentent = {u for e in a["etages"] for m in e["modeles"] for u in a["liens"].get(m, [])}
    for i, e in enumerate(a["etages"], 1):
        for mid in e["modeles"]:
            ups = archi_regression._ups(a, mid)
            tr = ", ".join(["X[train_i, , drop = FALSE]"] +
                           [f"{rs('pred_' + u)} = sorties[[{rs(u)}]]$train" for u in ups])
            te = ", ".join(["X[test_i, , drop = FALSE]"] +
                           [f"{rs('pred_' + u)} = sorties[[{rs(u)}]]$test" for u in ups])
            kind = inscrits[mid]["kind"]
            recoit = f" (reçoit : {', '.join(inscrits[u]['nom'] for u in ups)})" if ups else ""
            code += [f"# Étage {i} : {inscrits[mid]['nom']}{recoit}",
                     f"Xtr <- cbind({tr})", f"Xte <- cbind({te})",
                     f"pred <- ajuster({rs(kind)}, Xtr, y[train_i], Xte)"]
            if mid in alimentent:
                code += [f"sorties[[{rs(mid)}]] <- list(train = hors_plis({rs(kind)}, Xtr, "
                         "y[train_i]), test = pred)"]
            code += [f"resultats[[{rs(inscrits[mid]['nom'])}]] <- scores(y[test_i], pred)", ""]
    code += ["print(round(do.call(rbind, resultats), 3))   # scores sur le jeu de test",
             "cat(\"Référence (toujours la moyenne) : RMSE =\", round(sqrt(mean((y[test_i] - "
             "mean(y[train_i]))^2)), 3), \"\\n\")",
             "# Le réseau de neurones de R (nnet, une couche) diffère de celui de DST : "
             "les scores peuvent varier."]
    return {"titre": f"Architecture « {a['nom']} » (régression)", "section": "ARCHITECTURES",
            "sous": a["nom"], "code": "\n".join(code), "ordre": 0}


# --------------------------------------------------------------------- série temporelle
ELEMENTS_SERIE = [("serie", "Graphique de la série", True),
                  ("decomposition", "Décomposition (tendance, saison, reste)", True),
                  ("acf", "Autocorrélation (ACF et PACF)", True),
                  ("test", "Test des modèles sur la fin de la série", True),
                  ("prevision", "Prévision de l'avenir (meilleur modèle)", True)]
BY = {"jour": "day", "semaine": "week", "mois": "month", "trimestre": "quarter", "année": "year"}
AGG_R = {"moyenne": "mean", "somme": "sum", "dernière valeur": "function(v) tail(v, 1)"}
PREVISION_R = {"naif": "as.numeric(naive({y}, h = h)$mean)",
               "saisonnier": "as.numeric(snaive({y}, h = h)$mean)",
               "moyenne": "rep(mean(tail({y}, w)), h)", "ses": "as.numeric(ses({y}, h = h)$mean)",
               "holt": "as.numeric(holt({y}, h = h)$mean)",
               "hw": "as.numeric(forecast(HoltWinters({y}, seasonal = {saison}), h = h)$mean)"}


def serie_temporelle(params, elements=None):
    res = serie.analyser(params.get("date"), params.get("valeur"), params.get("pas"),
                         params.get("agregation", "moyenne"), params.get("saison"),
                         params.get("test"), params.get("horizon"),
                         bool(params.get("multiplicatif")))
    choix = _choisis(elements, [e[0] for e in ELEMENTS_SERIE])
    if not choix:
        raise ErreurImport("Coche au moins un élément à ajouter.")
    m, n_test, h = res["saison"] or 1, res["test"]["n"], res["prevision"]["horizon"]
    saison = "multiplicative" if res["multiplicatif"] else "additive"
    code = [paquets("forecast"), f"date <- as.Date({col(res['date'])})",
            f"d <- data.frame(date = date, y = {col(res['valeur'])})",
            "d <- d[complete.cases(d), ]",
            f"d$periode <- as.Date(cut(d$date, breaks = {rs(BY[res['pas']])}))",
            f"s <- aggregate(y ~ periode, data = d, FUN = {AGG_R[res['agregation']]})",
            f"toutes <- seq(min(s$periode), max(s$periode), by = {rs(BY[res['pas']])})",
            "s <- merge(data.frame(periode = toutes), s, all.x = TRUE)   # périodes vides : NA",
            f"y <- ts(na.interp(s$y), frequency = {m})   # comblées par interpolation",
            f"valeur <- {rs(res['valeur'])}", ""]
    if "serie" in choix:
        code += ["plot(y, main = paste(\"Série :\", valeur), xlab = \"Période\", ylab = valeur)"]
    if "decomposition" in choix:
        code += [f"plot(decompose(y, type = {rs(saison)}), xlab = \"Période\")   # exige "
                 "au moins deux saisons complètes"] if res["saison"] else \
            ["# Pas de saison retenue dans DST : pas de décomposition saisonnière."]
    if "acf" in choix:
        seuils = "Seuils de significativité"
        sans_seuil = any(info_masquee(_retouche("serie", t), seuils)
                         for t in ("Autocorrélation", "Autocorrélation partielle"))
        ci = ", ci = 0" if sans_seuil else ""
        code += ["par(mfrow = c(1, 2))", f"acf(y, main = \"Autocorrélation (ACF)\"{ci})",
                 f"pacf(y, main = \"Autocorrélation partielle (PACF)\"{ci})",
                 "par(mfrow = c(1, 1))"]
    modeles_ids = [x["id"] for x in res["test"]["modeles"]]
    if "test" in choix:
        prev = ", ".join(f"{k} = " + PREVISION_R[k].format(y="train", saison=rs(saison))
                         for k in modeles_ids)
        code += ["", f"h <- {n_test}   # {n_test} dernières périodes gardées de côté",
                 "train <- ts(head(as.numeric(y), length(y) - h), frequency = frequency(y))",
                 "reel <- tail(as.numeric(y), h)",
                 "w <- max(2, min(frequency(y), length(train) %/% 2))   # fenêtre moyenne mobile",
                 f"prev <- list({prev})",
                 "erreurs <- sapply(prev, function(p) sqrt(mean((reel - p)^2)))",
                 "print(round(sort(erreurs), 3))   # RMSE : le plus petit est le meilleur"]
    if "prevision" in choix:
        best = res["meilleur"]
        appel = {"naif": "naive(y, h = h)", "saisonnier": "snaive(y, h = h)",
                 "ses": "ses(y, h = h)", "holt": "holt(y, h = h)",
                 "hw": f"forecast(HoltWinters(y, seasonal = {rs(saison)}), h = h)"}.get(best)
        if appel:
            bande = _retouche("serie", f"Prévision de {res['valeur']}")
            pi = ", PI = FALSE" if info_masquee(bande, "Zone d'incertitude de la prévision") else ""
            code += ["", f"h <- {h}   # périodes à prévoir", f"fc <- {appel}",
                     "plot(fc, main = paste(\"Prévision de\", valeur), xlab = \"Période\", "
                     f"ylab = valeur{pi})", "print(fc)"]
        else:
            code += ["", f"h <- {h}", "w <- max(2, min(frequency(y), length(y) %/% 2))",
                     "print(rep(mean(tail(y, w)), h))   # moyenne mobile : dernières valeurs"]
    return {"titre": f"Série temporelle « {res['valeur']} » par {res['pas']}",
            "section": "SÉRIE TEMPORELLE", "sous": res["valeur"], "code": "\n".join(code),
            "ordre": 0}
