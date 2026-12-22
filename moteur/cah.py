"""Classification ascendante hiérarchique (CAH, V1.5) : l'autre façon de faire des groupes.

On part de chaque ligne seule, puis on fusionne à chaque étape les deux groupes les plus proches.
Le dendrogramme garde la trace de toutes les fusions ; on le coupe pour obtenir k groupes.
Variables quantitatives centrées-réduites ; lignes incomplètes ignorées et comptées (T38) ;
nombre de lignes plafonné par un paramètre (le calcul grossit comme le carré)."""
import numpy as np

import arret
import clustering
import donnees
import groupes
import reglages as prefs
import univarie
from reglages import ErreurImport

lim = prefs.limite

MOTEUR = 1
LIENS = {"ward": "Ward (groupes compacts, le plus courant)", "complete": "Lien complet (diamètre)",
         "average": "Lien moyen", "single": "Lien simple (chaînes)"}
_f = clustering._f


def candidats():
    res = clustering.candidats()
    res["liens"] = LIENS
    res["max_lignes"] = prefs.lire_config()["cah_max_lignes"]
    return res


def _sauts(hauteurs):
    """Nombre de groupes juste avant le plus grand saut de hauteur parmi les dernières fusions."""
    h = np.asarray(hauteurs[-(lim('k_max') + 1):], dtype=float)
    if len(h) < 2:
        return 2
    i = int(np.argmax(np.diff(h)))
    return int(min(max(len(h) - i, 2), lim('k_max')))


def cah(mid, variables, lien="ward", k=None):
    nom = groupes.modele(mid)["nom"]
    from scipy.cluster import hierarchy as hi
    if lien not in LIENS:
        raise ErreurImport("Ce type de lien n'existe pas.")
    df, types, _, ordres = univarie.jeu_actif()
    variables = list(dict.fromkeys(variables or []))
    if len(variables) < 2:
        raise ErreurImport("Choisis au moins 2 variables quantitatives.")
    for v in variables:
        if v not in df.columns or univarie.genre_de(v, types, ordres) != "quanti":
            raise ErreurImport(f"« {v} » n'est pas une variable quantitative.")
    complet = df[variables].notna().all(axis=1)
    sous, n = df[complet], int(complet.sum())
    limite = prefs.lire_config()["cah_max_lignes"]
    if n < lim('min_lignes_clustering'):
        raise ErreurImport(f"Il faut au moins {lim('min_lignes_clustering')} lignes complètes ; "
        f"il en "
                           f"reste {n} après avoir ignoré celles qui ont une valeur manquante.")
    if n > limite:
        raise ErreurImport(f"La CAH compare toutes les lignes deux à deux : avec {n} lignes, le "
                           f"calcul serait trop lourd (limite actuelle : {limite}). Tu peux "
                           "relever cette limite dans les Paramètres, ou utiliser K-means.")
    brut = sous[variables].astype(float).to_numpy()
    mu, sd = brut.mean(axis=0), brut.std(axis=0)
    constantes = [v for v, s in zip(variables, sd) if s < 1e-12]
    if constantes:
        raise ErreurImport(f"« {constantes[0]} » est constante sur les lignes retenues : "
                           "retire-la.")
    X = (brut - mu) / sd
    Z = hi.linkage(X, method=lien)
    kmax = min(lim('k_max'), n - 1)
    courbe = []
    for kk in range(2, kmax + 1):
        arret.point()
        lab = hi.fcluster(Z, kk, criterion="maxclust")
        courbe.append({"k": kk, "silhouette": clustering._silhouette(X, lab)})
    auto = max(courbe, key=lambda c: c["silhouette"] if c["silhouette"] is not None else -1)["k"]
    saut = min(_sauts(Z[:, 2]), kmax)
    if k is not None:
        try:
            k = int(k)
        except (TypeError, ValueError):
            raise ErreurImport("Le nombre de groupes doit être un entier.")
        if not 2 <= k <= kmax:
            raise ErreurImport(f"Le nombre de groupes doit être entre 2 et {kmax}.")
    choisi = k or auto
    lab = hi.fcluster(Z, choisi, criterion="maxclust")
    ids = sorted(set(lab.tolist()))
    labels = np.array([ids.index(x) for x in lab])
    tailles = np.bincount(labels, minlength=len(ids))
    centres = np.array([X[labels == g].mean(axis=0) for g in range(len(ids))])
    profil = []
    for j, v in enumerate(variables):
        total = float(((X[:, j] - X[:, j].mean()) ** 2).sum())
        entre = float(sum(tailles[g] * (centres[g, j] - X[:, j].mean()) ** 2
                          for g in range(len(ids))))
        profil.append({"nom": v, "eta2": _f(entre / total if total else 0),
                       "centres": [_f(brut[labels == g, j].mean()) for g in range(len(ids))],
                       "ecarts": [_f(centres[g, j]) for g in range(len(ids))],
                       "moyenne": _f(mu[j])})
    dendro = hi.dendrogram(Z, truncate_mode="lastp", p=min(30, n), no_plot=True)
    coupure = (Z[-choisi, 2] + Z[-(choisi - 1), 2]) / 2 if choisi >= 2 else None
    res = {"moteur": MOTEUR, "variables": variables, "lien": lien, "k": choisi, "k_auto": auto,
           "k_saut": saut, "k_manuel": bool(k and k != auto), "donnees": donnees.signature(),
           "graine": prefs.graine(), "n": {"utilisees": n, "ignorees": int((~complet).sum())},
           "silhouette": next(c["silhouette"] for c in courbe if c["k"] == choisi),
           "courbe": courbe, "tailles": [int(t) for t in tailles], "profil": profil,
           "hauteurs": [_f(h) for h in Z[-(lim('k_max') + 1):, 2]],
           "dendrogramme": {"x": [[_f(v) for v in r] for r in dendro["icoord"]],
                            "y": [[_f(v) for v in r] for r in dendro["dcoord"]],
                            "feuilles": [str(t) for t in dendro["ivl"]],
                            "coupure": _f(coupure) if coupure is not None else None},
           "projection": clustering._projection(X, labels, centres)}
    res["avis"] = _avis(res)
    res["nom"] = nom
    arret.point()
    groupes.ecrire_resultat(mid, res)
    groupes.noter_historique(mid, res)
    return {**res, "id": mid, "a_jour": True}


def _avis(res):
    avis = []
    if res["silhouette"] is not None and res["silhouette"] < lim('seuil_silhouette'):
        avis.append(f"La silhouette est faible ({str(res['silhouette']).replace('.', ',')}) : "
                    "les groupes se chevauchent. La CAH découpe toujours les données, même "
                    "quand il n'y a pas de groupes naturels.")
    petits = [i + 1 for i, t in enumerate(res["tailles"]) if t < 0.03 * res["n"]["utilisees"]]
    if petits:
        avis.append("Le ou les groupe(s) " + ", ".join(str(g) for g in petits)
                    + " contiennent moins de 3 % des lignes : peut-être des valeurs atypiques "
                    "isolées. Le lien simple en produit souvent (effet de chaîne).")
    if res["k_saut"] != res["k"]:
        avis.append(f"Le plus grand saut du dendrogramme suggère {res['k_saut']} groupes, "
                    f"la meilleure silhouette {res['k_auto']}. Tu en as retenu {res['k']}.")
    return avis


def lire(mid):
    groupes.modele(mid)
    res = groupes.lire_fichier(mid)
    if res is None:
        return None
    return {**res, "id": mid, "a_jour": bool(res.get("moteur") == MOTEUR
                                  and res.get("graine") == prefs.graine()
                                  and res.get("donnees") == donnees.signature())}
