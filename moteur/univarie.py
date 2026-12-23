"""Analyse univariée : une variable à la fois (CONTEXTE §3.5).

Les valeurs manquantes sont ignorées (DECISIONS T38) et leur nombre est toujours affiché.
Chaque test est suivi de son graphique (T8) et choisi selon les données (T39).
"""
import math

import numpy as np

import donnees
import reglages as prefs
from reglages import ErreurImport

lim = prefs.limite

MAX_SHAPIRO = 5000
CENTILES_DEFAUT = [0, 5, 25, 50, 75, 90, 95]
_cache = {"sig": None, "jeu": None}


def nb(x, chiffres=4):
    """Nombre écrit à la française, avec peu de chiffres, jamais en notation scientifique
    (« 15 200 » et non « 1,52e+04 »)."""
    if x is None:
        return "—"
    texte = f"{x:.{chiffres}g}"
    if "e" in texte and math.isfinite(x):
        if abs(x) >= 1:
            return f"{x:,.0f}".replace(",", "\u202f")
        texte = f"{x:.{chiffres - 1 - math.floor(math.log10(abs(x)))}f}".rstrip("0").rstrip(".")
    return texte.replace(".", ",")


def pval(p):
    """Fin de phrase pour une p-value : « < 0,001 » ou « = 0,034 »."""
    return "< 0,001" if p < 0.001 else "= " + nb(p, 3)


def _f(x):
    """Nombre prêt pour JSON (NaN et infinis deviennent None)."""
    x = float(x)
    return x if math.isfinite(x) else None


def jeu_actif():
    sig = donnees.signature()
    if sig is None or _cache["sig"] != sig:
        df, types, partiel = donnees.jeu()
        # une coordonnée reste un nombre pour le nettoyage et les modèles, pas pour les analyses
        coords = coordonnees()
        types = {n: "coordonnée" if n in coords else t for n, t in types.items()}
        _cache.update(sig=sig, jeu=(df, types, partiel, donnees.ordres_colonnes()))
    return _cache["jeu"]


def coordonnees():
    """Noms des variables typées « coordonnée » (latitude, longitude)."""
    return {c["nom"] for c in donnees.etat()["colonnes"]
            if c["type"] == "coordonnée" and not c["supprimee"]}


def discretes():
    """Noms des variables typées « quantitative discrète » (des comptages : nombre d'enfants…)."""
    return {c["nom"] for c in donnees.etat()["colonnes"]
            if c["type"] == "quantitative discrète" and not c["supprimee"]}


def genre_de(nom, types, ordres):
    t = types[nom]
    if nom in ordres:
        return "quali"
    return {"numérique": "quanti", "catégorielle": "quali", "date": "date"}.get(t, "autre")


def _libelle(nom, types, ordres, discret=()):
    if nom in ordres:
        return "qualitative ordinale"
    if types[nom] == "numérique":
        return "quantitative discrète" if nom in discret else "quantitative continue"
    return {"numérique": "quantitative", "catégorielle": "qualitative nominale", "date": "date",
            "coordonnée": "coordonnée", "texte": "texte",
            "identifiant": "identifiant"}[types[nom]]


def liste():
    df, types, partiel, ordres = jeu_actif()
    discret = discretes()
    res = []
    for nom in df.columns:
        na = int(df[nom].isna().sum())
        genre = genre_de(nom, types, ordres)
        res.append({"nom": nom, "genre": genre, "type": _libelle(nom, types, ordres, discret),
                    "ordinale": nom in ordres, "na": na,
                    "na_pct": round(100 * na / len(df), 1) if len(df) else 0.0,
                    "raison": "" if genre != "autre" else
                    {"texte": "du texte libre", "coordonnée": "une coordonnée (page Carte)"}.get(
                        types[nom], "un identifiant")})
    return {"variables": res, "lignes": len(df), "partiel": partiel}


# --------------------------------------------------------------- variable quantitative
def _shapiro(x, discrete=False):
    """Test de Shapiro-Wilk. Il suppose une variable continue : sur un comptage (valeurs entières
    qui se répètent) son résultat n'est qu'indicatif (`compatible`), et DST ne suppose pas la loi
    normale pour choisir ses tests (`normale` reste faux)."""
    from scipy import stats
    if len(x) < 3:
        return None
    if float(np.ptp(x)) == 0:
        return {"constante": True}
    echant = len(x) > MAX_SHAPIRO
    tirage = np.random.RandomState(prefs.graine())
    y = tirage.choice(x, MAX_SHAPIRO, replace=False) if echant else x
    w, p = stats.shapiro(y)
    compatible = bool(p >= lim('seuil_alpha'))
    return {"constante": False, "discrete": bool(discrete), "W": _f(w), "p": _f(p),
            "n": int(len(y)), "echantillon": echant, "compatible": compatible,
            "normale": compatible and not discrete}


