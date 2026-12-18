"""Classification non supervisée : K-means (V1).

Aucune cible : DST cherche des groupes de lignes qui se ressemblent. Variables quantitatives
seulement, centrées-réduites ; lignes incomplètes ignorées et comptées (T38) ; graine du projet.
Le nombre de groupes est choisi par la silhouette (mode simple) ou par l'utilisateur (avancé).
"""
import hashlib
import json

import numpy as np

import donnees
import reglages as prefs
import univarie
from reglages import ErreurImport

lim = prefs.limite

MOTEUR = 2
DOSSIER = prefs.ESPACE / "clustering"
FICHIER = DOSSIER / "kmeans.json"
GROUPES = DOSSIER / "groupes.json"     # le groupe de chaque ligne, pour comparer sans relancer


def _f(x, n=6):
    x = float(x)
    return round(x, n) if np.isfinite(x) else None


def candidats():
    df, types, partiel, ordres = univarie.jeu_actif()
    discret = univarie.discretes()
    res = []
    for nom in df.columns:
        g = univarie.genre_de(nom, types, ordres)
        k = int(df[nom].nunique())
        ok = g == "quanti" and k >= 3
        raison = "" if ok else (
            "K-means ne traite que des nombres" if g != "quanti" else "moins de 3 valeurs")
        na = int(df[nom].isna().sum())
        res.append({"nom": nom, "type": univarie._libelle(nom, types, ordres, discret), "ok": ok,
                    "raison": raison, "na_pct": round(100 * na / len(df), 1) if len(df) else 0.0})
    return {"variables": res, "comparables": _comparables(df, types, ordres),
            "lignes": len(df), "partiel": partiel}


def _comparables(df, types, ordres):
    """Variables auxquelles on peut comparer les groupes (qualitatives ou quantitatives)."""
    res = []
    for nom in df.columns:
        genre, k = univarie.genre_de(nom, types, ordres), int(df[nom].nunique())
        if (genre == "quali" and 2 <= k <= lim('max_modalites')) or (genre == "quanti" and k >= 3):
            res.append({"nom": nom, "genre": genre})
    return res


def _kmeans(X, k, graine):
    from sklearn.cluster import KMeans
    return KMeans(n_clusters=k, n_init=10, random_state=graine).fit(X)


def _coude(courbe):
    """Nombre de groupes au « coude » de l'inertie : le point le plus éloigné de la droite qui
    relie le premier et le dernier point de la courbe (courbe remise entre 0 et 1)."""
    if len(courbe) < 3:
        return courbe[0]["k"]
    k0, k1 = courbe[0]["k"], courbe[-1]["k"]
    hauts = [c["inertie"] for c in courbe]
    ecart = max(hauts[0] - hauts[-1], 1e-12)
    ecarts = [1 - (c["k"] - k0) / (k1 - k0) - (c["inertie"] - hauts[-1]) / ecart for c in courbe]
    return courbe[int(np.argmax(ecarts))]["k"]


def _silhouette(X, labels):
    from sklearn.metrics import silhouette_score
    if len(set(labels)) < 2:
        return None
    return _f(silhouette_score(X, labels, sample_size=min(len(X), lim('max_silhouette')),
                               random_state=prefs.graine()))


def _projection(X, labels, centres):
    """Les deux premiers axes de l'ACP (calculés à la main sur les données centrées-réduites)."""
    Xc = X - X.mean(axis=0)
    u, s, vt = np.linalg.svd(Xc, full_matrices=False)
    part = (s ** 2) / (s ** 2).sum()
    axes = vt[:2].T if vt.shape[0] >= 2 else np.hstack([vt.T, np.zeros((X.shape[1], 1))])
    pts = Xc @ axes
    ech = np.arange(len(X)) if len(X) <= lim('points_max') else np.sort(
        np.random.RandomState(prefs.graine()).choice(len(X), lim('points_max'), replace=False))
    cp = (centres - X.mean(axis=0)) @ axes
    return {"points": [[_f(pts[i, 0]), _f(pts[i, 1]), int(labels[i])] for i in ech],
            "centres": [[_f(c[0]), _f(c[1])] for c in cp],
            "part": [_f(100 * p, 2) for p in part[:2]], "echantillon": len(X) > lim('points_max')}


