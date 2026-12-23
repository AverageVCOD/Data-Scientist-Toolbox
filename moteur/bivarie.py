"""Analyse bivariée : deux variables, le test adapté et son graphique (CONTEXTE §3.5).

Le test est choisi d'après la nature des deux variables puis d'après les données (T39) :
normalité (Shapiro-Wilk), égalité des variances (Levene), effectifs. Chaque choix est expliqué.
Les lignes où l'une des deux variables est vide sont ignorées et comptées (T38).
"""
import numpy as np

import arret
import intervalles
import reglages as prefs
import univarie
from reglages import ErreurImport
from univarie import _f, nb, pval

lim = prefs.limite
# Les passages techniques d'une phrase sont entourés de ces repères : la page les masque en mode
# simple et les affiche en mode avancé (layout.js, DST.txt)
AVANCE = ("‹‹", "››")

GENRES = {"quanti": "quantitative", "quali": "qualitative"}


def candidats():
    df, types, partiel, ordres = univarie.jeu_actif()
    discret = univarie.discretes()
    res = []
    for nom in df.columns:
        g = univarie.genre_de(nom, types, ordres)
        if g not in GENRES:
            continue
        k = int(df[nom].nunique())
        ok = g == "quanti" or 2 <= k <= lim('max_modalites')
        raison = "" if ok else (
            "une seule valeur" if k < 2 else f"{k} modalités : trop pour être croisée")
        res.append({"nom": nom, "genre": g, "type": univarie._libelle(nom, types, ordres, discret),
                    "ok": ok, "raison": raison, "modalites": k})
    return {"variables": res, "lignes": len(df), "partiel": partiel}


def _etiquettes(df, nom, ordres):
    """Valeurs d'une variable qualitative écrites en texte, et l'ordre des modalités."""
    s = df[nom]
    if nom in ordres:
        ordre = ordres[nom]
        t = s.map(lambda r: None if r != r else ordre[int(r) - 1])
        return t, list(ordre)
    t = s.map(lambda v: None if v is None or v != v else univarie.donnees._etiq(v))
    return t, None


def _normal(x, discrete=False):
    sh = univarie._shapiro(np.asarray(x, dtype=float), discrete)
    if sh is None or sh.get("constante"):
        return None
    return sh


def _etape(question, oui, non, reponse, valeur=None):
    """Une question de l'arbre de décision : les deux branches et celle qui a été prise."""
    return {"question": question, "oui": oui, "non": non, "reponse": bool(reponse),
            "valeur": valeur}


def _ic_effet(fonction, groupes):
    """Intervalle de confiance à 95 % d'une taille d'effet signée par bootstrap (tirages avec
    remise, graine fixe : le résultat se reproduit). `groupes` : la liste des groupes."""
    tirage = np.random.RandomState(prefs.graine())
    valeurs = []
    for _ in range(lim('bootstrap_n')):
        arret.point()
        essai = [g[tirage.randint(0, len(g), len(g))] for g in groupes]
        try:
            v = fonction(essai)
        except (ValueError, ZeroDivisionError, FloatingPointError):
            continue
        if v is not None and np.isfinite(v):
            valeurs.append(v)
    if len(valeurs) < 0.8 * lim('bootstrap_n'):
        return None
    return [_f(np.percentile(valeurs, 2.5)), _f(np.percentile(valeurs, 97.5))]


def _cohen(gs):
    g1, g2 = gs
    sp = np.sqrt(((len(g1) - 1) * g1.var(ddof=1) + (len(g2) - 1) * g2.var(ddof=1))
                 / (len(g1) + len(g2) - 2))
    return (g1.mean() - g2.mean()) / sp


def _r_rangs(gs):
    """Corrélation bisériale des rangs, avec son signe."""
    from scipy import stats
    g1, g2 = gs
    return 2 * stats.mannwhitneyu(g1, g2).statistic / (len(g1) * len(g2)) - 1


