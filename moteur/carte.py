"""Carte : les lignes du jeu de données posées comme des points sur un fond de pays.

Elle ne lit que deux colonnes numériques, la latitude et la longitude (en degrés décimaux). Pas de
GeoJSON, de Shapefile ni de polygones : c'est voulu (DECISIONS). Le fond (contours de pays) est un
fichier de l'application : rien n'est demandé à internet.
"""
import numpy as np

import univarie
import reglages as prefs
from reglages import ErreurImport

lim = prefs.limite

NOMS_LAT = ("lat", "latitude", "lat_deg", "latitudes")
NOMS_LON = ("lon", "lng", "long", "longitude", "lon_deg", "longitudes")
# Palette des modalités (couleurs distinguables entre elles) et dégradé des variables numériques :
# la même suite sert au code R exporté.
PALETTE = ["#e9872c", "#3f6fb5", "#4a9a73", "#8a5fb0", "#8c6a3f", "#1f9bb0", "#c0504d",
           "#7f8c3a", "#d2639b", "#5a6c7d", "#b8a21a", "#2b4b7a"]
DEGRADE = ["#f6e3c8", "#f2c08b", "#ee9e50", "#e9872c", "#bd681b", "#8a4a10", "#552c08"]
GRIS = "#b8b8b8"
N_CLASSES = len(DEGRADE)


def _nom(texte):
    return str(texte).strip().lower().replace(" ", "_")


def candidats():
    df, types, _, ordres = univarie.jeu_actif()
    nums, cats, lat, lon = [], [], None, None
    for nom in df.columns:
        genre = univarie.genre_de(nom, types, ordres)
        if genre == "quanti":
            x = df[nom].astype(float)
            ok = x.dropna()
            if not len(ok):
                continue
            mini, maxi = float(ok.min()), float(ok.max())
            nums.append({"nom": nom, "min": round(mini, 4), "max": round(maxi, 4)})
            if lat is None and _nom(nom) in NOMS_LAT and -90 <= mini and maxi <= 90:
                lat = nom
            if lon is None and _nom(nom) in NOMS_LON and -180 <= mini and maxi <= 180:
                lon = nom
        elif genre == "quali":
            cats.append({"nom": nom, "n": int(df[nom].nunique())})
    return {"nums": nums, "cats": cats, "lat": lat, "lon": lon,
            "max_points": lim('max_points_carte'), "max_modalites": lim('max_modalites_carte'),
            "palette": PALETTE, "degrade": DEGRADE, "gris": GRIS}


def possible():
    """Y a-t-il de quoi faire une carte ? Deux colonnes numériques, l'une dont les valeurs tiennent
    entre −90 et 90, l'autre entre −180 et 180. Faux seulement quand c'est certain."""
    try:
        c = candidats()
    except ErreurImport:
        return True
    lats = [n["nom"] for n in c["nums"] if -90 <= n["min"] and n["max"] <= 90]
    lons = [n["nom"] for n in c["nums"] if -180 <= n["min"] and n["max"] <= 180]
    return any(a != b for a in lats for b in lons)


def _colonne(df, nom, types, ordres, quoi):
    if nom not in df.columns:
        raise ErreurImport(f"La colonne « {nom} » n'existe plus : recharge la page.")
    if univarie.genre_de(nom, types, ordres) != "quanti":
        raise ErreurImport(f"{quoi} doit être une colonne quantitative (des nombres), or « {nom} » "
                           "n'en est pas une. Vérifie son type dans l'Import.")
    return df[nom].astype(float)


def _classes_numeriques(x, valides):
    """Sept classes à effectifs voisins (quantiles) : bornes et numéro de classe de chaque ligne."""
    v = x[valides]
    bornes = sorted(set(float(b) for b in np.quantile(v, np.linspace(0, 1, N_CLASSES + 1))))
    if len(bornes) < 3:
        bornes = [float(v.min()), float(v.max())] if v.min() != v.max() else \
            [float(v.min()) - 0.5, float(v.max()) + 0.5]
    k = len(bornes) - 1
    idx = np.clip(np.searchsorted(bornes, x, side="right") - 1, 0, k - 1)
    return bornes, idx


def _fmt(v):
    return f"{v:.4g}".replace(".", ",")


def _couleurs(df, ligne, couleur, types, ordres):
    """Numéro de couleur de chaque point, légende, et ce qu'il faut pour le code R."""
    n = len(ligne)
    if not couleur:
        return np.zeros(n, dtype=int), [], 0, None
    genre = univarie.genre_de(couleur, types, ordres)
    brut = df.loc[ligne, couleur]
    if genre == "quanti":
        x = brut.astype(float).to_numpy()
        valides = ~np.isnan(x)
        if not valides.any():
            return np.full(n, -1), [], n, {"genre": "numerique", "bornes": []}
        bornes, idx = _classes_numeriques(x, valides)
        idx = np.where(valides, idx, -1)
        legende = [{"nom": f"{_fmt(bornes[i])} à {_fmt(bornes[i + 1])}",
                    "n": int((idx == i).sum()), "couleur": DEGRADE[i]}
                   for i in range(len(bornes) - 1)]
        return idx, legende, int((~valides).sum()), {"genre": "numerique", "bornes": bornes}
    texte = brut.astype("object").where(brut.notna(), None).tolist()
    vc = {}
    for t in texte:
        if t is not None:
            vc[str(t)] = vc.get(str(t), 0) + 1
    ordre = sorted(vc, key=lambda m: (-vc[m], m))
    garde = ordre[:lim('max_modalites_carte')]
    reste = ordre[len(garde):]
    pos = {m: i for i, m in enumerate(garde)}
    idx = np.array([-1 if t is None else pos.get(str(t), len(garde)) for t in texte])
    legende = [{"nom": m, "n": vc[m], "couleur": PALETTE[i % len(PALETTE)]}
               for i, m in enumerate(garde)]
    if reste:
        legende.append({"nom": f"Autres ({len(reste)} modalités)", "n": sum(vc[m] for m in reste),
                        "couleur": "#7d8791"})
    return idx, legende, int((idx == -1).sum()), \
        {"genre": "qualitative", "modalites": garde, "autres": bool(reste)}