def cle(variables, k):
    contenu = json.dumps([MOTEUR, sorted(variables), k, donnees.signature()],
                         ensure_ascii=False)
    return hashlib.sha1(contenu.encode("utf-8")).hexdigest()[:12]


def kmeans(variables, k=None):
    """Lance K-means, mesure tout et enregistre le résultat."""
    from sklearn.metrics import adjusted_rand_score
    df, types, _, ordres = univarie.jeu_actif()
    variables = list(dict.fromkeys(variables or []))
    if len(variables) < 2:
        raise ErreurImport("Choisis au moins 2 variables quantitatives.")
    for v in variables:
        if v not in df.columns or univarie.genre_de(v, types, ordres) != "quanti":
            raise ErreurImport(f"« {v} » n'est pas une variable quantitative.")
    complet = df[variables].notna().all(axis=1)
    ignorees = int((~complet).sum())
    sous = df[complet]
    n = len(sous)
    if n < lim('min_lignes_clustering'):
        raise ErreurImport(f"Il faut au moins {lim('min_lignes_clustering')} lignes complètes ; "
        f"il en reste {n} "
                           "après avoir ignoré celles qui ont une valeur manquante.")
    brut = sous[variables].astype(float).to_numpy()
    mu, sd = brut.mean(axis=0), brut.std(axis=0)
    constantes = [v for v, s in zip(variables, sd) if s < 1e-12]
    if constantes:
        raise ErreurImport(f"« {constantes[0]} » est constante sur les lignes retenues : "
                           "retire-la.")
    X = (brut - mu) / sd
    kmax = min(lim('k_max'), n - 1)
    courbe = []
    for kk in range(2, kmax + 1):
        m = _kmeans(X, kk, prefs.graine())
        courbe.append({"k": kk, "inertie": _f(m.inertia_), "silhouette": _silhouette(X, m.labels_)})
    auto = max(courbe, key=lambda c: c["silhouette"] if c["silhouette"] is not None else -1)["k"]
    coude = _coude(courbe)
    if k is not None:
        try:
            k = int(k)
        except (TypeError, ValueError):
            raise ErreurImport("Le nombre de groupes doit être un entier.")
        if not 2 <= k <= kmax:
            raise ErreurImport(f"Le nombre de groupes doit être entre 2 et {kmax}.")
    choisi = k or auto
    m = _kmeans(X, choisi, prefs.graine())
    labels = m.labels_
    autre = _kmeans(X, choisi, prefs.graine() + 1)
    tailles = np.bincount(labels, minlength=choisi)
    sil = next(c["silhouette"] for c in courbe if c["k"] == choisi)
    centres_u = m.cluster_centers_ * sd + mu
    profil = []
    for j, v in enumerate(variables):
        total = float(((X[:, j] - X[:, j].mean()) ** 2).sum())
        entre = float(sum(tailles[g] * (m.cluster_centers_[g, j] - X[:, j].mean()) ** 2
                          for g in range(choisi)))
        profil.append({"nom": v, "eta2": _f(entre / total if total else 0),
                       "centres": [_f(centres_u[g, j]) for g in range(choisi)],
                       "ecarts": [_f(m.cluster_centers_[g, j]) for g in range(choisi)],
                       "moyenne": _f(mu[j])})
    res = {"moteur": MOTEUR, "variables": variables, "k": choisi, "k_auto": auto, "k_coude": coude,
           "k_manuel": bool(k and k != auto), "comparer": [], "graine": prefs.graine(),
           "donnees": donnees.signature(),
           "n": {"utilisees": n, "ignorees": ignorees}, "silhouette": sil,
           "inertie": _f(m.inertia_), "courbe": courbe,
           "tailles": [int(t) for t in tailles],
           "stabilite": _f(adjusted_rand_score(labels, autre.labels_), 3),
           "profil": profil,
           "projection": _projection(X, labels, m.cluster_centers_)}
    res["avis"] = _avis(res)
    res["cle"] = cle(variables, k)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    GROUPES.write_text(json.dumps({"donnees": donnees.signature(),
                                   "lignes": np.flatnonzero(complet.to_numpy()).tolist(),
                                   "groupes": labels.tolist()}), encoding="utf-8")
    FICHIER.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return {**res, "a_jour": True}


