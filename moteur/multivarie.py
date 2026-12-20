"""Analyses multivariées : ACP et t-SNE (variables quantitatives), AFCM (variables qualitatives).

Les lignes avec une valeur manquante dans les variables choisies sont ignorées et comptées
(DECISIONS T38). Les calculs diagonalisent une petite matrice (variables x variables) : ils
restent rapides même sur un gros fichier. La graine des tirages est fixe (S17).
"""
import numpy as np

import donnees
import reglages as prefs
import univarie
from reglages import ErreurImport

lim = prefs.limite

MAX_GROUPES = 12
SEUIL_RARE = 0.05
SEUIL_LIEN = 0.5


def candidats():
    df, types, _, ordres = univarie.jeu_actif()
    quanti, quali = [], []
    for nom in df.columns:
        genre = univarie.genre_de(nom, types, ordres)
        na_pct = round(100 * float(df[nom].isna().mean()), 1) if len(df) else 0.0
        uniques = int(df[nom].nunique())
        if genre == "quanti":
            quanti.append({"nom": nom, "na_pct": na_pct, "uniques": uniques,
                           "ok": uniques > 1, "raison": "" if uniques > 1 else "valeur unique"})
        elif genre == "quali":
            ok = 2 <= uniques <= lim('max_modalites')
            quali.append({"nom": nom, "na_pct": na_pct, "uniques": uniques, "ok": ok,
                          "raison": "" if ok else "une seule valeur" if uniques < 2
                          else f"plus de {lim('max_modalites')} modalités"})
    return {"quanti": quanti, "quali": quali, "lignes": len(df)}


def _etiquettes(serie, nom, ordres):
    """Valeurs d'une colonne qualitative écrites en texte (une ordinale retrouve ses mots)."""
    if nom in ordres:
        ordre = ordres[nom]
        return serie.map(lambda r: None if r != r else ordre[int(r) - 1])
    return serie.map(donnees._etiq)


def _sur(a, val):
    """a / val colonne par colonne ; 0 si l'axe ne porte aucune information (valeur propre nulle,
    par exemple deux variables identiques)."""
    return np.divide(a, val, out=np.zeros_like(a, dtype=float), where=val > 1e-12)


def _nb_axes(demande, possible):
    """Nombre d'axes à calculer : celui demandé (« tous » = tous), sinon le réglage de DST."""
    if demande == "tous":
        return possible
    try:
        n = int(demande)
    except (TypeError, ValueError):
        n = int(prefs.lire_config()["axes_max"])
    return max(2, min(n, possible))


def _choisir(df, types, ordres, variables, genre, minimum):
    if not isinstance(variables, list) or len(set(variables)) < minimum:
        raise ErreurImport(f"Choisis au moins {minimum} variables.")
    variables = list(dict.fromkeys(variables))
    for v in variables:
        if v not in df.columns or univarie.genre_de(v, types, ordres) != genre:
            raise ErreurImport(f"« {v} » ne convient pas à cette analyse.")
    return variables


def _groupes(df, ok, colorer, ordres, types):
    """Étiquette de groupe de chaque ligne retenue (pour colorer le nuage), ou None."""
    if not colorer:
        return None
    if colorer not in df.columns or univarie.genre_de(colorer, types, ordres) != "quali":
        raise ErreurImport("On ne peut colorer que selon une variable qualitative.")
    lab = _etiquettes(df.loc[ok, colorer], colorer, ordres).fillna("(vide)")
    if lab.nunique() > MAX_GROUPES:
        raise ErreurImport(f"« {colorer} » a plus de {MAX_GROUPES} modalités : "
                           "choisis une variable avec moins de modalités pour colorer.")
    return lab.to_numpy()


def _echantillon(n):
    tirage = np.random.RandomState(prefs.graine())
    return np.sort(tirage.choice(n, min(n, lim('points_max')), replace=False))


def _orienter(vec, coord):
    """Fixe le signe de chaque axe (la somme des coordonnées est positive) : résultat stable."""
    signe = np.where(coord.sum(axis=0) < 0, -1.0, 1.0)
    return vec * signe, coord * signe


def _valeurs_propres(val, total=None):
    total = float(val.sum()) if total is None else total
    cumul = 0.0
    res = []
    for v in val:
        cumul += 100 * float(v) / total
        res.append({"val": float(v), "pct": 100 * float(v) / total, "cumul": cumul})
    return res