def _ic_deux_groupes(mesure, gs, valeur):
    """Intervalle du d de Cohen ou de r (deux groupes) : bootstrap, ou formule des grands
    effectifs au-delà de 20 000 lignes (le résultat est le même, sans l'attente). r est affiché
    sans signe : s'il peut être nul, son intervalle part de 0."""
    n1, n2 = len(gs[0]), len(gs[1])
    if n1 + n2 <= 20000:
        ic = _ic_effet(mesure, gs)
    else:
        if mesure is _cohen:
            centre, ecart = valeur, np.sqrt((n1 + n2) / (n1 * n2) + valeur ** 2 / (2 * (n1 + n2)))
        else:
            centre, ecart = _r_rangs(gs), np.sqrt((n1 + n2 + 1) / (3 * n1 * n2))
        ic = [_f(centre - 1.96 * ecart), _f(centre + 1.96 * ecart)]
    if not ic or mesure is _cohen:
        return ic
    bas, haut = ic
    if bas <= 0 <= haut:
        return [0.0, _f(max(-bas, haut))]
    return [_f(min(abs(bas), abs(haut))), _f(max(abs(bas), abs(haut)))]


def _sans_atypiques(sous, a, b, quanti):
    """Les lignes sans valeur atypique (au-delà de 1,5 écart interquartile des quartiles, dans
    chaque groupe pour une comparaison de groupes) : sert à l'analyse de sensibilité."""
    garde = np.ones(len(sous), dtype=bool)
    if len(quanti) == 2:
        colonnes, groupes = quanti, [None]
    else:
        colonnes, groupes = quanti, sous[b].astype(str).unique().tolist()
    for col in colonnes:
        for gp in groupes:
            masque = np.ones(len(sous), dtype=bool) if gp is None else \
                (sous[b].astype(str) == gp).to_numpy()
            x = sous.loc[masque, col].astype(float)
            q1, q3 = np.percentile(x, [25, 75])
            marge = 1.5 * (q3 - q1)
            hors = (x < q1 - marge) | (x > q3 + marge)
            garde[np.flatnonzero(masque)[hors.to_numpy()]] = False
    return sous[garde]


def _sensibilite(res, sous, a, b, ordres, discrete, quanti):
    """Refait le test principal sans les valeurs atypiques : la conclusion tient-elle ?"""
    sans = _sans_atypiques(sous, a, b, quanti)
    retirees = len(sous) - len(sans)
    if retirees == 0:
        return {"retirees": 0, "note": "Aucune valeur atypique à retirer : rien à comparer."}
    try:
        autre = _qq(a, b, sans, discrete, sensibilite=False) if res["cas"] == "qq" \
            else _ql(a, b, sans, ordres, discrete, True, sensibilite=False)
    except ErreurImport as e:
        return {"retirees": retirees, "note": f"Le test n'a pas pu être refait sans elles : {e}"}
    alpha = lim('seuil_alpha')
    avant, apres = res["principal"]["p"] < alpha, autre["principal"]["p"] < alpha
    if res["cas"] == "qq":
        effet = (abs(res["principal"]["stat"]), abs(autre["principal"]["stat"]))
        net = abs(effet[0] - effet[1]) >= 0.1
    else:
        effet = (res["taille"]["valeur"], autre["taille"]["valeur"]) if res.get("taille") and \
            autre.get("taille") and res["taille"]["valeur"] and autre["taille"]["valeur"] \
            else (None, None)
        net = effet[0] is not None and abs(effet[1] - effet[0]) / abs(effet[0]) >= 0.3
    return {"retirees": retirees, "n": int(len(sans)), "principal": autre["principal"],
            "taille": autre.get("taille"), "change": bool(avant != apres),
            "effet": list(effet), "effet_change": bool(net), "signif": [bool(avant), bool(apres)],
            "meme_test": autre["principal"]["nom"] == res["principal"]["nom"]}


def _intervalle(ic):
    """L'intervalle de confiance, en passage « avancé » (masqué en mode simple)."""
    return f"{AVANCE[0]}, IC à 95 % [{nb(ic[0], 3)} ; {nb(ic[1], 3)}]{AVANCE[1]}" if ic else ""


