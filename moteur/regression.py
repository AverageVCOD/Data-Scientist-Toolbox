"""Régression (V1) : régression linéaire, Ridge et Lasso.

Tout ce qui est affiché est calculé pour de vrai (S10). Le jeu de test n'est utilisé qu'une
fois, pour rapporter le score final ; le coefficient de régularisation de Ridge et de Lasso est
choisi par validation croisée sur l'entraînement seulement. Les lignes où la cible ou une
variable utilisée est vide sont ignorées et comptées (T38).
"""
import hashlib
import importlib.util
import json
import re
import time

import numpy as np

import arret
import donnees
import reglages as prefs
from reglages import ErreurImport

lim = prefs.limite

MOTEUR = 2
MAX_COEFS_COURBES = 12      # coefficients tracés sur le chemin de régularisation
DOSSIER = prefs.ESPACE / "regression"
KINDS = {"lineaire": "Régression linéaire", "ridge": "Ridge", "lasso": "Lasso", "mlp": "MLP"}


def _f(x, n=6):
    x = float(x)
    return round(x, n) if np.isfinite(x) else None


REGISTRE = DOSSIER / "modeles.json"
NOM_MAX = 40


def _lire_registre():
    """Les modèles de régression enregistrés : [{"id", "kind", "nom"}]. Les résultats d'avant les
    modèles nommés (un fichier par méthode) sont repris sous leur nom de méthode."""
    try:
        liste = json.loads(REGISTRE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        liste = []
    connus = {m["id"] for m in liste}
    for kind, nom in KINDS.items():
        if kind not in connus and (DOSSIER / f"{kind}.json").exists() \
                and not (DOSSIER / f"{kind}.supprime").exists():
            liste.append({"id": kind, "kind": kind, "nom": nom})
    return liste


def _ecrire_registre(liste):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    REGISTRE.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")


def modeles():
    """Les modèles de régression, dans l'ordre de création."""
    return _lire_registre()


def _modele(mid):
    for m in _lire_registre():
        if m["id"] == mid:
            return m
    raise ErreurImport("Ce modèle de régression n'existe pas (ou plus).")


def kind_de(mid):
    """La méthode (lineaire, ridge, lasso, mlp) d'un modèle."""
    return _modele(mid)["kind"]


def _nom_valide(nom, liste, sauf=None):
    nom = " ".join(str(nom or "").split())
    if not nom:
        raise ErreurImport("Donne un nom au modèle.")
    if len(nom) > NOM_MAX:
        raise ErreurImport(f"Le nom du modèle fait au plus {NOM_MAX} caractères.")
    if any(m["nom"].lower() == nom.lower() and m["id"] != sauf for m in liste):
        raise ErreurImport(f"Un modèle s'appelle déjà « {nom} » : choisis un autre nom.")
    return nom


def creer(kind, nom=None):
    """Crée un modèle vide de cette méthode ; le nom par défaut est « Ridge 2 », « Ridge 3 »…"""
    if kind not in KINDS:
        raise ErreurImport("Cette méthode de régression n'existe pas.")
    liste = _lire_registre()
    if not nom:
        n = 1 + sum(1 for m in liste if m["kind"] == kind)
        nom = KINDS[kind] if n == 1 else f"{KINDS[kind]} {n}"
        while any(m["nom"].lower() == nom.lower() for m in liste):
            n += 1
            nom = f"{KINDS[kind]} {n}"
    nom = _nom_valide(nom, liste)
    n = 1
    while any(m["id"] == f"{kind}{n if n > 1 else ''}" for m in liste):
        n += 1
    mid = f"{kind}{n if n > 1 else ''}"
    liste.append({"id": mid, "kind": kind, "nom": nom})
    (DOSSIER / f"{mid}.supprime").unlink(missing_ok=True)
    _ecrire_registre(liste)
    return {"id": mid, "kind": kind, "nom": nom}


def renommer(mid, nom):
    liste = _lire_registre()
    m = _modele(mid)
    m["nom"] = _nom_valide(nom, liste, sauf=mid)
    _ecrire_registre([m if x["id"] == mid else x for x in liste])
    res = _lire_resultat(mid)
    if res:
        res["nom"] = m["nom"]
        (DOSSIER / f"{mid}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return m


def supprimer(mid):
    """Supprime un modèle de régression : son résultat, son historique et son nom."""
    _modele(mid)
    import archi_regression
    archi_regression.retirer_modele(mid)
    _ecrire_registre([m for m in _lire_registre() if m["id"] != mid])
    for nom in (f"{mid}.json", f"{mid}_historique.json"):
        (DOSSIER / nom).unlink(missing_ok=True)
    if mid in KINDS:     # un résultat d'avant les noms ne doit pas être repris une seconde fois
        (DOSSIER / f"{mid}.supprime").write_text("", encoding="utf-8")
    return {"vide": True}


def colonnes():
    """Colonnes avec leur rôle possible : cible numérique, variables numériques/catégories/dates."""
    if donnees.etat().get("vide"):
        return None
    res = []
    for c in donnees.colonnes_actives():
        t = prefs.famille(c)
        cible = t == "numérique" and c["uniques"] >= 10
        raison_cible = "" if cible else {
            "numérique": "moins de 10 valeurs différentes : c'est plutôt une classification",
            "catégorielle": "une variable qualitative : c'est une classification",
            "date": "une date",
            "texte": "du texte libre", "identifiant": "un identifiant"}.get(t, "")
        var = t in ("numérique", "catégorielle", "date")
        raison_var = "" if var else {
            "texte": "le texte libre n'est pas encore pris en charge par DST",
            "identifiant": "un identifiant est ignoré par les modèles"}.get(t, "")
        if t == "texte" and c.get("indice"):
            raison_var = c["indice"]
        res.append({"nom": c["nom"], "type": c["type"], "uniques": c["uniques"],
                    "na_pct": c["na_pct"], "cible_ok": cible, "raison_cible": raison_cible,
                    "var_ok": var, "raison_var": raison_var})
    return {"colonnes": res, "part_test": part_test(),
            "methodes": [{"id": k, "nom": v} for k, v in KINDS.items()],
            "optuna": importlib.util.find_spec("optuna") is not None}


# ------------------------------------------------------------------ découpage
def part_test():
    """Part des lignes gardée pour mesurer le modèle : celle du découpage du projet. La régression
    n'a pas de jeu de validation (Ridge et Lasso valident à l'intérieur de l'entraînement) : la
    part de validation éventuelle rejoint l'entraînement."""
    return prefs.lire_decoupage()["test"]


# ------------------------------------------------------------------ préparation
def _preparer(cible, variables):
    import entrainer
    from sklearn.model_selection import train_test_split
    df, types, _ = donnees.jeu()
    if cible not in df.columns:
        raise ErreurImport(f"La variable « {cible} » n'existe pas dans le jeu de données actuel.")
    if types[cible] != "numérique":
        raise ErreurImport(f"« {cible} » n'est pas une variable quantitative : une régression "
                           "prédit un nombre.")
    variables = [v for v in variables if v != cible]
    inconnues = [v for v in variables if v not in df.columns]
    if inconnues:
        raise ErreurImport(f"Variable inconnue : « {inconnues[0]} ».")
    if not variables:
        raise ErreurImport("Choisis au moins une variable pour prédire la cible.")
    for v in variables:
        if types[v] not in ("numérique", "catégorielle", "date"):
            raise ErreurImport(f"« {v} » ({types[v]}) ne peut pas servir de variable.")
    brut = df[cible]
    ok = brut.notna()
    cible_vides = int((~ok).sum())
    df = df[ok].reset_index(drop=True)
    complet = df[variables].notna().all(axis=1)
    incompletes = int((~complet).sum())
    df = df[complet].reset_index(drop=True)
    y = df[cible].astype(float).to_numpy()
    if len(df) < lim('min_lignes_modele'):
        raise ErreurImport(f"Il faut au moins {lim('min_lignes_modele')} lignes complètes "
        f"(cible et variables "
                           f"renseignées) ; il en reste {len(df)} après avoir ignoré celles qui "
                           "ont une valeur manquante.")
    if float(np.std(y)) < 1e-12:
        raise ErreurImport(f"« {cible} » est constante : il n'y a rien à prédire.")
    tr, te = train_test_split(np.arange(len(y)), test_size=part_test(),
                              random_state=prefs.graine())
    prepro = entrainer.Prepro(variables, types).fit(df.iloc[np.sort(tr)])
    X = prepro.transform(df).astype("float64")
    garder, echelles, groupes = _colonnes_utiles(prepro, types)
    X = X[:, garder]
    noms = [prepro.noms[i] for i in garder]
    if X.shape[1] >= len(tr):
        raise ErreurImport("Il y a plus de colonnes que de lignes d'entraînement : retire des "
                           "variables (une qualitative à nombreuses modalités crée une colonne par "
                           "valeur).")
    parts = {"train": np.sort(tr), "test": np.sort(te)}
    return {"X": X, "y": y, "noms": noms, "echelles": echelles, "parts": parts,
            "vides": (cible_vides, incompletes), "prepro": prepro, "variables": variables,
            "refs": _references(prepro, types), "groupes": groupes}


def _colonnes_utiles(prepro, types):
    """Retire une colonne par variable catégorielle (la catégorie de référence, la plus
    fréquente) pour que le modèle ne soit pas redondant avec sa constante.
    Renvoie aussi (moyenne, écart-type) de chaque colonne gardée, pour revenir aux unités, et les
    colonnes gardées de chaque variable (pour mesurer son importance)."""
    garder, mus_sds, pos, groupes = [], [], 0, {}
    for v in prepro.variables:
        p, t = prepro.params[v], types[v]
        debut = len(garder)
        if t == "catégorielle":
            n = len(p["cats"]) + (1 if p["autre"] else 0)
            garder += list(range(pos + 1, pos + n))
            mus_sds += [(0.0, 1.0)] * (n - 1)
        else:
            n = len(p["stats"])
            garder += list(range(pos, pos + n))
            mus_sds += [(m, s) for m, s in p["stats"]]
        groupes[v] = list(range(debut, len(garder)))
        pos += n
    return garder, np.array(mus_sds, dtype="float64").reshape(-1, 2), groupes


def _references(prepro, types):
    return {v: str(prepro.params[v]["cats"][0]) for v in prepro.variables
            if types[v] == "catégorielle" and prepro.params[v]["cats"]}


# --------------------------------------------------------------------- calculs
def _metriques(y, pred):
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    return {"r2": _f(r2_score(y, pred)), "rmse": _f(np.sqrt(mean_squared_error(y, pred))),
            "mae": _f(mean_absolute_error(y, pred)), "n": int(len(y))}


def _vif(Xtr):
    """Facteur d'inflation de la variance de chaque colonne (None si la colonne est constante)."""
    sd = Xtr.std(axis=0)
    ok = sd > 1e-12
    res = [None] * Xtr.shape[1]
    if ok.sum() < 2:
        return res
    corr = np.corrcoef(Xtr[:, ok], rowvar=False)
    inv = np.diag(np.linalg.pinv(corr))
    for i, v in zip(np.flatnonzero(ok), inv):
        res[i] = _f(max(v, 1.0), 3)
    return res


def _paires_correlees(Xtr, noms, seuil=0.9):
    sd = Xtr.std(axis=0)
    ok = np.flatnonzero(sd > 1e-12)
    if len(ok) < 2:
        return []
    corr = np.corrcoef(Xtr[:, ok], rowvar=False)
    paires = []
    for a in range(len(ok)):
        for b in range(a + 1, len(ok)):
            if abs(corr[a, b]) >= seuil:
                paires.append({"a": noms[ok[a]], "b": noms[ok[b]], "r": _f(corr[a, b], 3)})
    return sorted(paires, key=lambda p: -abs(p["r"]))[:10]


def _ols_tests(Xtr, ytr, coef, intercept):
    """Test de Fisher global, p-values de chaque coefficient et normalité des résidus."""
    from scipy import stats
    n, p = Xtr.shape
    pred = Xtr @ coef + intercept
    res = ytr - pred
    rss, tss = float(res @ res), float(((ytr - ytr.mean()) ** 2).sum())
    ddl = n - p - 1
    sorties = {"fisher": None, "shapiro": None, "p_coef": [None] * p}
    if ddl < 1 or tss <= 0:
        return sorties
    r2 = max(0.0, 1 - rss / tss)
    if r2 < 1:
        F = (r2 / p) / ((1 - r2) / ddl)
        sorties["fisher"] = {"F": _f(F, 4), "ddl1": p, "ddl2": ddl,
                             "p": _f(stats.f.sf(F, p, ddl), 6)}
    X1 = np.hstack([np.ones((n, 1)), Xtr])
    cov = (rss / ddl) * np.linalg.pinv(X1.T @ X1)
    se = np.sqrt(np.maximum(np.diag(cov), 0))[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(se > 0, coef / se, 0.0)
    sorties["p_coef"] = [_f(2 * stats.t.sf(abs(v), ddl), 6) for v in t]
    echantillon = res if len(res) <= 5000 else \
        np.random.default_rng(prefs.graine()).choice(res, 5000)
    if np.std(echantillon) > 1e-12:
        w, pv = stats.shapiro(echantillon)
        sorties["shapiro"] = {"W": _f(w, 4), "p": _f(pv, 6), "n": int(len(echantillon)),
                              "normaux": bool(pv >= 0.05)}
    return sorties


def _choisir_ridge(Xtr, ytr, alpha):
    from sklearn.linear_model import Ridge
    from sklearn.model_selection import KFold
    grille = np.logspace(-3, 3, 40)      # de 0,001 à 1 000 (variables réduites)
    erreurs = []
    plis = list(KFold(lim('plis'), shuffle=True, random_state=prefs.graine()).split(Xtr))
    for a in grille:
        arret.point()
        e = [np.mean((ytr[v] - Ridge(alpha=a).fit(Xtr[t], ytr[t]).predict(Xtr[v])) ** 2)
             for t, v in plis]
        erreurs.append(float(np.sqrt(np.mean(e))))
    choisi = float(alpha) if alpha else float(grille[int(np.argmin(erreurs))])
    chemin = [Ridge(alpha=a).fit(Xtr, ytr).coef_ for a in grille]
    return choisi, {"alphas": [float(a) for a in grille], "rmse": [_f(e) for e in erreurs]}, \
        np.array(chemin)


def _choisir_lasso(Xtr, ytr, alpha):
    from sklearn.linear_model import LassoCV, lasso_path
    from sklearn.model_selection import KFold
    Xc, yc = Xtr - Xtr.mean(axis=0), ytr - ytr.mean()
    maxi = max(float(np.abs(Xc.T @ yc).max()) / len(ytr), 1e-12)
    grille0 = maxi * np.logspace(0, -3, 60)      # du coefficient qui met tout à zéro à 1/1000
    cv = LassoCV(alphas=grille0,
                 cv=KFold(lim('plis'), shuffle=True, random_state=prefs.graine()),
                 max_iter=20000).fit(Xtr, ytr)
    grille = np.asarray(cv.alphas_)
    rmse = np.sqrt(cv.mse_path_.mean(axis=1))
    choisi = float(alpha) if alpha else float(cv.alpha_)
    _, coefs, _ = lasso_path(Xc, yc, alphas=grille, max_iter=20000)     # sans constante : centré
    ordre = np.argsort(grille)
    return choisi, {"alphas": [float(a) for a in grille[ordre]],
                    "rmse": [_f(e) for e in rmse[ordre]]}, coefs.T[ordre]


def _equation(cible, intercept, coefs, noms, echelles):
    """La formule en unités d'origine : la cible prédite en fonction des variables."""
    termes = []
    for c, nom, (mu, sd) in zip(coefs, noms, echelles):
        if c == 0:
            continue
        brut = c / sd
        intercept -= brut * mu
        termes.append((brut, f"[{nom}]" if " = " in nom else nom))
    termes.sort(key=lambda t: -abs(t[0]))
    txt = f"{cible} ≈ {_nb(intercept)}"
    for brut, nom in termes[:8]:
        txt += f" {'+' if brut >= 0 else '−'} {_nb(abs(brut))} × {nom}"
    if len(termes) > 8:
        txt += f" … ({len(termes) - 8} autre(s) terme(s) dans le tableau)"
    return txt, _f(intercept, 6)


def _nb(x):
    """4 chiffres significatifs, jamais en notation scientifique (−5,537e+04)."""
    import numpy as np
    if x == 0:
        return "0"
    return np.format_float_positional(x, precision=4, unique=False, fractional=False,
                                      trim="-").replace(".", ",")


def _echantillon(n):
    if n <= lim('points_max'):
        return np.arange(n)
    rng = np.random.default_rng(prefs.graine())
    return np.sort(rng.choice(n, lim('points_max'), replace=False))


def cle(kind, cible, variables, reglage):
    contenu = json.dumps([MOTEUR, kind, cible, sorted(variables), reglage, part_test(),
                          prefs.graine(), donnees.signature()], ensure_ascii=False)
    return hashlib.sha1(contenu.encode("utf-8")).hexdigest()[:12]


def _reglages_mlp(brut, n_train):
    """Réglages du réseau : ceux du mode simple, ou ceux du mode avancé après vérification."""
    import reseau_regression
    rec = reseau_regression.recommande(n_train)
    if not brut:
        return rec, False
    rg = dict(rec)
    try:
        couches = [int(c) for c in brut.get("couches", rec["couches"])]
        rg.update(couches=couches, epochs=int(brut.get("epochs", rec["epochs"])),
                  lr=float(brut.get("lr", rec["lr"])))
    except (TypeError, ValueError):
        raise ErreurImport("Les réglages du réseau doivent être des nombres.")
    if not 1 <= len(rg["couches"]) <= 6 or any(not 1 <= c <= 256 for c in rg["couches"]):
        raise ErreurImport("Le réseau doit avoir de 1 à 6 couches de 1 à 256 neurones.")
    if not 5 <= rg["epochs"] <= 2000:
        raise ErreurImport("Le nombre maximal de passages doit être entre 5 et 2 000.")
    if not 1e-5 <= rg["lr"] <= 1:
        raise ErreurImport("La vitesse d'apprentissage doit être entre 0,00001 et 1.")
    return rg, rg != rec


def _importance(modele, X, y, groupes, test):
    """Importance par permutation : de combien l'erreur du test augmente quand on brouille une
    variable (ses colonnes ensemble). Mesurée sur le test, 5 brouillages, graine du projet."""
    from sklearn.metrics import mean_squared_error
    Xt, yt = X[test], y[test]
    base = float(np.sqrt(mean_squared_error(yt, modele.predict(Xt))))
    rng = np.random.RandomState(prefs.graine())
    res = []
    for nom, cols in groupes.items():
        if not cols:
            continue
        pertes = []
        for _ in range(5):
            Xp = Xt.copy()
            Xp[:, cols] = Xp[rng.permutation(len(Xp))][:, cols]
            pertes.append(np.sqrt(mean_squared_error(yt, modele.predict(Xp))) - base)
        res.append({"nom": nom, "importance": _f(np.mean(pertes)), "ecart": _f(np.std(pertes))})
    return sorted(res, key=lambda r: -(r["importance"] or 0))


def entrainer(mid, cible, variables, alpha=None, reglages=None, optuna=False):
    """Ajuste le modèle `mid`, mesure tout et enregistre le résultat. Renvoie le résultat."""
    from sklearn.linear_model import Lasso, LinearRegression, Ridge
    kind = kind_de(mid)
    if alpha is not None:
        try:
            alpha = float(alpha)
        except (TypeError, ValueError):
            raise ErreurImport("Le coefficient de régularisation doit être un nombre.")
        if not 1e-6 <= alpha <= 1e6:
            raise ErreurImport("Le coefficient de régularisation doit être entre 0,000001 "
                               "et 1 000 000.")
    D = _preparer(cible, variables)
    arret.point()
    X, y, noms, parts = D["X"], D["y"], D["noms"], D["parts"]
    tr = parts["train"]
    Xtr, ytr = X[tr], y[tr]
    chemin = cv = reseau = courbes = importance = None
    coef, tests = None, {"fisher": None, "shapiro": None, "p_coef": [None] * len(noms)}
    if kind == "mlp":
        import reseau_regression
        alpha = None
        rg, manuel = _reglages_mlp(reglages, len(tr))
        essais = None
        if optuna and not manuel:
            rg, essais = reseau_regression.optimiser(Xtr, ytr, rg, prefs.graine())
        modele, courbes, infos = reseau_regression.ajuster(Xtr, ytr, rg, prefs.graine())
        reseau = {"reglages": rg, "manuel": manuel, "optuna": essais, **infos}
        importance = _importance(modele, X, y, D["groupes"], parts["test"])
    elif kind == "lineaire":
        alpha = None
        modele = LinearRegression().fit(Xtr, ytr)
    else:
        choisir = _choisir_ridge if kind == "ridge" else _choisir_lasso
        alpha, cv, trajets = choisir(Xtr, ytr, alpha)
        modele = (Ridge(alpha=alpha) if kind == "ridge"
                  else Lasso(alpha=alpha, max_iter=20000)).fit(Xtr, ytr)
        garde = np.argsort(-np.abs(modele.coef_))[:MAX_COEFS_COURBES]
        chemin = {"alphas": cv["alphas"],
                  "series": [{"nom": noms[j], "valeurs": [_f(v) for v in trajets[:, j]]}
                             for j in garde], "choisi": alpha}
    lignes, texte, origine, vif = [], None, None, [None] * len(noms)
    if kind != "mlp":
        coef, b0 = modele.coef_.astype("float64"), float(modele.intercept_)
        if kind == "lineaire":
            tests = _ols_tests(Xtr, ytr, coef, b0)
        vif = _vif(Xtr)
        texte, origine = _equation(cible, b0, coef, noms, D["echelles"])
        lignes = [{"nom": n, "coef_std": _f(c), "coef": _f(c / s, 6), "p": p, "vif": v,
                   "nul": bool(c == 0)}
                  for n, c, (_, s), p, v in zip(noms, coef, D["echelles"], tests["p_coef"], vif)]
    mets = {nom: _metriques(y[ix], modele.predict(X[ix]))
            for nom, ix in parts.items() if ix is not None}
    base = _metriques(y[parts["test"]], np.full(len(parts["test"]), float(ytr.mean())))
    te = parts["test"]
    pred_te = modele.predict(X[te])
    ech = _echantillon(len(te))
    res = {"moteur": MOTEUR, "id": mid, "kind": kind, "nom": _modele(mid)["nom"], "cible": cible,
           "variables": D["variables"], "alpha": _f(alpha, 8) if alpha else None,
           "alpha_manuel": False, "donnees": donnees.signature(),
           "part_test": part_test(), "graine": prefs.graine(),
           "split": {"test": [int(i) + 1 for i in te]},
           "n": {"utilisees": int(len(y)), "cible_vides": D["vides"][0],
                 "incompletes": D["vides"][1], **{k: int(len(v)) for k, v in parts.items()}},
           "metriques": mets, "reference": base, "intercept": origine, "equation": texte,
           "references": D["refs"], "coefs": lignes, "chemin": chemin, "cv": cv,
           "reseau": reseau, "courbes": courbes, "importance": importance,
           "points": {"obs": [_f(v) for v in y[te][ech]], "pred": [_f(v) for v in pred_te[ech]],
                      "echantillon": bool(len(te) > lim('points_max'))},
           "tests": {"fisher": tests["fisher"], "shapiro": tests["shapiro"]},
           "paires": _paires_correlees(Xtr, noms),
           "decroche": [] if coef is None else [n for n, c in zip(noms, coef) if c == 0]}
    res["alpha_manuel"] = bool(res["alpha"] is not None and cv is not None
                               and not np.isclose(res["alpha"], _auto(cv)))
    res["avis"] = _avis(res, vif)
    manuel = reseau["reglages"] if reseau and reseau["manuel"] else None
    if reseau and reseau["optuna"]:
        manuel = "optuna"
    res["cle"] = cle(kind, cible, D["variables"], alpha if res["alpha_manuel"] else manuel)
    arret.point()
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / f"{mid}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    _noter_historique(mid, res)
    return {**res, "a_jour": True}




def _noter_historique(mid, res):
    """Ajoute le bilan de ce calcul à l'historique de la méthode (chiffres copiés)."""
    t = res["metriques"]["test"]
    suite = historique(mid)["entrees"][::-1]
    suite.append({"t": time.time(), "cible": res["cible"], "n_vars": len(res["variables"]),
                  "r2": t["r2"], "rmse": t["rmse"], "mae": t["mae"],
                  "rmse_reference": res["reference"]["rmse"], "n_test": res["n"]["test"],
                  "n_train": res["n"]["train"], "part_test": res["part_test"],
                  "donnees": res["donnees"], "alpha": res["alpha"],
                  "optuna": bool(res["reseau"] and res["reseau"]["optuna"])})
    (DOSSIER / f"{mid}_historique.json").write_text(
        json.dumps(suite[-lim('historique_max'):], ensure_ascii=False), encoding="utf-8")


def historique(mid):
    """Calculs successifs du modèle, du plus récent au plus ancien."""
    _modele(mid)
    try:
        suite = json.loads((DOSSIER / f"{mid}_historique.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        suite = []
    return {"entrees": list(reversed(suite)), "donnees_actuelles": donnees.signature()}


def _auto(cv):
    return cv["alphas"][int(np.argmin([e if e is not None else np.inf for e in cv["rmse"]]))]


def _avis(res, vif):
    """Phrases de lecture : seulement ce qui est mesuré, jamais de promesse."""
    avis = []
    m, ref = res["metriques"], res["reference"]
    test = m["test"]
    if test["rmse"] is not None and ref["rmse"] and test["rmse"] >= 0.95 * ref["rmse"]:
        avis.append("Sur le test, le modèle ne fait pas mieux que de prédire toujours la moyenne "
                    "de l'entraînement : les variables choisies n'expliquent pas (ou presque "
                    "pas) la cible.")
    if m["train"]["r2"] is not None and test["r2"] is not None \
            and m["train"]["r2"] - test["r2"] > 0.10:
        avis.append(f"Le R² est nettement plus bas sur le test ({_nb(test['r2'])}) que sur "
                    f"l'entraînement ({_nb(m['train']['r2'])}) : le modèle colle trop aux "
                    "données qu'il a vues (surapprentissage). Moins de variables, ou Ridge/Lasso, "
                    "peuvent aider.")
    fortes = [v for v in vif if v is not None and v > 10]
    if res["kind"] == "lineaire" and (fortes or res["paires"]):
        liees = [f"« {p['a']} » et « {p['b']} »" for p in res["paires"][:3]]
        trop = [f"« {ligne['nom']} »" for ligne in res["coefs"]
                if ligne.get("vif") is not None and ligne["vif"] > 10]
        nommees = ("Les plus liées : " + ", ".join(liees) + "." if liees
                   else "Variables concernées : " + ", ".join(trop[:5]) + ".") if (liees or trop) \
            else ""
        avis.append("Certaines variables sont très liées entre elles (multicolinéarité). "
                    + (nommees + " " if nommees else "")
                    + "Les coefficients deviennent instables et difficiles à interpréter. Ridge "
                    "(qui les partage) ou Lasso (qui en retire) y répondent.")
    if res["kind"] == "mlp" and res["reseau"]["arret_precoce"]:
        avis.append(f"L'entraînement s'est arrêté au passage {res['reseau']['epochs_faits']} : "
                    "l'erreur sur les données mises de côté ne baissait plus (le réseau retenu "
                    f"est celui du passage {res['reseau']['meilleure']}).")
    sh = res["tests"]["shapiro"]
    if sh and not sh["normaux"]:
        avis.append("Les résidus ne semblent pas normaux (test de Shapiro-Wilk) : les p-values "
                    "des coefficients sont à lire avec prudence, surtout avec peu de lignes. "
                    "Les prédictions, elles, restent valables.")
    if res["kind"] == "lasso" and res["decroche"]:
        avis.append(f"Lasso a mis à zéro {len(res['decroche'])} coefficient(s) sur "
                    f"{len(res['coefs'])} : ces variables ne servent pas à la prédiction.")
    return avis


def _lire_resultat(mid):
    try:
        return json.loads((DOSSIER / f"{mid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def lire(mid):
    """Dernier résultat enregistré pour ce modèle, et s'il est encore valable."""
    _modele(mid)
    res = _lire_resultat(mid)
    if res is None:
        return None
    a_jour = res.get("moteur") == MOTEUR and res.get("donnees") == donnees.signature() \
        and res.get("part_test") == part_test() and res.get("graine") == prefs.graine()
    return {**res, "id": mid, "a_jour": bool(a_jour)}


def _nom_par_defaut(m):
    base = KINDS[m["kind"]]
    return m["nom"] == base or bool(re.fullmatch(re.escape(base) + r" \d+", m["nom"]))


def purger_vides(garder=None):
    """Retire les modèles jamais calculés, jamais renommés et absents des architectures : un
    modèle est créé à son premier calcul, pas à un clic sur « + Nouveau » laissé sans suite."""
    import archi_regression
    for m in _lire_registre():
        if m["id"] != garder and not _lire_resultat(m["id"]) and _nom_par_defaut(m) \
                and not archi_regression.utilise(m["id"]):
            supprimer(m["id"])


def resumes(garder=None):
    """Une ligne par modèle (pour les comparer), à partir des résultats enregistrés."""
    if garder is not None:      # seule la page d'un modèle le demande : elle sait lequel est ouvert
        purger_vides(garder or None)
    sortie = []
    for m in _lire_registre():
        r = lire(m["id"])
        base = {"id": m["id"], "kind": m["kind"], "nom": m["nom"]}
        sortie.append(base if not r else {
            **base, "cible": r["cible"], "variables": r["variables"],
            "a_jour": r["a_jour"], "metriques": r["metriques"], "reference": r["reference"],
            "alpha": r["alpha"], "nuls": len(r["decroche"]), "n": r["n"]})
    return sortie