def _atypiques(x, q1, q3):
    iqr = q3 - q1
    bas, haut = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    dehors = x[(x < bas) | (x > haut)]
    dedans = x[(x >= bas) & (x <= haut)]
    return dehors, (float(dedans.min()), float(dedans.max())) if len(dedans) else (None, None)


def _resume(x):
    from scipy import stats
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    dehors, _ = _atypiques(x, q1, q3)
    return {"n": int(len(x)), "moyenne": _f(x.mean()), "mediane": _f(med), "ecart_type": _f(sd),
            "variance": _f(sd * sd),
            "min": _f(x.min()), "max": _f(x.max()), "q1": _f(q1), "q3": _f(q3),
            "iqr": _f(q3 - q1), "cv": _f(sd / abs(x.mean())) if x.mean() else None,
            "asymetrie": _f(stats.skew(x)) if sd > 0 and len(x) > 2 else None,
            "aplatissement": _f(stats.kurtosis(x)) if sd > 0 and len(x) > 3 else None,
            "atypiques": int(len(dehors))}


def _histogramme(x):
    valeurs = np.unique(x)
    if len(valeurs) <= 25 and np.all(np.equal(np.mod(valeurs, 1), 0)) and np.ptp(valeurs) <= 60:
        # une classe par entier, même absent : sinon la barre voisine s'étire sur le trou
        bords = np.arange(valeurs[0] - 0.5, valeurs[-1] + 1)
        discret = True
    else:
        bords = np.histogram_bin_edges(x, bins="fd")
        if len(bords) > 41 or len(bords) < 6:
            bords = np.histogram_bin_edges(x, bins=min(40, max(5, len(bords) - 1)))
        discret = False
    eff, bords = np.histogram(x, bins=bords)
    return {"bords": [_f(b) for b in bords], "effectifs": eff.tolist(), "discret": discret}




def _diagramme(x):
    """Diagramme en barres d'une variable discrète : une barre par valeur, dans l'ordre. Au-delà
    de 100 valeurs différentes, une barre par valeur n'est plus lisible : None (histogramme)."""
    valeurs, effectifs = np.unique(x, return_counts=True)
    if len(valeurs) > lim('max_barres'):
        return None
    return [{"valeur": str(int(v)) if float(v).is_integer() else nb(float(v)), "n": int(k)}
            for v, k in zip(valeurs, effectifs)]


def _centiles(x, demandes):
    """Valeur de chaque centile demandé (0 = minimum, 100 = maximum)."""
    return [{"p": p, "valeur": _f(np.percentile(x, p))} for p in demandes]


def _qq(x):
    from scipy import stats
    n = len(x)
    s = np.sort(x)
    theo = stats.norm.ppf((np.arange(1, n + 1) - 0.5) / n)
    pas = np.unique(np.linspace(0, n - 1, min(n, 250)).astype(int))
    q1, q3 = np.percentile(x, [25, 75])
    t1, t3 = stats.norm.ppf([0.25, 0.75])
    pente = (q3 - q1) / (t3 - t1) if q3 > q1 else 0.0
    return {"points": [[_f(theo[i]), _f(s[i])] for i in pas],
            "droite": {"a": _f(pente), "b": _f(q1 - pente * t1)}}


def _phrase_forme(r):
    a = r["asymetrie"]
    if a is None:
        return ""
    if abs(a) < 0.5:
        return "La distribution est à peu près symétrique."
    cote = "à droite (quelques grandes valeurs)" if a > 0 else "à gauche (quelques petites valeurs)"
    return f"La distribution est étalée {cote} : la moyenne est tirée dans ce sens."


