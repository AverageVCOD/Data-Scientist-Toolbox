"""Ressources facultatives de la carte (relief, niveaux de détail), téléchargées sur demande.

Tout est open source (Natural Earth : domaine public ; contours français : Licence Ouverte 2.0).
Rien n'est téléchargé sans un clic dans Accueil › Mon ordinateur. Ce fichier sert aussi de
programme : `python ressources.py <id>` télécharge et prépare une ressource (lancé par le serveur,
journal et avancement visibles dans l'onglet Activité)."""
import io
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent / "espace" / "ressources"
NE_VECTEUR = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"

RESSOURCES = [
    {"id": "relief", "nom": "Relief du monde (image)", "fichier": "relief.jpg", "genre": "image",
     "role": "Un fond de relief ombré sous les points de la carte (Natural Earth I).",
     "url": "https://naciscdn.org/naturalearth/50m/raster/NE1_50M_SR_W.zip",
     "poids": "plusieurs dizaines de Mo à télécharger, environ 2 Mo conservés",
     "licence": "Natural Earth, domaine public", "pillow": True},
    {"id": "regions", "nom": "Régions du monde (niveau 1)", "fichier": "regions.json",
     "genre": "contours", "decimales": 2,
     "role": "Contours des régions, états et provinces de chaque pays (Natural Earth).",
     "url": NE_VECTEUR + "ne_10m_admin_1_states_provinces.geojson",
     "poids": "environ 40 Mo à télécharger, environ 19 Mo conservés",
     "licence": "Natural Earth, domaine public", "pillow": False},
    {"id": "departements", "nom": "Départements de France", "fichier": "departements.json",
     "genre": "contours", "decimales": 3,
     "role": "Contours des départements français, métropole et outre-mer.",
     "url": "https://raw.githubusercontent.com/gregoiredavid/france-geojson/master/"
            "departements-version-simplifiee.geojson",
     "poids": "environ 1 Mo",
     "licence": "Licence Ouverte 2.0 (Etalab, d'après OpenStreetMap)", "pillow": False},
]
PAR_ID = {r["id"]: r for r in RESSOURCES}


def chemin(ident):
    return DOSSIER / PAR_ID[ident]["fichier"]


def installee(ident):
    return chemin(ident).exists()


def taille(ident):
    try:
        return chemin(ident).stat().st_size
    except OSError:
        return 0


def pillow_present():
    import importlib.util
    return importlib.util.find_spec("PIL") is not None


def supprimer(ident):
    chemin(ident).unlink(missing_ok=True)