def _redaction(res, a, b, n):
    """Une phrase de conclusion prête à recopier, écrite uniquement avec les nombres calculés
    (rien n'est simulé) : à relire et à adapter, DST ne connaît pas ta question de recherche."""
    p = res["principal"]
    sig = p["p"] < lim('seuil_alpha')
    stat = f"{p['stat_nom']} = {nb(p['stat'], 3)}"
    fin = f"{p['nom']} : {stat}, p {pval(p['p'])}, n = {n}"
    if res["cas"] == "qq":
        if not sig:
            return f"Aucune liaison n'a été détectée entre « {a} » et « {b} »\n({fin})."
        sens = "positive" if p["stat"] > 0 else "négative"
        mot = "très faible" if abs(p["stat"]) < .2 else "faible" if abs(p["stat"]) < .4 else \
            "modérée" if abs(p["stat"]) < .6 else "forte" if abs(p["stat"]) < .8 else "très forte"
        return (f"« {a} » et « {b} » sont liées par une corrélation {mot} et {sens} "
                f"\n({fin}{_intervalle(res.get('ic'))}).")
    if res["cas"] == "ll":
        v = next(x for x in res["autres"] if x["nom"].startswith("V de Cramér"))
        force = f"V de Cramér = {nb(v['stat'], 3)}{_intervalle(v.get('ic'))}"
        if not sig:
            return f"Aucun lien n'a été détecté entre « {a} » et « {b} »\n({fin})."
        return f"« {a} » et « {b} » sont liées\n({fin} ; {force})."
    groupes = res["groupes"]
    rangs = p["nom"].startswith(("Test de Mann", "Test de Kruskal"))
    mesure, cle = ("médiane", "mediane") if rangs else ("moyenne", "moyenne")
    ordre = sorted(groupes, key=lambda g: g[cle])
    bas, haut = ordre[0], ordre[-1]
    if not sig:
        return f"« {a} » ne diffère pas de façon détectable selon « {b} »\n({fin})."
    taille = res.get("taille")
    effet = (f" ; {taille['nom']} = {nb(taille['valeur'], 3)}{_intervalle(taille.get('ic'))}"
             if taille and taille.get("valeur") is not None else "")
    return (f"« {a} » diffère selon « {b} » :\n{mesure} de {nb(haut[cle], 3)} pour "
            f"« {haut['groupe']} » (n = {haut['n']})\ncontre {nb(bas[cle], 3)} pour "
            f"« {bas['groupe']} » (n = {bas['n']})\n({fin}{effet}).")


def analyse(a, b, forcer=False):
    """`forcer` : afficher même quand il y a plus de groupes que le maximum des Paramètres."""
    df, types, _, ordres = univarie.jeu_actif()
    for v in (a, b):
        if v not in df.columns:
            raise ErreurImport(f"La variable « {v} » n'existe pas dans le jeu actuel.")
    if a == b:
        raise ErreurImport("Choisis deux variables différentes.")
    ga, gb = univarie.genre_de(a, types, ordres), univarie.genre_de(b, types, ordres)
    if ga not in GENRES or gb not in GENRES:
        raise ErreurImport("Seules les variables quantitatives et qualitatives sont comparées "
                           "(pas les dates, le texte libre, ni les identifiants).")
    sous = df[[a, b]]
    complet = sous.notna().all(axis=1)
    ignorees = int((~complet).sum())
    sous = sous[complet]
    if len(sous) < lim('min_lignes_bivarie'):
        raise ErreurImport(f"Il faut au moins {lim('min_lignes_bivarie')} lignes où les deux "
        f"variables sont "
                           f"renseignées ; il y en a {len(sous)}.")
    if ga == "quali" and gb == "quanti":
        res = analyse(b, a, forcer)
        return {**res, "permute": True}
    discretes = univarie.discretes()
    if ga == "quanti" and gb == "quanti":
        res = _qq(a, b, sous, a in discretes or b in discretes)
    elif ga == "quali" and gb == "quali":
        res = _ll(a, b, sous, ordres)
    else:
        res = _ql(a, b, sous, ordres, a in discretes, forcer)
        if "trop_de_groupes" in res:
            return {**res, "a": a, "b": b, "permute": False}
    return {**res, "a": a, "b": b, "n": int(len(sous)), "ignorees": ignorees, "permute": False,
            "redaction": _redaction(res, a, b, int(len(sous)))}