def _tailles(df, ligne, taille, types, ordres):
    """Taille relative (0 à 1) de chaque point, d'après une variable numérique."""
    x = _colonne(df, taille, types, ordres, "La taille").loc[ligne].to_numpy()
    valides = ~np.isnan(x)
    if not valides.any():
        return np.zeros(len(x)), len(x)
    bas, haut = np.quantile(x[valides], [0.02, 0.98])
    t = np.zeros(len(x)) if haut == bas else np.clip((x - bas) / (haut - bas), 0, 1)
    return np.where(valides, t, 0.0), int((~valides).sum())


def cadre_auto(x, y):
    """La fenêtre (ouest, sud, est, nord) qui entoure les points, avec une marge."""
    if not len(x):
        return [-180.0, -60.0, 180.0, 85.0]
    x0, x1, y0, y1 = float(min(x)), float(max(x)), float(min(y)), float(max(y))
    lx, ly = max(x1 - x0, 2.0), max(y1 - y0, 2.0)
    mx, my = lx * 0.08, ly * 0.08
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [round(max(-180.0, cx - lx / 2 - mx), 3), round(max(-90.0, cy - ly / 2 - my), 3),
            round(min(180.0, cx + lx / 2 + mx), 3), round(min(90.0, cy + ly / 2 + my), 3)]


def retenus(lat, lon):
    """Les lignes utilisables, et pourquoi les autres sont écartées."""
    df, types, _, ordres = univarie.jeu_actif()
    if lat == lon:
        raise ErreurImport("Choisis deux colonnes différentes pour la latitude et la longitude.")
    la = _colonne(df, lat, types, ordres, "La latitude")
    lo = _colonne(df, lon, types, ordres, "La longitude")
    vide = la.isna() | lo.isna()
    hors = ~vide & ((la.abs() > 90) | (lo.abs() > 180))
    zero = ~vide & ~hors & (la == 0) & (lo == 0)
    bons = ~(vide | hors | zero)
    inverse = ~vide & hors & (la.abs() <= 180) & (lo.abs() <= 90)
    return df, types, ordres, la, lo, bons, {
        "vides": int(vide.sum()), "hors_plage": int(hors.sum()), "zero": int(zero.sum()),
        "inverses": int(inverse.sum())}


def points(lat, lon, couleur=None, taille=None):
    df, types, ordres, la, lo, bons, ecartes = retenus(lat, lon)
    ligne = df.index[bons.to_numpy()]
    n_bons = len(ligne)
    echantillon = n_bons > lim('max_points_carte')
    if echantillon:
        choix = np.sort(np.random.default_rng(0).choice(n_bons, lim('max_points_carte'),
                                                        replace=False))
        ligne = ligne[choix]
    idx, legende, manquants, detail = _couleurs(df, ligne, couleur, types, ordres)
    t, sans_taille = _tailles(df, ligne, taille, types, ordres) if taille else \
        (np.full(len(ligne), 0.4), 0)
    lats, lons = la.loc[ligne].round(5).tolist(), lo.loc[ligne].round(5).tolist()
    cadre = cadre_auto(lo[bons].tolist(), la[bons].tolist())
    avis = []
    if ecartes["inverses"] and ecartes["inverses"] >= ecartes["hors_plage"] / 2:
        avis.append("Beaucoup de lignes ont une latitude hors de −90 à 90 mais une longitude "
                    "plausible : la latitude et la longitude sont peut-être inversées. "
                    "Échange les deux colonnes dans les menus.")
    if ecartes["zero"]:
        avis.append(f"{ecartes['zero']} ligne(s) valent exactement (0 ; 0), le point de la mer "
                    "au large de l'Afrique : c'est presque toujours une valeur manquante "
                    "remplie par un zéro. Elles sont écartées.")
    return {"lat": lat, "lon": lon, "couleur": couleur, "taille": taille, "n_total": len(df),
            "n_bons": n_bons, "n_affiches": len(ligne), "echantillon": echantillon,
            "ecartes": ecartes, "x": lons, "y": lats, "c": idx.tolist(),
            "l": [int(i) + 1 for i in ligne], "gris": GRIS, "palette": PALETTE,
            "t": [round(v, 3) for v in t],
            "legende": legende, "manquants": manquants, "sans_taille": sans_taille,
            "detail": detail, "cadre": cadre, "avis": avis}