# ------------------------------------------------------------------ programme de téléchargement
def _telecharger(url, dest):
    """Télécharge `url` vers `dest` en écrivant l'avancement (« Progress fait of total »)."""
    req = urllib.request.Request(url, headers={"User-Agent": "DST (Data Science Toolbox)"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0) or 1
        fait, dernier = 0, 0
        while True:
            bloc = r.read(1 << 18)
            if not bloc:
                break
            f.write(bloc)
            fait += len(bloc)
            if fait - dernier > (1 << 20):
                print(f"Progress {fait} of {max(total, fait)}", flush=True)
                dernier = fait


def _arrondi(coord, d):
    if isinstance(coord[0], (int, float)):
        return [round(coord[0], d), round(coord[1], d)]
    sortie = []
    for c in coord:
        r = _arrondi(c, d)
        if isinstance(c[0], (int, float)):
            if sortie and sortie[-1] == r:      # deux points confondus après arrondi : un seul
                continue
        sortie.append(r)
    return sortie


def contours(brut, d):
    """GeoJSON -> liste compacte [{n: nom, g: géométrie arrondie}] (noms français si présents)."""
    sortie = []
    for f in brut.get("features", []):
        pr, g = f.get("properties") or {}, f.get("geometry")
        if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        nom = pr.get("name_fr") or pr.get("nom") or pr.get("name") or pr.get("NAME") or "?"
        pays = pr.get("admin") or pr.get("ADMIN") or ""
        autre = pr.get("name_local") or pr.get("name") or ""
        entree = {"n": nom, "p": pays, "g": {"type": g["type"],
                                              "c": _arrondi(g["coordinates"], d)}}
        if autre and autre != nom:      # le nom d'origine, affiché entre parenthèses
            entree["o"] = autre
        sortie.append(entree)
    return sortie


def _relief(zip_octets, dest):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with zipfile.ZipFile(io.BytesIO(zip_octets)) as z:
        noms = [n for n in z.namelist() if n.lower().endswith((".tif", ".tiff"))]
        if not noms:
            raise ValueError("Le fichier téléchargé ne contient pas d'image de relief.")
        with z.open(noms[0]) as f:
            img = Image.open(io.BytesIO(f.read())).convert("RGB")
    img = img.resize((3200, 1600), Image.LANCZOS)
    img.save(dest, "JPEG", quality=80)


def telecharger(ident, url=None):
    r = PAR_ID[ident]
    DOSSIER.mkdir(parents=True, exist_ok=True)
    print(f"RESSOURCE {r['nom']}", flush=True)
    if r["pillow"] and not pillow_present():
        raise SystemExit("Pillow n'est pas installé : installe-le d'abord "
                         "(Accueil › Mon ordinateur › Carte).")
    brut = DOSSIER / (r["fichier"] + ".part")
    _telecharger(url or r["url"], brut)
    print("Préparation du fichier…", flush=True)
    final = chemin(ident)
    if r["genre"] == "image":
        _relief(brut.read_bytes(), final.with_suffix(".tmp"))
        shutil.move(final.with_suffix(".tmp"), final)
    else:
        donnees = contours(json.loads(brut.read_text(encoding="utf-8")), r["decimales"])
        if not donnees:
            raise ValueError("Le fichier téléchargé ne contient aucun contour lisible.")
        final.write_text(json.dumps(donnees, ensure_ascii=False, separators=(",", ":")),
                         encoding="utf-8")
    brut.unlink(missing_ok=True)
    print(f"Successfully installed {r['nom']} ({final.stat().st_size // 1024} Ko)", flush=True)


_cache_regions = {}


def _boite_principale(g):
    """(ouest, sud, est, nord) du plus grand morceau d'une géométrie."""
    polys = [g["c"]] if g["type"] == "Polygon" else g["c"]
    meilleure, aire = None, -1.0
    for rings in polys:
        xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
        b = (min(xs), min(ys), max(xs), max(ys))
        if (b[2] - b[0]) * (b[3] - b[1]) > aire:
            meilleure, aire = b, (b[2] - b[0]) * (b[3] - b[1])
    return [round(v, 3) for v in meilleure]


def _iso_par_nom_anglais():
    """{nom anglais du pays: code à 2 lettres}, d'après le fond de pays embarqué."""
    topo = json.loads((Path(__file__).resolve().parent.parent / "web"
                       / "carte-monde50.json").read_text(encoding="utf-8"))
    geoms = next(iter(topo["objects"].values()))["geometries"]
    return {g["properties"]["n"]: g["properties"]["i"] for g in geoms
            if g.get("properties", {}).get("i")}


def liste_regions():
    """{code pays: [{n, o, boite}]} pour cadrer la carte sur une région. Léger : pas de contours.
    Vide si le niveau « Régions du monde » n'est pas téléchargé."""
    if not installee("regions"):
        return {}
    f = chemin("regions")
    cle = f.stat().st_mtime
    if _cache_regions.get("cle") == cle:
        return _cache_regions["liste"]
    iso = _iso_par_nom_anglais()
    liste = {}
    for e in json.loads(f.read_text(encoding="utf-8")):
        code = iso.get(e.get("p"))
        if code:
            liste.setdefault(code, []).append(
                {"n": e["n"], "o": e.get("o", ""), "boite": _boite_principale(e["g"])})
    for v in liste.values():
        v.sort(key=lambda r: r["n"].casefold())
    _cache_regions.update(cle=cle, liste=liste)
    return liste


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in PAR_ID:
        raise SystemExit("Ressource inconnue.")
    try:
        telecharger(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    except OSError as e:
        raise SystemExit(f"Le téléchargement a échoué ({e}). Vérifie ta connexion internet.")