def _individus(coord, idx, groupes):
    pts = {"coord": np.round(coord[idx], 4).tolist()}
    if groupes is not None:
        noms = sorted(set(groupes))
        pts["groupes"] = noms
        pts["groupe"] = [noms.index(g) for g in groupes[idx]]
    return pts


def _barycentres(coord, groupes):
    if groupes is None:
        return []
    return [{"valeur": g, "n": int((groupes == g).sum()),
             "coord": np.round(coord[groupes == g].mean(axis=0), 4).tolist()}
            for g in sorted(set(groupes))]


# --------------------------------------------------------------------------------- ACP
_MEMO = {}    # dernier calcul de chaque analyse : colorer autrement ne le refait pas


def _colorer(nom, cle, calcul, variables, colorer):
    """`calcul()` rend (résultat sans les points, coordonnées des lignes). Seule la couleur des
    points est refaite quand `colorer` change : les axes ne sont pas recalculés."""
    if _MEMO.get(nom, {}).get("cle") != cle:
        _MEMO[nom] = {"cle": cle, "val": calcul()}
    base, coord = _MEMO[nom]["val"]
    df, types, _, ordres = univarie.jeu_actif()
    ok = df[variables].notna().all(axis=1)
    groupes = _groupes(df, ok, colorer, ordres, types)
    res = dict(base)
    res["individus"] = _individus(coord, _echantillon(len(coord)), groupes)
    if nom == "acp":
        res["barycentres"] = _barycentres(coord, groupes)
    return res


def _cle(nom, variables, axes):
    return (nom, donnees.signature(), tuple(variables) if isinstance(variables, list) else None,
            axes, prefs.graine(), lim('points_max'), lim('axes_max'))


def acp(variables, colorer=None, axes=None):
    return _colorer("acp", _cle("acp", variables, axes), lambda: _acp(variables, axes),
                    _choisies(variables, "quanti"), colorer)


def _choisies(variables, genre):
    df, types, _, ordres = univarie.jeu_actif()
    return _choisir(df, types, ordres, variables, genre, 2)


def _acp(variables, axes):
    df, types, _, ordres = univarie.jeu_actif()
    variables = _choisir(df, types, ordres, variables, "quanti", 2)
    ok = df[variables].notna().all(axis=1)
    X = df.loc[ok, variables].astype(float).to_numpy()
    n, p = X.shape
    if n < max(10, p + 1):
        raise ErreurImport(f"Il reste {n} ligne(s) complète(s) pour {p} variables : "
                           "c'est trop peu. Retire des variables très vides ou comble-les "
                           "dans la Vérification.")
    sd = X.std(axis=0)
    constantes = [v for v, s in zip(variables, sd) if s == 0]
    if constantes:
        raise ErreurImport(f"« {constantes[0]} » est constante sur les lignes retenues : "
                           "retire-la de l'analyse.")
    Z = (X - X.mean(axis=0)) / sd
    val, vec = np.linalg.eigh(Z.T @ Z / n)
    val, vec = np.maximum(val[::-1], 0.0), vec[:, ::-1]
    k = _nb_axes(axes, p)
    coord_var = vec[:, :k] * np.sqrt(val[:k])
    vec_k, coord_var = _orienter(vec[:, :k], coord_var)
    ind = Z @ vec_k
    phrases = []
    for a in range(min(3, k)):
        c = coord_var[:, a]
        pos = [variables[i] for i in np.argsort(-c) if c[i] >= SEUIL_LIEN]
        neg = [variables[i] for i in np.argsort(c) if c[i] <= -SEUIL_LIEN]
        pct = 100 * val[a] / p
        if pos and neg:
            txt = f"oppose {', '.join(pos)} (côté positif) à {', '.join(neg)} (côté négatif)"
        elif pos or neg:
            txt = f"est lié à {', '.join(pos or neg)} ({'positivement' if pos else 'négativement'})"
        else:
            txt = "n'est fortement liée à aucune variable (corrélation inférieure à 0,5)"
        phrases.append(f"L'axe {a + 1} ({pct:.0f} % de l'information) {txt}.")
    return {"n": int(n), "ecartees": int(len(df) - n), "p": p, "variables": variables,
            "axes": k, "valeurs_propres": _valeurs_propres(val, p),
            "kaiser": int((val > 1).sum()),
            "vars": [{"nom": v, "coord": np.round(coord_var[i], 4).tolist(),
                      "cos2": np.round(coord_var[i] ** 2, 4).tolist(),
                      "contrib": np.round(100 * _sur(coord_var[i] ** 2, val[:k]), 2).tolist()}
                     for i, v in enumerate(variables)],
            "phrases": phrases, "echantillon": bool(n > lim('points_max'))}, ind


