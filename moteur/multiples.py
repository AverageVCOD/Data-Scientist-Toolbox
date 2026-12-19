"""Tests multiples : on lance le test adapté sur chaque paire de variables choisies, puis on
corrige les p-values (Bonferroni, Holm) pour tenir compte du nombre de tests réalisés."""
from itertools import combinations

import bivarie
import reglages as prefs
from reglages import ErreurImport
from univarie import _f

lim = prefs.limite



def bonferroni(ps):
    """p ajustée = p × nombre de tests (plafonnée à 1)."""
    m = len(ps)
    return [min(1.0, p * m) for p in ps]


def holm(ps):
    """Holm : on trie les p croissantes, on multiplie la i-ème par (m − i + 1), puis on force la
    suite à ne jamais décroître. Toujours au moins aussi puissant que Bonferroni."""
    m = len(ps)
    ordre = sorted(range(m), key=lambda i: ps[i])
    ajustees, maxi = [0.0] * m, 0.0
    for rang, i in enumerate(ordre):
        maxi = max(maxi, min(1.0, (m - rang) * ps[i]))
        ajustees[i] = maxi
    return ajustees


def benjamini_hochberg(ps):
    """Benjamini-Hochberg : contrôle la part de fausses découvertes (et non la probabilité
    d'en faire une seule). p ajustée = plus petit des p × m / rang, pour les rangs au-dessus."""
    m = len(ps)
    ordre = sorted(range(m), key=lambda i: ps[i], reverse=True)
    ajustees, mini = [0.0] * m, 1.0
    for place, i in enumerate(ordre):
        rang = m - place
        mini = min(mini, ps[i] * m / rang)
        ajustees[i] = mini
    return ajustees


def analyser(variables):
    if not isinstance(variables, list) or len(variables) < 3:
        raise ErreurImport("Choisis au moins 3 variables : avec 2, il n'y a qu'un test, rien à "
                           "corriger.")
    if len(variables) > lim('max_variables_multiples'):
        raise ErreurImport(f"Choisis au plus {lim('max_variables_multiples')} variables à la fois.")
    paires, ecartees = [], []
    for a, b in combinations(variables, 2):
        try:
            r = bivarie.analyse(a, b)
        except ErreurImport as e:
            ecartees.append({"a": a, "b": b, "raison": str(e)})
            continue
        if "trop_de_groupes" in r or not r.get("principal"):
            ecartees.append({"a": a, "b": b, "raison": "trop de groupes à comparer : regroupe des "
                                                       "modalités dans la Vérification."})
            continue
        p = r["principal"]
        if p.get("p") is None:
            ecartees.append({"a": a, "b": b, "raison": "ce test ne donne pas de p-value."})
            continue
        paires.append({"a": a, "b": b, "test": p["nom"], "p": p["p"], "n": r["n"]})
    if len(paires) < 2:
        raise ErreurImport("Moins de 2 paires ont pu être testées : il n'y a rien à corriger.")
    ps = [x["p"] for x in paires]
    for x, pb, ph, pj in zip(paires, bonferroni(ps), holm(ps), benjamini_hochberg(ps)):
        x["p_bonferroni"], x["p_holm"], x["p_bh"] = _f(pb), _f(ph), _f(pj)
        alpha = lim('seuil_alpha')
        x["brut"], x["bonferroni"], x["holm"] = x["p"] < alpha, pb < alpha, ph < alpha
        x["bh"] = pj < alpha
    paires.sort(key=lambda x: x["p"])
    return {"alpha": lim('seuil_alpha'), "m": len(paires), "paires": paires, "ecartees": ecartees,
            "seuil_bonferroni": round(lim('seuil_alpha') / len(paires), 6),
            "synthese": {"brut": sum(x["brut"] for x in paires),
                         "bonferroni": sum(x["bonferroni"] for x in paires),
                         "holm": sum(x["holm"] for x in paires),
                         "bh": sum(x["bh"] for x in paires)},
            "hasard": round(lim('seuil_alpha') * len(paires), 2)}