# --------------------------------------------------------------- quanti × quanti
def _qq(a, b, sous, discrete=False, sensibilite=True):
    from scipy import stats
    x, y = sous[a].astype(float).to_numpy(), sous[b].astype(float).to_numpy()
    n_lignes = len(x)
    if np.ptp(x) == 0 or np.ptp(y) == 0:
        raise ErreurImport("Une des deux variables est constante : pas de corrélation à mesurer.")
    nx, ny = _normal(x, discrete), _normal(y, discrete)
    normaux = bool(nx and ny and nx["normale"] and ny["normale"])
    gros = n_lignes >= lim('gros_groupe')
    pear = stats.pearsonr(x, y)
    spear = stats.spearmanr(x, y)
    n = len(x)
    pente, origine = np.polyfit(x, y, 1)
    r = float(pear.statistic)
    lineaire = normaux or gros
    if lineaire:
        choix = ("Les deux variables ont une forme compatible avec une loi normale (test de "
                 "Shapiro-Wilk)" if normaux else
                 f"Il y a au moins {lim('gros_groupe')} lignes : le test de la corrélation reste "
                 "fiable même si la forme s'écarte de la loi normale")
        choix += (" : DST utilise la corrélation de Pearson, qui mesure une relation en ligne "
                  "droite. La corrélation de Spearman (sur les rangs) est affichée à côté.")
        principal = {"nom": "Corrélation de Pearson", "stat_nom": "r", "stat": _f(r),
                     "p": _f(pear.pvalue)}
    else:
        pourquoi = ("Une des variables est discrète (un comptage) : DST ne suppose pas de loi "
                    "normale" if discrete else "Au moins une variable s'écarte d'une loi normale "
                    f"et il y a moins de {lim('gros_groupe')} lignes")
        choix = (f"{pourquoi} : DST utilise la corrélation de Spearman (sur les rangs), qui "
                 "mesure une relation qui monte ou descend sans exiger une droite.")
        principal = {"nom": "Corrélation de Spearman", "stat_nom": "ρ",
                     "stat": _f(spear.statistic), "p": _f(spear.pvalue)}
    ic = None
    centre = r if lineaire else float(spear.statistic)
    if n > 3 and abs(centre) < 1:
        marge = (1.96 if lineaire else 1.96 * 1.06) / np.sqrt(n - 3)
        z = np.arctanh(centre)
        ic = [_f(np.tanh(z - marge)), _f(np.tanh(z + marge))]
    force = abs(principal["stat"])
    mot = "très faible" if force < 0.2 else "faible" if force < 0.4 else \
        "modérée" if force < 0.6 else "forte" if force < 0.8 else "très forte"
    sens = "positive (elles montent ensemble)" if principal["stat"] > 0 else \
        "négative (quand l'une monte, l'autre baisse)"
    sig = principal["p"] < lim('seuil_alpha')
    phrase = (f"{principal['nom']} : {principal['stat_nom']} = {nb(principal['stat'])}, "
              f"p-value {pval(principal['p'])}. ")
    phrase += (f"La liaison est {mot} et {sens}, et le hasard l'explique mal." if sig else
               "Rien n'indique de liaison : une corrélation aussi forte apparaît facilement "
               "par hasard.")
    ech = np.arange(n) if n <= lim('points_max') else np.sort(
        np.random.RandomState(prefs.graine()).choice(n, lim('points_max'), replace=False))
    arbre = {"depart": "Deux variables quantitatives", "fin": principal["nom"], "etapes": [
        _etape("Les deux variables sont-elles compatibles avec une loi normale (Shapiro-Wilk), "
               f"ou y a-t-il au moins {lim('gros_groupe')} lignes ?",
               "Corrélation de Pearson (lien en ligne droite)",
               "Corrélation de Spearman (lien de rang)", lineaire)]}
    res = {"cas": "qq", "arbre": arbre, "choix": choix, "principal": principal,
           "phrase": phrase,
           "autres": [{"nom": "Corrélation de Pearson", "stat": _f(r), "p": _f(pear.pvalue)},
                      {"nom": "Corrélation de Spearman", "stat": _f(spear.statistic),
                       "p": _f(spear.pvalue)}],
           "ic": ic, "ic_nom": "r" if lineaire else "ρ",
           "droite": {"pente": _f(pente), "origine": _f(origine)},
           "r2": _f(r * r), "r2_nom": "R² de la droite (r²)",
           "echantillon": bool(n > lim('points_max')),
           "points": [[_f(x[i]), _f(y[i])] for i in ech],
           "attention": "Une corrélation n'est pas une cause. Regarde le nuage : quelques "
                        "valeurs atypiques peuvent créer ou cacher une liaison."}
    if sensibilite:
        res["sensibilite"] = _sensibilite(res, sous, a, b, {}, discrete, [a, b])
    return res