# -------------------------------------------------------------------------------- AFCM
def afcm(variables, colorer=None, axes=None):
    return _colorer("afcm", _cle("afcm", variables, axes), lambda: _afcm(variables, axes),
                    _choisies(variables, "quali"), colorer)


def _afcm(variables, axes):
    df, types, _, ordres = univarie.jeu_actif()
    variables = _choisir(df, types, ordres, variables, "quali", 2)
    ok = df[variables].notna().all(axis=1)
    lab = {v: _etiquettes(df.loc[ok, v], v, ordres) for v in variables}
    n, Q = int(ok.sum()), len(variables)
    modalites = []
    for v in variables:
        k = lab[v].nunique()
        if not 2 <= k <= lim('max_modalites'):
            raise ErreurImport(f"« {v} » a {k} modalité(s) sur les lignes retenues : il en faut "
                               f"de 2 à {lim('max_modalites')}.")
        modalites += [(v, m) for m in sorted(lab[v].unique())]
    J = len(modalites)
    if n < max(10, J):
        raise ErreurImport(f"Il reste {n} ligne(s) complète(s) pour {J} modalités : c'est trop "
                           "peu. Retire des variables très vides ou comble-les dans la "
                           "Vérification.")
    Z = np.zeros((n, J))
    colonne = {mod: j for j, mod in enumerate(modalites)}
    for v in variables:
        Z[np.arange(n), [colonne[(v, m)] for m in lab[v]]] = 1.0
    nj = Z.sum(axis=0)
    c = nj / (n * Q)
    S = (Z / Q - c) / (np.sqrt(n) * np.sqrt(c))
    val, vec = np.linalg.eigh(S.T @ S)
    val, vec = np.maximum(val[::-1], 0.0), vec[:, ::-1]
    utiles = J - Q
    k = _nb_axes(axes, utiles)
    val_u = val[:utiles]
    G = vec[:, :k] * np.sqrt(val[:k]) / np.sqrt(c)[:, None]
    vec_k, G = _orienter(vec[:, :k], G)
    F = np.sqrt(n) * (S @ vec_k)
    ctr = 100 * _sur(c[:, None] * G ** 2, val[:k])
    cos2 = G ** 2 / (n / nj - 1)[:, None]
    seuil = 1 / Q
    corrigees = np.where(val_u > seuil, (Q / (Q - 1) * (val_u - seuil)) ** 2, 0.0)
    benzecri = [{"pct": 100 * float(v) / float(corrigees.sum())} for v in corrigees] \
        if corrigees.sum() > 0 else [{"pct": None} for _ in val_u]
    vp = _valeurs_propres(val_u, float(val_u.sum()))
    for a, b in zip(vp, benzecri):
        a["pct_benzecri"] = b["pct"]
    phrases = []
    for a in range(min(3, k)):
        fortes = [j for j in np.argsort(-ctr[:, a]) if ctr[j, a] >= 100 / J][:8]
        pos = [f"{modalites[j][0]} = {modalites[j][1]}" for j in fortes if G[j, a] > 0][:3]
        neg = [f"{modalites[j][0]} = {modalites[j][1]}" for j in fortes if G[j, a] < 0][:3]
        txt = " ; ".join(t for t in (
            f"côté positif : {', '.join(pos)}" if pos else "",
            f"côté négatif : {', '.join(neg)}" if neg else "") if t)
        phrases.append(f"L'axe {a + 1} ({vp[a]['pct']:.0f} % de l'inertie) est surtout construit "
                       f"par les modalités suivantes — {txt}.")
    rares = [f"{v} = {m}" for (v, m), eff in zip(modalites, nj) if eff / n < SEUIL_RARE]
    return {"n": int(n), "ecartees": int(len(df) - n), "q": Q, "j": J, "variables": variables,
            "axes": k, "valeurs_propres": vp, "moyenne": seuil,
            "retenus": int((val_u > seuil).sum()),
            "modalites": [{"variable": v, "valeur": m, "n": int(nj[j]),
                           "coord": np.round(G[j], 4).tolist(),
                           "contrib": np.round(ctr[j], 2).tolist(),
                           "cos2": np.round(cos2[j], 4).tolist()}
                          for j, (v, m) in enumerate(modalites)],
            "rares": rares[:8], "n_rares": len(rares),
            "barycentres": [], "phrases": phrases,
            "echantillon": bool(n > lim('points_max'))}, F


