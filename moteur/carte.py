"""Carte : les lignes du jeu de données posées comme des points sur un fond de pays.

Elle ne lit que deux colonnes numériques, la latitude et la longitude (en degrés décimaux). Pas de
GeoJSON, de Shapefile ni de polygones : c'est voulu (DECISIONS). Le fond (contours de pays) est un
fichier de l'application : rien n'est demandé à internet.
"""
import json
from pathlib import Path

import numpy as np

import donnees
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
FOND = Path(__file__).resolve().parent.parent / "web" / "carte-monde50.json"
CALCULEES = [{"id": "@continent", "nom": "Continent (calculé d'après les coordonnées)"},
             {"id": "@pays", "nom": "Pays (calculé d'après les coordonnées)"}]
PROCHE_DEG = 2.0       # un point en mer est rattaché au pays le plus proche à moins de 2°
N_CLASSES = len(DEGRADE)


def _nom(texte):
    return str(texte).strip().lower().replace(" ", "_")


def candidats():
    df, types, _, ordres = univarie.jeu_actif()
    nums, cats, lat, lon = [], [], None, None
    coords = univarie.coordonnees()
    for nom in df.columns:
        genre = univarie.genre_de(nom, types, ordres)
        if genre == "quanti" or nom in coords:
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
    return {"nums": nums, "coord": sorted(coords & set(df.columns)), "cats": cats,
            "calculees": CALCULEES, "lat": lat, "lon": lon,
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
        raise ErreurImport(f"La variable « {nom} » n'existe plus : recharge la page.")
    if types[nom] != "coordonnée" and univarie.genre_de(nom, types, ordres) != "quanti":
        raise ErreurImport(f"{quoi} doit être une variable quantitative (des nombres), "
                           f"or « {nom} » "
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


# ------------------------------------------------- pays et continent d'après les coordonnées
_fond = {}


def _derouler(r):
    """Longitudes continues pour un contour qui traverse la ligne de changement de date."""
    x = r[:, 0].copy()
    saut = np.diff(x)
    pas = np.where(saut > 180, -360, np.where(saut < -180, 360, 0))
    dec = np.concatenate([[0], np.cumsum(pas)])
    if dec[-1] == 0 and dec.any():
        return np.column_stack([x + dec, r[:, 1]])
    return r


def _fond_pays():
    """Les contours de pays (Natural Earth 50 m) lus dans le fichier de l'application."""
    if _fond:
        return _fond
    topo = json.loads(FOND.read_text(encoding="utf-8"))
    sx, sy = topo["transform"]["scale"]
    tx, ty = topo["transform"]["translate"]
    arcs = []
    for a in topo["arcs"]:
        pts = np.cumsum(np.array(a, dtype=float), axis=0)
        arcs.append(np.column_stack([pts[:, 0] * sx + tx, pts[:, 1] * sy + ty]))

    def anneau(idx):
        morceaux = [arcs[i] if i >= 0 else arcs[~i][::-1] for i in idx]
        sortie = [morceaux[0]] + [m[1:] for m in morceaux[1:]]
        return _derouler(np.concatenate(sortie))

    pays, sommets, noms = [], [], []
    for g in topo["objects"]["p"]["geometries"]:
        polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
        morceaux = []
        for poly in polys:
            rings = [anneau(r) for r in poly]
            ext = rings[0]
            morceaux.append(((ext[:, 0].min(), ext[:, 1].min(), ext[:, 0].max(), ext[:, 1].max()),
                             rings))
            sommets.append(ext)
            noms.append(np.full(len(ext), len(pays)))
        pr = g["properties"]
        pays.append({"nom": pr.get("f") or pr["n"], "continent": pr.get("k"), "morceaux": morceaux})
    v = np.concatenate(sommets)
    _fond.update(pays=pays, sommets=v, de=np.concatenate(noms))
    return _fond


def _vecteurs(lon, lat):
    """Points sur la sphère de rayon 1 : leur distance est la corde de leur angle."""
    lo, la = np.radians(lon), np.radians(lat)
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def _dans(rings, px, py):
    """Les points (px, py) sont-ils dans le polygone (parité des croisements, trous compris) ?"""
    dedans = np.zeros(len(px), dtype=bool)
    for r in rings:
        x1, y1 = r[:-1, 0][None, :], r[:-1, 1][None, :]
        x2, y2 = r[1:, 0][None, :], r[1:, 1][None, :]
        for d in range(0, len(px), 400):
            X, Y = px[d:d + 400, None], py[d:d + 400, None]
            croise = (y1 > Y) != (y2 > Y)
            with np.errstate(divide="ignore", invalid="ignore"):
                xc = (x2 - x1) * (Y - y1) / (y2 - y1) + x1
            dedans[d:d + 400] ^= (croise & (X < xc)).sum(axis=1) % 2 == 1
    return dedans


def _quel_pays(lon, lat):
    """Numéro du pays de chaque point (-1 : hors contours). Un point en mer à moins de 2° d'un
    pays est rattaché au plus proche."""
    fond = _fond_pays()
    lon, lat = np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)
    res = np.full(len(lon), -1)
    for num, c in enumerate(fond["pays"]):
        for (x0, y0, x1, y1), rings in c["morceaux"]:
            for dec in (-360, 0, 360):
                cand = np.where((res < 0) & (lon + dec >= x0) & (lon + dec <= x1)
                                & (lat >= y0) & (lat <= y1))[0]
                if len(cand):
                    res[cand[_dans(rings, lon[cand] + dec, lat[cand])]] = num
    reste = np.where(res < 0)[0]
    if len(reste):
        from scipy.spatial import cKDTree
        if "arbre" not in fond:
            fond["arbre"] = cKDTree(_vecteurs(fond["sommets"][:, 0], fond["sommets"][:, 1]))
        dist, proche = fond["arbre"].query(_vecteurs(lon[reste], lat[reste]))
        ok = dist <= 2 * np.sin(np.radians(PROCHE_DEG) / 2)       # longueur de corde de 2°
        res[reste[ok]] = fond["de"][proche[ok]]
    return res


_geo = {}


def noms_calcules(genre, ligne, df, lat, lon):
    """Pays ou continent (texte, ou None) de chaque ligne d'après ses coordonnées."""
    cle = (donnees.signature(), lat, lon, tuple(ligne[:3]), len(ligne))
    if cle not in _geo:
        _geo.clear()
        _geo[cle] = _quel_pays(df.loc[ligne, lon].to_numpy(), df.loc[ligne, lat].to_numpy())
    pays = _fond_pays()["pays"]
    champ = "nom" if genre == "pays" else "continent"
    return [None if i < 0 else pays[i][champ] for i in _geo[cle]]


def _couleurs(df, ligne, couleur, types, ordres, calcul=None):
    """Numéro de couleur de chaque point, légende, et ce qu'il faut pour le code R."""
    n = len(ligne)
    if not couleur:
        return np.zeros(n, dtype=int), [], 0, None
    genre = "quali" if calcul else univarie.genre_de(couleur, types, ordres)
    brut = df.loc[ligne, couleur] if not calcul else None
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
    texte = calcul if calcul else brut.astype("object").where(brut.notna(), None).tolist()
    vc = {}
    for t in texte:
        if t is not None:
            vc[str(t)] = vc.get(str(t), 0) + 1
    ordre = sorted(vc, key=lambda m: (-vc[m], m))
    maxi = lim('max_modalites_carte')
    if len(ordre) == maxi + 1:       # « Autres » ne contiendrait qu'une modalité : autant la nommer
        maxi += 1
    garde = ordre[:maxi]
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
    """Taille relative (0 à 1) de chaque point, d'après une variable numérique, et la légende
    de taille : trois repères (le plus petit, le milieu, le plus grand) avec leur taille."""
    x = _colonne(df, taille, types, ordres, "La taille").loc[ligne].to_numpy()
    valides = ~np.isnan(x)
    if not valides.any():
        return np.zeros(len(x)), len(x), []
    bas, haut = np.quantile(x[valides], [0.02, 0.98])
    t = np.zeros(len(x)) if haut == bas else np.clip((x - bas) / (haut - bas), 0, 1)
    if haut == bas:
        repere = [{"valeur": float(bas), "t": 0.0, "borne": ""}]
    else:
        repere = [{"valeur": float(bas), "t": 0.0, "borne": "≤"},
                  {"valeur": float((bas + haut) / 2), "t": 0.5, "borne": ""},
                  {"valeur": float(haut), "t": 1.0, "borne": "≥"}]
    return np.where(valides, t, 0.0), int((~valides).sum()), repere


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


def cadre_dense(x, y):
    """La fenêtre qui entoure le gros des points : on laisse de côté les 5 % les plus extrêmes
    de chaque côté (quelques points lointains ne dictent plus l'échelle). Peu de points : le cadre
    habituel."""
    if len(x) < 20:
        return cadre_auto(x, y)
    xs, ys = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    return cadre_auto([np.percentile(xs, 5), np.percentile(xs, 95)],
                      [np.percentile(ys, 5), np.percentile(ys, 95)])


def retenus(lat, lon):
    """Les lignes utilisables, et pourquoi les autres sont écartées."""
    df, types, _, ordres = univarie.jeu_actif()
    if lat == lon:
        raise ErreurImport("Choisis deux variables différentes pour la latitude et la longitude.")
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


def _zone(zone):
    """La zone demandée (ouest, sud, est, nord), ou None."""
    if not zone:
        return None
    try:
        x0, y0, x1, y1 = (float(v) for v in zone)
    except (TypeError, ValueError):
        raise ErreurImport("La zone demandée n'est pas valide : recharge la page.") from None
    if not all(np.isfinite([x0, y0, x1, y1])) or x0 >= x1 or y0 >= y1:
        raise ErreurImport("La zone demandée n'est pas valide : recharge la page.")
    return [x0, y0, x1, y1]


def points(lat, lon, couleur=None, taille=None, zone=None):
    """Les points de la carte. Avec une zone (ouest, sud, est, nord), la carte, la légende, les
    classes et l'échelle de taille ne reposent que sur les points de la zone : c'est un filtre
    de la carte seule, les analyses des autres pages gardent toutes les lignes."""
    df, types, ordres, la, lo, bons, ecartes = retenus(lat, lon)
    zone, hors_zone = _zone(zone), 0
    if zone:
        dedans = bons & lo.between(zone[0], zone[2]) & la.between(zone[1], zone[3])
        if not dedans.any():
            raise ErreurImport("Aucun point dans la zone affichée : élargis la vue, ou clique sur "
                               "« Recalcul avec toutes les valeurs ».")
        hors_zone, bons = int(bons.sum() - dedans.sum()), dedans
    ligne = df.index[bons.to_numpy()]
    n_bons = len(ligne)
    echantillon = n_bons > lim('max_points_carte')
    if echantillon:
        choix = np.sort(np.random.default_rng(0).choice(n_bons, lim('max_points_carte'),
                                                        replace=False))
        ligne = ligne[choix]
    calcul, nom_couleur = None, couleur
    if couleur in ("@continent", "@pays"):
        calcul = noms_calcules(couleur[1:], ligne, df, lat, lon)
        nom_couleur = next(c["nom"] for c in CALCULEES if c["id"] == couleur)
    idx, legende, manquants, detail = _couleurs(df, ligne, couleur, types, ordres, calcul)
    t, sans_taille, repere = _tailles(df, ligne, taille, types, ordres) if taille else \
        (np.full(len(ligne), 0.4), 0, [])
    lats, lons = la.loc[ligne].round(5).tolist(), lo.loc[ligne].round(5).tolist()
    cadre = cadre_auto(lo[bons].tolist(), la[bons].tolist())
    cadre_serre = cadre_dense(lo[bons].tolist(), la[bons].tolist())
    avis = []
    if ecartes["inverses"] and ecartes["inverses"] >= ecartes["hors_plage"] / 2:
        avis.append("Beaucoup de lignes ont une latitude hors de −90 à 90 mais une longitude "
                    "plausible : la latitude et la longitude sont peut-être inversées. "
                    "Échange les deux variables dans les menus.")
    if ecartes["zero"]:
        avis.append(f"{ecartes['zero']} ligne(s) valent exactement (0 ; 0), le point de la mer "
                    "au large de l'Afrique : c'est presque toujours une valeur manquante "
                    "remplie par un zéro. Elles sont écartées.")
    return {"lat": lat, "lon": lon, "couleur": couleur, "nom_couleur": nom_couleur,
            "calculee": bool(calcul), "taille": taille, "n_total": len(df),
            "n_bons": n_bons, "n_affiches": len(ligne), "echantillon": echantillon,
            "ecartes": ecartes, "x": lons, "y": lats, "c": idx.tolist(),
            "l": [int(i) + 1 for i in ligne], "gris": GRIS, "palette": PALETTE,
            "t": [round(v, 3) for v in t],
            "legende": legende, "manquants": manquants, "sans_taille": sans_taille,
            "legende_taille": repere, "zone": zone, "hors_zone": hors_zone,
            "detail": detail, "cadre": cadre, "cadre_dense": cadre_serre, "avis": avis}