# --------------------------------------------------------------- quali × quali
def _ll(a, b, sous, ordres):
    from scipy import stats
    import pandas as pd
    ta, oa = _etiquettes(sous, a, ordres)
    tb, ob = _etiquettes(sous, b, ordres)
    croise = pd.crosstab(ta, tb)
    if oa:
        croise = croise.reindex([m for m in oa if m in croise.index])
    if ob:
        croise = croise[[m for m in ob if m in croise.columns]]
    if croise.shape[0] < 2 or croise.shape[1] < 2:
        raise ErreurImport("Il faut au moins 2 modalités dans chaque variable.")
    obs = croise.to_numpy()
    n = int(obs.sum())
    khi, p, ddl, attendu = stats.chi2_contingency(obs, correction=False)
    faibles = float((attendu < 5).mean())
    v = float(np.sqrt(khi / (n * (min(obs.shape) - 1))))
    tests = []
    ordinales = a in ordres and b in ordres
    if ordinales:
        rang_a, rang_b = sous[a].astype(float).to_numpy(), sous[b].astype(float).to_numpy()
        spear, kend = stats.spearmanr(rang_a, rang_b), stats.kendalltau(rang_a, rang_b)
        principal = {"nom": "Corrélation de Spearman (ordinales)", "stat_nom": "ρ",
                     "stat": _f(spear.statistic), "p": _f(spear.pvalue)}
        choix = ("Les deux variables sont ordinales : leurs modalités ont un ordre. Le khi-deux "
                 "l'ignorerait, DST utilise donc la corrélation de Spearman (sur les rangs). Le "
                 "tau-b de Kendall, mieux adapté quand il y a beaucoup d'ex æquo, et le khi-deux "
                 "sont affichés à côté.")
        tests += [{"nom": "Tau-b de Kendall", "stat": _f(kend.statistic), "p": _f(kend.pvalue)},
                  {"nom": "Khi-deux d'indépendance (ordre ignoré)", "stat": _f(khi),
                   "p": _f(p)}]
    elif obs.shape == (2, 2) and (attendu < 5).any():
        odds, pf = stats.fisher_exact(obs)
        principal = {"nom": "Test exact de Fisher", "stat_nom": "odds ratio", "stat": _f(odds),
                     "p": _f(pf)}
        choix = ("Le tableau est 2 × 2 et certains effectifs attendus sont inférieurs à 5 : le "
                 "khi-deux serait peu fiable, DST utilise donc le test exact de Fisher.")
        tests.append({"nom": "Khi-deux d'indépendance", "stat": _f(khi), "p": _f(p)})
    else:
        principal = {"nom": "Khi-deux d'indépendance", "stat_nom": "khi-deux", "stat": _f(khi),
                     "p": _f(p), "ddl": int(ddl)}
        choix = "DST utilise le test du khi-deux d'indépendance sur le tableau croisé."
        if faibles > 0.2:
            choix += (f" Attention : {100 * faibles:.0f} % des cases ont un effectif attendu "
                      "inférieur à 5, le test est peu fiable : regroupe des modalités dans la "
                      "Vérification (« Remplacer des valeurs »).")
    force = "très faible" if v < 0.1 else "faible" if v < 0.3 else "modérée" if v < 0.5 else "forte"
    sig = principal["p"] < lim('seuil_alpha')
    phrase = f"{principal['nom']} : "
    phrase += (f"khi-deux = {nb(khi)}, {AVANCE[0]}ddl = {int(ddl)}, {AVANCE[1]}"
               if principal["nom"].startswith("Khi")
               else f"{principal['stat_nom']} = {nb(principal['stat'])}, " if ordinales
               else f"odds ratio = {nb(principal['stat'])}, ")
    phrase += f"p-value {pval(principal['p'])}. "
    if ordinales:
        sens = "elles montent ensemble" if principal["stat"] > 0 else \
            "quand l'une monte, l'autre baisse"
        phrase += (f"Les deux variables sont liées ({sens}) ; V de Cramér = {nb(v, 3)}."
                   if sig else "Rien n'indique que les deux variables soient liées.")
    else:
        phrase += (f"Les deux variables sont liées (V de Cramér = {nb(v, 3)} : liaison {force})."
                   if sig else "Rien n'indique que les deux variables soient liées.")
    residus = (obs - attendu) / np.sqrt(attendu)
    arbre = {"depart": "Deux variables qualitatives", "fin": principal["nom"], "etapes": [
        _etape("Les deux variables sont-elles ordinales (modalités ordonnées) ?",
               "Corrélation de Spearman (et tau-b de Kendall)", "Khi-deux ou test exact de Fisher",
               ordinales),
        _etape("Le tableau est-il 2 × 2 avec des effectifs attendus inférieurs à 5 ?",
               "Test exact de Fisher", "Khi-deux d'indépendance",
               obs.shape == (2, 2) and bool((attendu < 5).any()),
               f"{100 * faibles:.0f} % des cases ont un effectif attendu < 5")]}
    khi_v = stats.chi2_contingency(obs, correction=False)[0]
    ic_v = intervalles.cramer(khi_v, (obs.shape[0] - 1) * (obs.shape[1] - 1), obs.sum(),
                              min(obs.shape)) if min(obs.shape) > 1 else None
    return {"cas": "ll", "arbre": arbre, "choix": choix, "principal": principal,
            "phrase": phrase,
            "autres": tests + [{"nom": "V de Cramér (force de la liaison)", "stat": _f(v),
                                "p": None, "ic": [_f(x) for x in ic_v] if ic_v else None}],
            "lignes": [str(m) for m in croise.index], "colonnes": [str(m) for m in croise.columns],
            "effectifs": obs.tolist(), "attendus": [[_f(c) for c in r] for r in attendu],
            "residus": [[_f(c) for c in r] for r in residus],
            "attention": "Un résidu au-delà de ±2 (cases colorées) signale une case qui contient "
                         "nettement plus ou moins de lignes que si les variables étaient "
                         "indépendantes."}