# ------------------------------------------------------------------------ corrélations


def candidats_correlations():
    df, types, _, ordres = univarie.jeu_actif()
    res = []
    for nom in df.columns:
        ordinale = nom in ordres
        if univarie.genre_de(nom, types, ordres) == "quanti" or ordinale:
            uniques = int(df[nom].nunique())
            res.append({"nom": nom, "ordinale": ordinale, "uniques": uniques,
                        "na_pct": round(100 * float(df[nom].isna().mean()), 1),
                        "ok": uniques > 1, "raison": "" if uniques > 1 else "valeur unique"})
    return {"variables": res, "max": lim('max_var_corr')}


def correlations(variables, methode="pearson"):
    """Matrice de corrélations (paires de lignes complètes) avec p-values, VIF, KMO, Bartlett."""
    from scipy import stats
    df, types, _, ordres = univarie.jeu_actif()
    if not isinstance(variables, list) or len(set(variables)) < 2:
        raise ErreurImport("Choisis au moins 2 variables.")
    if len(variables) > lim('max_var_corr'):
        raise ErreurImport(f"Au plus {lim('max_var_corr')} variables à la fois : la matrice serait "
                           "illisible au-delà.")
    manque = [v for v in variables if v not in df.columns]
    if manque:
        raise ErreurImport(f"« {manque[0]} » n'existe plus dans le jeu de données.")
    if methode not in ("pearson", "spearman"):
        raise ErreurImport("Méthode inconnue : choisis Pearson ou Spearman.")
    X = df[variables].astype(float)
    p = len(variables)
    r = np.eye(p)
    pv = np.zeros((p, p))
    n_ij = np.full((p, p), len(X))
    for i in range(p):
        for j in range(i + 1, p):
            ok = X.iloc[:, i].notna() & X.iloc[:, j].notna()
            a, b = X.iloc[:, i][ok].to_numpy(), X.iloc[:, j][ok].to_numpy()
            n_ij[i, j] = n_ij[j, i] = int(ok.sum())
            if len(a) < 3 or a.std() == 0 or b.std() == 0:
                r[i, j] = r[j, i] = np.nan
                pv[i, j] = pv[j, i] = np.nan
                continue
            res = stats.pearsonr(a, b) if methode == "pearson" else stats.spearmanr(a, b)
            r[i, j] = r[j, i] = float(res[0])
            pv[i, j] = pv[j, i] = float(res[1])
    paires = [{"a": variables[i], "b": variables[j], "r": round(float(r[i, j]), 4),
               "p": float(pv[i, j]), "n": int(n_ij[i, j])}
              for i in range(p) for j in range(i + 1, p) if not np.isnan(r[i, j])]
    paires.sort(key=lambda x: -abs(x["r"]))
    complet = X.dropna()
    sortie = {"methode": methode, "variables": variables, "n": int(len(X)),
              "n_complet": int(len(complet)),
              "r": [[None if np.isnan(v) else round(float(v), 4) for v in ligne] for ligne in r],
              "p": [[None if np.isnan(v) else float(v) for v in ligne] for ligne in pv],
              "n_paires": n_ij.tolist(), "paires": paires[:50], "fortes": [
                  q for q in paires if abs(q["r"]) >= lim('seuil_corr_forte')][:50],
              "seuil_fort": lim('seuil_corr_forte'), "kmo": None, "bartlett": None, "vif": None}
    if len(complet) > p + 1 and not np.isnan(r).any():
        R = complet.corr(method=methode).to_numpy()
        if np.linalg.cond(R) < 1e12:
            inv = np.linalg.inv(R)
            sortie["vif"] = [{"nom": v, "vif": round(float(inv[i, i]), 2)}
                             for i, v in enumerate(variables)]
            part = -inv / np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
            np.fill_diagonal(part, 0)
            r2 = (R - np.eye(p)) ** 2
            q2 = part ** 2
            sortie["kmo"] = round(float(r2.sum() / (r2.sum() + q2.sum())), 3)
            n = len(complet)
            chi = -(n - 1 - (2 * p + 5) / 6) * np.log(max(np.linalg.det(R), 1e-300))
            ddl = p * (p - 1) / 2
            sortie["bartlett"] = {"chi2": round(float(chi), 2), "ddl": int(ddl),
                                  "p": float(stats.chi2.sf(chi, ddl))}
    return sortie


