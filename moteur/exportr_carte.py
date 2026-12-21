"""Code R de la page Carte : les mêmes points, les mêmes couleurs, la même fenêtre."""
import carte
import ressources
from exportr import col, paquets, rs, rv
from exportr_stats import FORMES_R, ORANGE, _choisis, _retouche, formes_actives
from reglages import ErreurImport

CONTINENTS_R = {"Africa": "Afrique", "Antarctica": "Antarctique", "Asia": "Asie",
                "Europe": "Europe", "North America": "Amérique du Nord",
                "South America": "Amérique du Sud", "Oceania": "Océanie",
                "Seven seas (open ocean)": "Îles océaniques"}
ELEMENTS_CARTE = [("carte", "Carte des points", True)]
TITRE = "Carte des points"


def _vue(params, res):
    cadre = params.get("cadre")
    if (isinstance(cadre, list) and len(cadre) == 4
            and all(isinstance(v, (int, float)) for v in cadre)):
        return [round(float(v), 3) for v in cadre]
    return res["cadre"]


def _couleurs_r(res, sp, code):
    """Prépare la colonne de couleur du code R ; vrai s'il y a une échelle de couleurs."""
    det, leg = res["detail"], res["legende"]
    if not det or not leg:
        return False
    neuves = sp.get("couleurs") or {}
    teintes = [neuves.get(e["couleur"], e["couleur"]) for e in leg]
    if det["genre"] == "qualitative":
        mods = det["modalites"]
        autres = ', "Autres"' if det["autres"] else ""
        code += [f"modalites <- {rv(mods)}   # les plus fréquentes, dans l'ordre de DST",
                 "d$groupe <- as.character(d$groupe)",
                 "d$groupe[!is.na(d$groupe) & !(d$groupe %in% modalites)] <- \"Autres\"",
                 f"d$groupe <- factor(d$groupe, levels = c(modalites{autres}))"]
        noms = [*mods, "Autres"][:len(leg)]
        paires = ", ".join(f"{rs(n)} = {rs(t)}" for n, t in zip(noms, teintes))
        code.append(f"couleurs <- c({paires})")
    else:
        code += [f"bornes <- {rv([round(b, 6) for b in det['bornes']])}   # 7 classes de DST",
                 "d$groupe <- cut(d$groupe, breaks = bornes, include.lowest = TRUE, "
                 "right = FALSE, dig.lab = 4)",
                 f"couleurs <- setNames({rv(teintes)}, levels(d$groupe))"]
    return True


def _calcul_r(couleur):
    """Pays ou continent de chaque point d'après ses coordonnées, avec les contours de DST."""
    quoi = "name_fr" if couleur == "@pays" else "continent"
    code = [paquets("sf", "rnaturalearth", "rnaturalearthdata"),
            "# Pays ou continent d'après les coordonnées (contours Natural Earth 50 m, comme DST).",
            "# Un point en mer à plus de 200 km d'un pays reste sans valeur (DST : 2°).",
            "pays <- st_make_valid(ne_countries(scale = 50, returnclass = \"sf\"))",
            "pts <- st_as_sf(d, coords = c(\"lon\", \"lat\"), crs = 4326, remove = FALSE)",
            "proche <- st_nearest_feature(pts, pays)",
            "loin <- as.numeric(st_distance(pts, pays[proche, ], by_element = TRUE)) > 220000"]
    if couleur == "@pays":
        code.append(f"d$groupe <- ifelse(loin, NA, pays${quoi}[proche])")
    else:
        paires = ", ".join(f"{rs(k)} = {rs(v)}" for k, v in CONTINENTS_R.items())
        code += [f"traduction <- c({paires})",
                 f"d$groupe <- ifelse(loin, NA, unname(traduction[pays${quoi}[proche]]))"]
    return code


def _paquets(p):
    noms = ["ggplot2", "maps"]
    if p.get("relief") and ressources.installee("relief"):
        noms.append("jpeg")
    if p.get("detail", "pays") != "pays" and ressources.installee(p.get("detail")):
        noms.append("jsonlite")
    return noms


def _fond_r(p):
    """Code R du relief et du niveau de détail choisis dans DST : ils sont lus dans les fichiers
    que DST a téléchargés (chemin de cet ordinateur). Renvoie (code, relief ?, détail ?)."""
    code, relief, fin = [], False, False
    if p.get("relief") and ressources.installee("relief"):
        relief = True
        code += ["", "# Relief : image téléchargée par DST (Natural Earth, domaine public). "
                     "Adapte le chemin si tu déplaces ce code.",
                 f"relief <- jpeg::readJPEG({rs(ressources.chemin('relief').as_posix())})"]
    detail = p.get("detail", "pays")
    if detail in ("regions", "departements") and ressources.installee(detail):
        fin = True
        code += ["", "# Niveau de détail : contours téléchargés par DST (lus avec jsonlite).",
                 f"contours <- jsonlite::fromJSON({rs(ressources.chemin(detail).as_posix())}, "
                 "simplifyVector = FALSE)",
                 "anneaux <- do.call(rbind, lapply(seq_along(contours), function(i) {",
                 "  g <- contours[[i]]$g",
                 "  polys <- if (g$type == \"Polygon\") list(g$c) else g$c",
                 "  do.call(rbind, lapply(seq_along(polys), function(j)",
                 "    do.call(rbind, lapply(seq_along(polys[[j]]), function(k) {",
                 "      m <- do.call(rbind, lapply(polys[[j]][[k]],",
                 "                                 function(q) c(q[[1]], q[[2]])))",
                 "      data.frame(lon = m[, 1], lat = m[, 2], id = paste(i, j, k))",
                 "    }))))",
                 "}))"]
    return code, relief, fin