# --------------------------------------------------------------- quanti × quali
def _welch_anova(groupes):
    from scipy import stats
    k = len(groupes)
    n = np.array([len(g) for g in groupes], dtype=float)
    m = np.array([g.mean() for g in groupes])
    v = np.array([g.var(ddof=1) for g in groupes])
    w = n / v
    moy = (w * m).sum() / w.sum()
    a = (w * (m - moy) ** 2).sum() / (k - 1)
    b = 1 + 2 * (k - 2) / (k ** 2 - 1) * (((1 - w / w.sum()) ** 2) / (n - 1)).sum()
    F = a / b
    ddl2 = (k ** 2 - 1) / (3 * (((1 - w / w.sum()) ** 2) / (n - 1)).sum())
    return float(F), k - 1, float(ddl2), float(stats.f.sf(F, k - 1, ddl2))


def _games_howell(noms, gs):
    """Comparaisons deux à deux sans supposer des variances égales (après l'ANOVA de Welch)."""
    from scipy import stats
    k, res = len(gs), []
    for i in range(k):
        for j in range(i + 1, k):
            vi, vj = gs[i].var(ddof=1) / len(gs[i]), gs[j].var(ddof=1) / len(gs[j])
            ecart = gs[i].mean() - gs[j].mean()
            if vi + vj == 0:
                continue
            ddl = (vi + vj) ** 2 / (vi ** 2 / (len(gs[i]) - 1) + vj ** 2 / (len(gs[j]) - 1))
            q = abs(ecart) / np.sqrt((vi + vj) / 2)
            res.append({"a": noms[i], "b": noms[j], "ecart": _f(ecart),
                        "p": _f(float(stats.studentized_range.sf(q, k, ddl)))})
    return res


def _paires_rangs(noms, gs):
    """Comparaisons deux à deux par Mann-Whitney, p-values corrigées par Holm (après Kruskal)."""
    from scipy import stats
    import multiples
    paires = [(i, j) for i in range(len(gs)) for j in range(i + 1, len(gs))]
    ps = [float(stats.mannwhitneyu(gs[i], gs[j]).pvalue) for i, j in paires]
    return [{"a": noms[i], "b": noms[j], "ecart": _f(np.median(gs[i]) - np.median(gs[j])),
             "p": _f(p)} for (i, j), p in zip(paires, multiples.holm(ps))]


def _moustaches(g):
    """Extrémités de la boîte à moustaches (règle de 1,5 × écart interquartile) et valeurs hors."""
    q1, q3 = np.percentile(g, [25, 75])
    bas, haut = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    dedans = g[(g >= bas) & (g <= haut)]
    hors = g[(g < bas) | (g > haut)]
    return {"bas": _f(dedans.min()), "haut": _f(dedans.max()),
            "hors": [_f(v) for v in hors[:40]]}