def _phrase_shapiro(sh, n):
    if sh is None:
        return "Il faut au moins 3 valeurs pour tester la normalité."
    if sh["constante"]:
        return "Toutes les valeurs sont identiques : il n'y a rien à tester."
    base = f"Test de Shapiro-Wilk : W = {nb(sh['W'])}, p-value {pval(sh['p'])}"
    if sh["echantillon"]:
        base += f" (sur un échantillon de {sh['n']} valeurs tirées au hasard)"
    if sh.get("discrete"):
        verdict = ("ne relève pas d'écart à la loi normale" if sh["compatible"]
                   else "relève un écart à la loi normale")
        return (f"{base} : le test {verdict}. Attention : c'est une variable discrète (un "
                "comptage), et ce test est conçu pour des variables continues ; les valeurs qui "
                "se répètent le faussent. Prends-le comme une indication, regarde aussi les "
                "graphiques ; les tests de DST ne supposent pas ici une loi normale.")
    if sh["normale"]:
        return (base + ". Rien n'indique que la distribution s'écarte d'une loi normale. Cela ne "
                "prouve pas qu'elle est normale : avec peu de données, le test voit mal les "
                "écarts.")
    txt = base + ". La distribution s'écarte significativement d'une loi normale."
    if n > 1000:
        txt += (" Avec autant de données, même un petit écart est détecté : juge aussi sur le "
                "graphique ci-dessous (les points sont-ils proches de la droite ?).")
    else:
        txt += " Regarde où les points quittent la droite sur le graphique ci-dessous."
    return txt


def _lire_centiles(texte):
    """« 0, 5, 25 » → [0.0, 5.0, 25.0] ; refuse ce qui n'est pas entre 0 et 100."""
    if not texte:
        return CENTILES_DEFAUT
    morceaux = texte.split(";") if ";" in texte else texte.replace(",", " ").split()
    try:
        valeurs = sorted({float(v.replace(",", ".")) for v in morceaux if v.strip()})
    except ValueError:
        raise ErreurImport("Les centiles s'écrivent avec des nombres séparés par des virgules "
                           "ou des points-virgules, par exemple : 5, 25, 50, 75, 95.")
    if not valeurs or len(valeurs) > 20 or valeurs[0] < 0 or valeurs[-1] > 100:
        raise ErreurImport("Choisis de 1 à 20 centiles, chacun entre 0 et 100.")
    return [int(v) if v.is_integer() else v for v in valeurs]


def _contre_valeur(x, ref, sh):
    """Compare la moyenne (si normale) ou la médiane à une valeur : le test s'adapte (T39)."""
    from scipy import stats
    n = len(x)
    if float(np.ptp(x)) == 0:
        return {"valeur": ref, "phrase": "Toutes les valeurs sont identiques : pas de test."}
    if sh and sh.get("normale"):
        t = stats.ttest_1samp(x, ref)
        se = float(np.std(x, ddof=1) / math.sqrt(n))
        marge = float(stats.t.ppf(0.975, n - 1) * se)
        m = float(x.mean())
        res = {"test": "Student (une moyenne)", "stat": _f(t.statistic), "p": _f(t.pvalue),
               "ic": [_f(m - marge), _f(m + marge)], "centre": _f(m), "centre_nom": "moyenne"}
        pourquoi = "La distribution est compatible avec une loi normale : test t de Student."
    else:
        d = x - ref
        if not np.any(d != 0):
            return {"valeur": ref, "phrase": "Toutes les valeurs sont égales à la valeur "
                    "de référence."}
        w = stats.wilcoxon(d)
        res = {"test": "Wilcoxon (rangs signés, une médiane)", "stat": _f(w.statistic),
               "p": _f(w.pvalue), "ic": None, "centre": _f(np.median(x)), "centre_nom": "médiane"}
        debut = ("C'est une variable discrète : DST ne suppose pas de loi normale et utilise"
                 if sh and sh.get("discrete")
                 else "La distribution s'écarte d'une loi normale : DST utilise")
        pourquoi = (f"{debut} le test des rangs signés de Wilcoxon, qui regarde si les valeurs "
                    "se compensent autour de la référence (il suppose une distribution à peu près "
                    "symétrique).")
    verdict = "est significativement différente" if res["p"] < lim('seuil_alpha') \
        else "n'est pas significativement différente"
    phrase = (f"La {res['centre_nom']} observée ({nb(res['centre'])}) {verdict} de {nb(ref)} "
              f"(p-value {pval(res['p'])}).")
    if res["centre_nom"] == "médiane" and res["centre"] == _f(ref):
        # une médiane égale à la référence ne peut pas en « différer » : on dit ce qui diffère
        dessus, dessous, egales = (nb(round(100 * float(np.mean(c)), 1))
                                   for c in (x > ref, x < ref, x == ref))
        bilan = ("les écarts au-dessus et en dessous ne se compensent pas"
                 if res["p"] < lim('seuil_alpha')
                 else "le test ne relève pas de déséquilibre entre les deux côtés")
        phrase = (f"La médiane observée vaut exactement {nb(ref)}. Autour d'elle, {dessus} % des "
                  f"valeurs sont strictement au-dessus, {dessous} % strictement en dessous et "
                  f"{egales} % égales : {bilan} "
                  f"(p-value {pval(res['p'])}).")
    res.update(valeur=ref, phrase=f"{pourquoi} {phrase}", arbre=_arbre_reference(sh, res))
    return res