def carte_r(params, elements=None):
    p = params or {}
    if not p.get("lat") or not p.get("lon"):
        raise ErreurImport("Choisis la latitude et la longitude avant d'ajouter la carte.")
    if not _choisis(elements, [e[0] for e in ELEMENTS_CARTE]):
        raise ErreurImport("Coche au moins un élément à ajouter.")
    res = carte.points(p["lat"], p["lon"], p.get("couleur") or None, p.get("taille") or None,
                       p.get("zone") or None)
    sp = _retouche("carte", TITRE)
    m = sp.get("masquer", {})
    titre = '""' if m.get("titre") else rs(sp["titre"]) if "titre" in sp else rs(TITRE)
    lx = '""' if m.get("x") else rs(sp["x"]) if "x" in sp else rs(p["lon"])
    ly = '""' if m.get("y") else rs(sp["y"]) if "y" in sp else rs(p["lat"])
    colonnes = [f"lon = {col(p['lon'])}", f"lat = {col(p['lat'])}"]
    calculee = str(p.get("couleur") or "").startswith("@")
    if p.get("couleur") and not calculee:
        colonnes.append(f"groupe = {col(p['couleur'])}")
    if p.get("taille"):
        colonnes.append(f"taille = {col(p['taille'])}")
    x0, y0, x1, y1 = _vue(p, res)
    pt = min(5.0, max(0.3, float(p.get("pt") or 1)))
    code = [paquets(*_paquets(p)), f"d <- data.frame({', '.join(colonnes)})",
            "# comme dans DST : lignes sans coordonnée, hors plage ou à (0 ; 0) écartées",
            "d <- d[!is.na(d$lon) & !is.na(d$lat) & abs(d$lat) <= 90 & abs(d$lon) <= 180 &",
            "       !(d$lat == 0 & d$lon == 0), ]"]
    if res["zone"]:
        zx0, zy0, zx1, zy1 = res["zone"]
        code += ["# « Recalculer avec les points à l'écran » : seuls les points de la zone "
                 f"comptent ({res['hors_zone']} hors zone)",
                 f"d <- d[d$lon >= {zx0} & d$lon <= {zx1} & d$lat >= {zy0} & d$lat <= {zy1}, ]"]
    if res["echantillon"]:
        code.append(f"# DST n'en dessine que {res['n_affiches']} (tirage au hasard, limite "
                    "réglable) ; ce code les dessine toutes.")
    if calculee:
        code += _calcul_r(p["couleur"])
    echelle = _couleurs_r(res, sp, code)
    aes = "aes(x = lon, y = lat"
    point_fixe = "" if p.get("taille") else f", size = {round(1.8 * pt, 2)}"
    formes = echelle and formes_actives(sp) and 2 <= len(res["legende"]) <= len(FORMES_R)
    if echelle:
        aes += ", colour = groupe"
        if formes:
            aes += ", shape = groupe"
    else:
        unie = list((sp.get("couleurs") or {}).values())
        point_fixe += f", colour = {rs(unie[0] if unie else ORANGE)}"
    if p.get("taille"):
        aes += ", size = taille"
    aes += ")"
    fond, relief, fin = _fond_r(p)
    code += fond
    trait = "grey40" if relief else "grey70"
    remplissage = "NA" if relief else "\"white\""
    code += ["", "ggplot() +"]
    if relief:
        code.append("  annotation_raster(relief, xmin = -180, xmax = 180, ymin = -90, ymax = 90) +"
                    "   # relief")
    code.append(f"  borders(\"world\", colour = \"{trait}\", fill = {remplissage}) +"
                "   # contours (maps)")
    if fin:
        code.append("  geom_path(data = anneaux, aes(x = lon, y = lat, group = id), "
                    f"colour = \"{trait}\", linewidth = 0.25, "
                    "inherit.aes = FALSE) +   # niveau de détail")
    code += [f"  geom_point(data = d, mapping = {aes}, alpha = 0.55{point_fixe}) +"]
    if echelle:
        code.append(f"  scale_colour_manual(values = couleurs, na.value = {rs(carte.GRIS)}, "
                    f"name = {rs(res['nom_couleur'])}) +")
    if formes:
        nom = rs(res["nom_couleur"])
        code.append(f"  scale_shape_manual(values = {rv(FORMES_R[:len(res['legende'])])}, "
                    f"na.value = 16, name = {nom}) +   # une forme par couleur (daltonisme)")
    if p.get("taille"):
        bornes = f"c({round(pt, 2)}, {round(5 * pt, 2)})"
        code.append(f"  scale_size(range = {bornes}, name = {rs(p['taille'])}) +"
                    "   # approximation de la taille de DST")
    code += [f"  coord_quickmap(xlim = c({x0}, {x1}), ylim = c({y0}, {y1}), expand = FALSE) +",
             f"  labs(title = {titre}, x = {lx}, y = {ly}) +", "  theme_minimal()",
             "# Les contours de `maps` datent d'avant 2013 et diffèrent un peu de ceux de DST "
             "(Natural Earth)."]
    return {"titre": f"Carte de {p['lat']} et {p['lon']}", "section": "CARTE",
            "sous": p["lat"], "code": "\n".join(code), "ordre": 0}