def _ql(a, b, sous, ordres, discrete=False, forcer=False, sensibilite=True):
    """a quantitative (discrète ou non), b qualitative."""
    from scipy import stats
    tb, ob = _etiquettes(sous, b, ordres)
    y = sous[a].astype(float)
    ordre = [m for m in (ob or tb.value_counts().index.tolist())]
    groupes = {m: y[tb == m].to_numpy() for m in ordre if (tb == m).sum() >= 1}
    retires = [m for m, g in groupes.items() if len(g) < 2]
    groupes = {m: g for m, g in groupes.items() if len(g) >= 2}
    if len(groupes) < 2:
        raise ErreurImport("Il faut au moins 2 groupes de 2 lignes ou plus.")
    maximum = prefs.lire_config()["groupes_max"]
    if len(groupes) > maximum and not forcer:
        return {"trop_de_groupes": len(groupes), "maximum": maximum}
    noms = list(groupes)
    gs = [groupes[m] for m in noms]
    k = len(gs)
    resume = [{"groupe": m, "n": int(len(g)), "moyenne": _f(g.mean()), "mediane": _f(np.median(g)),
               "ecart_type": _f(g.std(ddof=1)), "min": _f(g.min()), "max": _f(g.max()),
               "q1": _f(np.percentile(g, 25)), "q3": _f(np.percentile(g, 75)),
               **_moustaches(g)} for m, g in zip(noms, gs)]
    if all(np.ptp(g) == 0 for g in gs):
        raise ErreurImport("La variable est constante dans tous les groupes.")
    normaux = []
    for g in gs:
        sh = _normal(g, discrete)
        normaux.append(True if sh is None else bool(sh["normale"]))
    petits = min(len(g) for g in gs) < lim('gros_groupe')
    param = all(normaux) or not petits
    lev = stats.levene(*gs, center="median")
    egales = bool(lev.pvalue >= lim('seuil_alpha'))
    autres = [{"nom": "Test de Levene (variances égales ?)", "stat": _f(lev.statistic),
               "p": _f(lev.pvalue)}]
    raisons = []
    if all(normaux):
        raisons.append("Les valeurs de chaque groupe ont une forme compatible avec une loi normale")
    elif not petits:
        raisons.append(f"Les groupes ont tous au moins {lim('gros_groupe')} lignes : le test des "
                       "moyennes reste fiable même si la forme s'écarte de la loi normale")
    elif discrete:
        raisons.append("La variable est discrète (un comptage) : DST ne suppose pas de loi "
                       "normale et les effectifs sont petits")
    else:
        raisons.append("Au moins un groupe s'écarte d'une loi normale et les effectifs sont "
                       "petits")
    raisons.append("les variances sont " + ("comparables" if egales else "différentes")
                   + f"{AVANCE[0]} (Levene, p-value {pval(lev.pvalue)}){AVANCE[1]}")
    post = None
    if k == 2:
        g1, g2 = gs
        if param:
            F = g1.var(ddof=1) / g2.var(ddof=1)
            pf = 2 * min(stats.f.sf(F, len(g1) - 1, len(g2) - 1),
                         stats.f.cdf(F, len(g1) - 1, len(g2) - 1))
            autres.append({"nom": "Test de Fisher (rapport des variances)", "stat": _f(F),
                           "p": _f(pf)})
            t = stats.ttest_ind(g1, g2, equal_var=egales)
            sp = np.sqrt(((len(g1) - 1) * g1.var(ddof=1) + (len(g2) - 1) * g2.var(ddof=1))
                         / (len(g1) + len(g2) - 2))
            d = float((g1.mean() - g2.mean()) / sp) if sp > 0 else None
            nom = "Test t de Student" if egales else "Test t de Welch"
            principal = {"nom": nom, "stat_nom": "t", "stat": _f(t.statistic), "p": _f(t.pvalue),
                         "ddl": _f(t.df)}
            taille = {"nom": "d de Cohen", "valeur": _f(d)}
            q = "moyennes"
        else:
            u = stats.mannwhitneyu(g1, g2)
            principal = {"nom": "Test de Mann-Whitney", "stat_nom": "U", "stat": _f(u.statistic),
                         "p": _f(u.pvalue)}
            taille = {"nom": "r (taille d'effet)",
                      "valeur": _f(abs(2 * u.statistic / (len(g1) * len(g2)) - 1))}
            q = "distributions (tendance centrale)"
    else:
        if param and egales:
            F, p = stats.f_oneway(*gs)
            tout = np.concatenate(gs)
            ssb = sum(len(g) * (g.mean() - tout.mean()) ** 2 for g in gs)
            sst = ((tout - tout.mean()) ** 2).sum()
            principal = {"nom": "ANOVA à un facteur", "stat_nom": "F", "stat": _f(F), "p": _f(p),
                         "ddl": [k - 1, int(len(tout) - k)]}
            taille = {"nom": "η² (part de variance expliquée)", "valeur": _f(ssb / sst)}
        elif param:
            F, d1, d2, p = _welch_anova(gs)
            principal = {"nom": "ANOVA de Welch (variances inégales)", "stat_nom": "F",
                         "stat": _f(F), "p": _f(p), "ddl": [d1, _f(d2)]}
            tout = np.concatenate(gs)
            ssb = sum(len(g) * (g.mean() - tout.mean()) ** 2 for g in gs)
            taille = {"nom": "η² (part de variance expliquée)",
                      "valeur": _f(ssb / ((tout - tout.mean()) ** 2).sum())}
        else:
            h = stats.kruskal(*gs)
            n_tot = sum(len(g) for g in gs)
            principal = {"nom": "Test de Kruskal-Wallis", "stat_nom": "H", "stat": _f(h.statistic),
                         "p": _f(h.pvalue), "ddl": k - 1}
            taille = {"nom": "ε² (taille d'effet)",
                      "valeur": _f(h.statistic / (n_tot - 1))}
        if principal["p"] is None:
            raise ErreurImport("Le test n'a pas pu être calculé : les valeurs sont identiques, ou "
                               "presque, dans tous les groupes.")
        q = "moyennes" if param else "distributions (tendance centrale)"
        if principal["p"] < lim('seuil_alpha') and param and egales:
            tk = stats.tukey_hsd(*gs)
            post = []
            for i in range(k):
                for j in range(i + 1, k):
                    post.append({"a": noms[i], "b": noms[j],
                                 "ecart": _f(gs[i].mean() - gs[j].mean()),
                                 "p": _f(tk.pvalue[i, j])})
        elif principal["p"] < lim('seuil_alpha'):
            post = _games_howell(noms, gs) if param else _paires_rangs(noms, gs)
    if taille and taille["valeur"] is not None:
        n_tot = sum(len(g) for g in gs)
        if k == 2:
            taille["ic"] = _ic_deux_groupes(_cohen if param else _r_rangs, gs, taille["valeur"])
        elif param:
            taille["ic"] = intervalles.eta2(taille["valeur"], k - 1, n_tot - k)
        else:
            taille["ic"] = intervalles.epsilon2(principal["stat"], k, n_tot)
    sig = principal["p"] < lim('seuil_alpha')
    phrase = f"{principal['nom']} : {principal['stat_nom']} = {nb(principal['stat'])}, "
    ddl = principal.get("ddl")
    if ddl is not None:
        phrase += (f"{AVANCE[0]}ddl = " + (" et ".join(nb(d) for d in ddl) if isinstance(ddl, list)
                                           else nb(ddl)) + f", {AVANCE[1]}")
    phrase += f"p-value {pval(principal['p'])}. "
    phrase += (f"Les {q} diffèrent entre les groupes : l'écart observé est mal expliqué par le "
               "hasard." if sig else f"Rien n'indique que les {q} diffèrent entre les groupes.")
    if taille and taille["valeur"] is not None:
        phrase += f" {taille['nom']} = {nb(taille['valeur'], 3)}{_intervalle(taille.get('ic'))}."
    choix = f"{raisons[0]} ; {raisons[1]}. DST utilise donc : {principal['nom']}."
    if retires:
        choix += f" Groupes ignorés (moins de 2 lignes) : {', '.join(retires)}."
    etapes = [_etape(f"Chaque groupe est-il compatible avec une loi normale, ou a-t-il au moins "
                     f"{lim('gros_groupe')} lignes ?", "Comparer les moyennes",
                     "Comparer les rangs (" + ("Mann-Whitney" if k == 2 else "Kruskal-Wallis")
                     + ")", param)]
    if param:
        etapes.append(_etape("Les variances des groupes sont-elles comparables (Levene) ?",
                             "Test t de Student" if k == 2 else "ANOVA à un facteur",
                             "Test t de Welch" if k == 2 else "ANOVA de Welch", egales,
                             f"p-value de Levene : {pval(lev.pvalue)}"))
    arbre = {"depart": f"Une quantitative et une qualitative à {k} groupes",
             "fin": principal["nom"], "etapes": etapes}
    res = {"cas": "ql", "arbre": arbre, "choix": choix, "principal": principal,
           "phrase": phrase,
           "autres": autres, "groupes": resume, "post_hoc": post, "taille": taille,
           "post_hoc_nom": ("Tukey" if egales and param else "Games-Howell" if param
                            else "Mann-Whitney deux à deux, corrigé par Holm") if post else None,
           "attention": "Un test dit si un écart est peu probable par hasard, pas s'il est "
                        "important : regarde la taille d'effet et le graphique."}
    if sensibilite:
        res["sensibilite"] = _sensibilite(res, sous, a, b, ordres, discrete, [a])
    return res