def _arbre_reference(sh, res):
    """Les questions posées pour comparer une variable à une valeur."""
    discrete = bool(sh and sh.get("discrete"))
    etapes = [{"question": "La variable est-elle continue (pas un comptage) ?",
               "oui": "on regarde sa forme", "non": "Wilcoxon (rangs signés)",
               "reponse": not discrete, "valeur": None}]
    if not discrete:
        etapes.append({"question": "La distribution est-elle compatible avec une loi normale ?",
                       "oui": "Student (moyenne)", "non": "Wilcoxon (rangs signés)",
                       "reponse": bool(sh and sh.get("normale")),
                       "valeur": sh and sh.get("p") is not None
                       and f"Shapiro-Wilk : p-value {pval(sh['p'])}" or None})
    return {"depart": "Une variable quantitative comparée à une valeur", "etapes": etapes,
            "fin": res["test"]}


def _quanti(s, ref, discrete, centiles):
    x = s.dropna().astype(float).to_numpy()
    if len(x) == 0:
        raise ErreurImport("Cette variable n'a aucune valeur renseignée.")
    r = _resume(x)
    q1, q3 = r["q1"], r["q3"]
    dehors, (bas, haut) = _atypiques(x, q1, q3)
    sh = _shapiro(x, discrete)
    return {"genre": "quanti", "resume": r, "forme": _phrase_forme(r),
            "discrete": discrete, "diagramme": _diagramme(x) if discrete else None,
            "centiles": _centiles(x, centiles), "histogramme": _histogramme(x),
            "boite": {"bas": bas, "haut": haut, "q1": q1, "mediane": r["mediane"], "q3": q3,
                      "hors": [_f(v) for v in np.sort(dehors)[:60]]},
            "qq": _qq(x), "shapiro": sh, "phrase_shapiro": _phrase_shapiro(sh, len(x)),
            "contre_valeur": _contre_valeur(x, ref, sh) if ref is not None else None}


# ----------------------------------------------------------------- variable qualitative
def _quali(s, ordre):
    from scipy import stats
    if ordre:
        rang = s.dropna().astype(int)
        etiquettes = rang.map(lambda r: ordre[r - 1])
        comptes = etiquettes.value_counts().reindex(ordre).fillna(0).astype(int)
    else:
        etiquettes = s.dropna().map(donnees._etiq)
        comptes = etiquettes.value_counts()
    n = int(comptes.sum())
    if n == 0:
        raise ErreurImport("Cette variable n'a aucune valeur renseignée.")
    total = comptes
    if len(comptes) > lim('max_modalites'):
        comptes = comptes.iloc[:lim('max_modalites')]
    lignes, cumul = [], 0
    for v, k in comptes.items():
        cumul += k
        lignes.append({"valeur": str(v), "n": int(k), "pct": _f(100 * k / n),
                       "cumul_n": int(cumul) if ordre else None,
                       "cumul": _f(100 * cumul / n) if ordre else None})
    reste = int(total.sum() - comptes.sum())
    k = len(total)
    mode = total.idxmax()
    res = {"genre": "quali", "n": n, "modalites": k, "lignes": lignes, "autres": reste,
           "ordinale": bool(ordre), "mode": str(mode), "mode_pct": _f(100 * total.max() / n)}
    if ordre:
        cum = total.cumsum() / n
        res["mediane"] = str(cum.index[int(np.argmax(cum.to_numpy() >= 0.5))])
    if k >= 2:
        attendu = n / k
        khi, p = stats.chisquare(total.to_numpy())
        fiable = attendu >= 5
        res["khi2"] = {"khi2": _f(khi), "ddl": k - 1, "p": _f(p), "attendu": _f(attendu),
                       "fiable": bool(fiable)}
        verdict = ("Les modalités ne sont pas équiréparties" if p < lim('seuil_alpha')
                   else "Rien n'indique que les modalités soient inégalement fréquentes")
        res["phrase_khi2"] = (
            f"Test du khi-deux d'adéquation à une répartition égale : khi-deux = {nb(khi)}, "
            f"ddl = {k - 1}, p-value {pval(p)}. {verdict}."
            + ("" if fiable else " Attention : moins de 5 valeurs attendues par modalité, le "
               "résultat est peu fiable."))
        res["arbre"] = {
            "depart": "Une variable qualitative : ses modalités sont-elles équiréparties ?",
            "etapes": [{"question": "Attend-on au moins 5 lignes par modalité ?",
                        "oui": "le résultat est fiable", "non": "résultat à lire avec prudence",
                        "reponse": bool(fiable), "valeur": f"{nb(round(attendu, 1))} attendues"}],
            "fin": "Khi-deux d'adéquation"}
    return res