def comparer(noms):
    """Compare les groupes trouvés à d'autres variables, sans relancer K-means."""
    import pandas as pd
    from scipy import stats
    try:
        g = json.loads(GROUPES.read_text(encoding="utf-8"))
        res = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ErreurImport("Lance d'abord K-means : il n'y a pas encore de groupes à comparer.")
    if g["donnees"] != donnees.signature():
        raise ErreurImport("Les données ont changé depuis le dernier calcul : relance K-means.")
    df, types, _, ordres = univarie.jeu_actif()
    permis = {c["nom"]: c["genre"] for c in _comparables(df, types, ordres)}
    noms = [v for v in dict.fromkeys(noms or [])]
    for v in noms:
        if v not in permis or v in res["variables"]:
            raise ErreurImport(f"« {v} » ne peut pas être comparée aux groupes.")
    base = df.iloc[g["lignes"]].assign(_groupe=g["groupes"])
    sorties = []
    for v in noms:
        sous = base[base[v].notna()]
        ignorees = int(len(base) - len(sous))
        if permis[v] == "quali":
            croise = pd.crosstab(sous["_groupe"], sous[v].astype(str).to_numpy())
            if croise.shape[1] < 2:
                raise ErreurImport(f"« {v} » n'a qu'une valeur parmi ces lignes.")
            khi, p, ddl, _ = stats.chi2_contingency(croise.to_numpy(), correction=False)
            cr = float(np.sqrt(khi / (croise.values.sum() * (min(croise.shape) - 1))))
            sorties.append({"variable": v, "genre": "quali", "ignorees": ignorees,
                            "modalites": [str(c) for c in croise.columns],
                            "effectifs": croise.to_numpy().tolist(), "khi2": _f(khi),
                            "ddl": int(ddl), "p": _f(p), "cramer": _f(cr)})
        else:
            y = sous[v].astype(float)
            morceaux = [y[sous["_groupe"] == k].to_numpy() for k in range(res["k"])]
            morceaux = [m for m in morceaux if len(m)]
            h = stats.kruskal(*morceaux) if len(morceaux) > 1 else None
            total = float(((y - y.mean()) ** 2).sum())
            entre = sum(len(m) * (m.mean() - y.mean()) ** 2 for m in morceaux)
            sorties.append({"variable": v, "genre": "quanti", "ignorees": ignorees,
                            "moyennes": [_f(y[sous["_groupe"] == k].mean())
                                         if (sous["_groupe"] == k).any() else None
                                         for k in range(res["k"])],
                            "eta2": _f(entre / total if total else 0),
                            "p": None if h is None else _f(h.pvalue)})
    res["comparer"] = noms
    FICHIER.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return {"comparaisons": sorties}


def _avis(res):
    avis = []
    if res["silhouette"] is not None and res["silhouette"] < lim('seuil_silhouette'):
        avis.append(f"La silhouette est faible ({str(res['silhouette']).replace('.', ',')}) : "
                    "les groupes se touchent et se chevauchent. K-means découpe toujours les "
                    "données en groupes, même quand il n'y en a pas de naturels : n'interprète "
                    "pas ces groupes comme des catégories réelles sans autre indice.")
    if res["stabilite"] is not None and res["stabilite"] < 0.8:
        avis.append("Le résultat change quand on relance avec un autre point de départ "
                    f"(stabilité {str(res['stabilite']).replace('.', ',')} sur 1) : les groupes "
                    "ne sont pas très solides.")
    petits = [i + 1 for i, t in enumerate(res["tailles"]) if t < 0.03 * res["n"]["utilisees"]]
    if petits:
        avis.append("Le ou les groupe(s) " + ", ".join(str(g) for g in petits)
                    + " contiennent moins de 3 % des lignes : ce sont peut-être des valeurs "
                    "atypiques isolées plutôt qu'un vrai groupe.")
    if res["k_manuel"]:
        avis.append(f"Tu as choisi {res['k']} groupes ; DST aurait retenu {res['k_auto']} "
                    "(meilleure silhouette).")
    return avis


def lire():
    try:
        res = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {**res, "a_jour": bool(res.get("moteur") == MOTEUR
                                  and res.get("graine") == prefs.graine()
                                  and res.get("donnees") == donnees.signature())}