# -------------------------------------------------------------------------------- t-SNE
PERPLEXITE_DEFAUT = 30
_MEMO_TSNE = {}    # le dernier calcul : changer seulement la couleur ne le refait pas


def _plonger(TSNE, Z, perp, cle):
    """Les coordonnées t-SNE (étape lente), gardées tant que ni les données, ni les variables,
    ni la perplexité, ni la graine ne changent : colorer autrement ne relance pas le calcul."""
    if _MEMO_TSNE.get("cle") != cle:
        modele = TSNE(n_components=2, perplexity=perp, init="pca", learning_rate="auto",
                      random_state=prefs.graine())
        coord = modele.fit_transform(Z)
        _MEMO_TSNE.update(cle=cle, coord=(coord - coord.mean(axis=0)) / coord.std(),
                          kl=float(modele.kl_divergence_))
    return _MEMO_TSNE["coord"], _MEMO_TSNE["kl"]


def tsne(variables, colorer=None, perplexite=None):
    """Carte en 2 dimensions où les lignes semblables sont proches (t-SNE de scikit-learn).

    Les variables sont centrées-réduites. Au-delà de `tsne_max` lignes, un tirage au hasard (même
    graine) est utilisé : la méthode devient lente sur beaucoup de lignes.
    """
    try:
        from sklearn.manifold import TSNE
    except ImportError:
        raise ErreurImport("Le t-SNE a besoin de l'outil « scikit-learn », qui n'est pas installé. "
                           "Ouvre l'Accueil, onglet « Mon ordinateur », puis installe-le.")
    df, types, _, ordres = univarie.jeu_actif()
    variables = _choisir(df, types, ordres, variables, "quanti", 2)
    ok = df[variables].notna().all(axis=1)
    X = df.loc[ok, variables].astype(float).to_numpy()
    n = len(X)
    if n < 30:
        raise ErreurImport(f"Il reste {n} ligne(s) complète(s) : le t-SNE en demande au moins 30. "
                           "Retire des variables très vides ou comble-les dans la Vérification.")
    sd = X.std(axis=0)
    constantes = [v for v, s in zip(variables, sd) if s == 0]
    if constantes:
        raise ErreurImport(f"« {constantes[0]} » est constante sur les lignes retenues : "
                           "retire-la de l'analyse.")
    groupes = _groupes(df, ok, colorer, ordres, types)
    garde = np.arange(n)
    if n > lim('tsne_max'):
        garde = np.sort(np.random.RandomState(prefs.graine()).choice(n, lim('tsne_max'),
                                                                     replace=False))
    Z = ((X - X.mean(axis=0)) / sd)[garde]
    if groupes is not None:
        groupes = groupes[garde]
    try:
        perp = float(perplexite) if perplexite not in (None, "") else PERPLEXITE_DEFAUT
    except (TypeError, ValueError):
        raise ErreurImport("La perplexité doit être un nombre.")
    perp = min(perp, (len(Z) - 1) / 3)
    if perp < 2:
        raise ErreurImport("La perplexité doit valoir au moins 2.")
    cle = (donnees.signature(), tuple(variables), round(perp, 4), prefs.graine(), lim('tsne_max'))
    coord, kl = _plonger(TSNE, Z, perp, cle)
    return {"n": int(n), "utilises": int(len(Z)), "ecartees": int(len(df) - n), "p": len(variables),
            "variables": variables, "perplexite": round(perp, 1),
            "divergence": round(kl, 3),
            "individus": _individus(coord, np.arange(len(Z)), groupes),
            "echantillon": bool(n > len(Z))}