# ------------------------------------------------------------------------------ date
def _date(s):
    d = s.dropna()
    if d.empty:
        raise ErreurImport("Cette variable n'a aucune valeur renseignée.")
    etendue = (d.max() - d.min()).days
    pas, fmt = ("Y", "%Y") if etendue > 3 * 365 else ("M", "%m/%Y") if etendue > 90 \
        else ("D", "%d/%m/%Y")
    comptes = d.dt.to_period(pas).value_counts().sort_index()
    return {"genre": "date", "n": int(len(d)), "min": d.min().strftime("%d/%m/%Y"),
            "max": d.max().strftime("%d/%m/%Y"), "etendue": int(etendue),
            "pas": {"Y": "par année", "M": "par mois", "D": "par jour"}[pas],
            "barres": [{"valeur": p.strftime(fmt), "n": int(k)} for p, k in comptes.items()][-60:]}


def variable(nom, ref=None, centiles=None):
    df, types, _, ordres = jeu_actif()
    if nom not in df.columns:
        raise ErreurImport("Cette variable n'existe pas.")
    genre = genre_de(nom, types, ordres)
    na = int(df[nom].isna().sum())
    discret = discretes()
    base = {"nom": nom, "type": _libelle(nom, types, ordres, discret), "lignes": len(df), "na": na,
            "na_pct": round(100 * na / len(df), 1) if len(df) else 0.0}
    if genre == "quanti":
        return {**base, **_quanti(df[nom], ref, nom in discret, _lire_centiles(centiles))}
    if genre == "quali":
        return {**base, **_quali(df[nom], ordres.get(nom))}
    if genre == "date":
        return {**base, **_date(df[nom])}
    raise ErreurImport("DST n'analyse pas encore le texte libre ni les identifiants.")


def ensemble():
    """Une ligne par variable : le tableau que l'on regarde avant de choisir quoi creuser."""
    df, types, partiel, ordres = jeu_actif()
    discret = discretes()
    quanti, quali, dates, autres = [], [], [], []
    for nom in df.columns:
        genre = genre_de(nom, types, ordres)
        na = int(df[nom].isna().sum())
        base = {"nom": nom, "na": na, "na_pct": round(100 * na / len(df), 1) if len(df) else 0.0}
        try:
            if genre == "quanti":
                x = df[nom].dropna().astype(float).to_numpy()
                r = _resume(x) if len(x) else None
                disc = nom in discret
                sh = _shapiro(x, disc) if len(x) else None
                quanti.append({**base, **(r or {}), "discrete": disc,
                               "normale": None if not sh or sh["constante"]
                               else sh["compatible"], "w_shapiro": sh.get("W") if sh else None,
                               "p_shapiro": sh.get("p") if sh else None})
            elif genre == "quali":
                v = _quali(df[nom], ordres.get(nom))
                quali.append({**base, "modalites": v["modalites"], "mode": v["mode"],
                              "mode_pct": v["mode_pct"], "ordinale": v["ordinale"]})
            elif genre == "date":
                v = _date(df[nom])
                dates.append({**base, "min": v["min"], "max": v["max"]})
            else:
                autres.append({**base, "type": types[nom]})
        except ErreurImport:
            autres.append({**base, "type": "vide"})
    return {"lignes": len(df), "partiel": partiel, "quanti": quanti, "quali": quali,
            "dates": dates, "autres": autres}
