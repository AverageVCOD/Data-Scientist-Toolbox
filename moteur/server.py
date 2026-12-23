"""Data Science Toolbox (DST) : serveur local.

Tout tourne sur l'ordinateur de l'étudiant : aucun compte, aucune clé, aucun service
distant. Les fichiers créés par DST vivent dans le dossier « espace » : le supprimer
remet DST à zéro.
"""
import asyncio
import importlib
import importlib.metadata as md
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

import archi_regression
import arret
import bivarie
import cah
import clustering
import groupes
import donnees
import exploitation
import ouvrir_r
import fuites
import miseajour
import graphiques
import historique
import modeles
import exemples
import fusion
import multiples
import multivarie
import projets
import ressources
import tableau
from texte_annotation import MODELES
import reglages as prefs
import regression
import sante
import carte
import serie
import texte
import univarie

lim = prefs.limite

MOTEUR = Path(__file__).resolve().parent
ROOT = MOTEUR.parent
WEB = ROOT / "web"
ESPACE = ROOT / "espace"
TACHES = ESPACE / "taches"
WIN = sys.platform == "win32"

CATEGORIES = [("necessaire", "Nécessaire"), ("donnees", "Lecture de fichiers"),
              ("modeles", "Modèles"), ("texte", "Analyse de texte"), ("carte", "Carte"),
              ("export", "Export")]


# versions acceptées à l'installation : jamais une version majeure que DST n'a pas essayée
BORNES = {
    "pandas": "pandas>=2.2,<4", "numpy": "numpy>=2.0,<3",
    "scikit-learn": "scikit-learn>=1.5,<2", "scipy": "scipy>=1.13,<2",
    "openpyxl": "openpyxl>=3.1,<4", "pyreadstat": "pyreadstat>=1.2,<2",
    "pyarrow": "pyarrow>=16,<27", "torch": "torch>=2.2,<3", "optuna": "optuna>=3.6,<6",
    "statsmodels": "statsmodels>=0.14,<1", "spacy": "spacy>=3.8,<4", "pillow": "pillow>=10,<14"}


def _outil(module, pip, nom, role, requis, utile, sans, spec=None, actif=True, langue=None,
           cat="necessaire"):
    """`pip` : nom du paquet installé ; `spec` : ce qu'on donne à pip pour l'installer ;
    `langue` : un modèle de langue, installé à la demande quand on choisit sa langue."""
    return {"id": module, "pip": pip, "nom": nom, "role": role, "requis": requis,
            "utile": utile, "sans": sans, "spec": spec or BORNES.get(pip, pip),
            "actif": actif, "langue": langue,
            "cat": cat}


# id = module importé ; requis = nécessaire à ce que DST sait faire aujourd'hui
OUTILS = [
    _outil("pandas", "pandas", "pandas", "Lire et manipuler tes tableaux de données", True,
           ["Importer un fichier CSV ou Excel", "Afficher l'aperçu et les types de variables",
            "Préparer les données avant chaque modèle"],
           "DST ne peut rien faire sans lui."),
    _outil("numpy", "numpy", "NumPy", "Calculer sur des nombres", True,
           ["Tous les calculs sur les tableaux de nombres", "Les modèles et les métriques"],
           "DST ne peut rien faire sans lui."),
    _outil("sklearn", "scikit-learn", "scikit-learn", "Les modèles classiques", True,
           ["Régression logistique, CART, forêt aléatoire, boosting, Naive Bayes, KNN",
            "Découpage des données, métriques, matrice de confusion"],
           "Les modèles, les analyses et les métriques ne démarrent pas."),
    _outil("scipy", "scipy", "SciPy", "Calculs scientifiques et tests statistiques", True,
           ["Nécessaire à scikit-learn", "Les tests statistiques (univariée, bivariée…)"],
           "scikit-learn ne démarre pas."),
    _outil("openpyxl", "openpyxl", "openpyxl", "Ouvrir les fichiers Excel", True,
           ["Importer un fichier .xlsx"],
           "Tu pourras importer des CSV, mais pas des fichiers Excel.", cat="donnees"),
    _outil("pyreadstat", "pyreadstat", "pyreadstat", "Ouvrir les fichiers SPSS (.sav)", False,
           ["Importer un fichier .sav"],
           "Tu pourras importer des CSV et Excel, mais pas des fichiers SPSS.", cat="donnees"),
    _outil("pyarrow", "pyarrow", "pyarrow", "Ouvrir les fichiers Parquet", False,
           ["Importer un fichier .parquet"],
           "Tu pourras importer des CSV et Excel, mais pas des fichiers Parquet.", cat="donnees"),
    _outil("torch", "torch", "PyTorch", "Réseaux de neurones (environ 200 Mo)", False,
           ["Le MLP (réseau de neurones), seul modèle qui s'entraîne avec PyTorch",
            "Le dessin du réseau qui apprend"],
           "Tous les autres modèles restent disponibles, mais pas le MLP.", cat="modeles"),
    _outil("optuna", "optuna", "Optuna", "Chercher automatiquement les meilleurs réglages", False,
           ["Le MLP de régression : DST essaie plusieurs tailles de réseau et garde la meilleure"],
           "Le MLP de régression utilise des réglages fixes, choisis d'après le nombre de lignes.",
           cat="modeles"),
    _outil("statsmodels", "statsmodels", "statsmodels", "Régressions et résultats détaillés",
           False,
           ["Pas encore utilisé : prévu pour la régression et l'analyse univariée (V1)"],
           "Rien ne change aujourd'hui.", actif=False, cat="modeles"),
    _outil("spacy", "spacy", "spaCy", "Lire les textes : mots, phrases, nature des mots (environ "
           "30 Mo)", False,
           ["L'analyse de texte : grammaire, vocabulaire, mots fréquents"],
           "La page « Analyse de texte » n'est pas utilisable.", cat="texte"),
    _outil("PIL", "pillow", "Pillow", "Préparer l'image de relief (environ 3 Mo)", False,
           ["Convertir l'image de relief téléchargée pour la carte"],
           "La carte fonctionne, mais sans fond de relief.", cat="carte"),
    _outil("matplotlib", "matplotlib", "Matplotlib", "Graphiques du code Python exporté", False,
           ["Pas encore utilisé : prévu pour les graphiques du code exporté (V2)"],
           "Rien ne change aujourd'hui.", actif=False, cat="export"),
]


def _outils_langues():
    """Un outil par langue de spaCy (fr et en d'abord) : modèle téléchargé sur demande."""
    sortie = []
    for code, (module, nom) in MODELES.items():
        sortie.append(_outil(
            module, module.replace("_", "-"), f"Modèle de langue : {nom.lower()}",
            "Ce que spaCy sait de cette langue (environ 15 Mo)",
            False, [f"L'analyse de texte en {nom.lower()}"],
            f"Les textes en {nom.lower()} ne peuvent pas être analysés.",
            "https://github.com/explosion/spacy-models/releases/download/"
            f"{module}-3.8.0/{module}-3.8.0-py3-none-any.whl", langue=code, cat="texte"))
    return sortie


OUTILS += _outils_langues()
# Briques du serveur (installées par lancer.bat, pas désinstallables depuis l'interface)
SERVEUR = [("FastAPI", "fastapi"), ("Starlette", "starlette"), ("uvicorn", "uvicorn"),
           ("psutil", "psutil")]
WINGET_R = "RProject.R"
LIEN_R = "https://cran.r-project.org/bin/windows/base/"

# Conseils affichés quand une installation échoue (cherchés dans la fin du journal)
CONSEILS = [
    (r"No matching distribution|Could not find a version|getaddrinfo|Temporary failure|"
     r"NewConnectionError|ConnectionError|timed out|Max retries",
     "L'installation n'a pas pu télécharger les outils. Vérifie ta connexion internet "
     "puis réessaie."),
    (r"téléchargement a échoué|urlopen error|HTTP Error",
     "Le téléchargement a échoué. Vérifie ta connexion internet puis réessaie."),
    (r"externally-managed-environment",
     "Cet ordinateur protège son Python. Relance DST avec lancer.bat : il prépare un "
     "environnement dédié."),
    (r"Permission denied|Access is denied|WinError 5",
     "Windows a refusé d'écrire des fichiers. Ferme DST, relance lancer.bat et réessaie."),
    (r"No space left|not enough space|WinError 112",
     "Il n'y a plus assez de place sur le disque. Libère de l'espace puis réessaie."),
]

app = FastAPI(title="Data Science Toolbox")


@app.exception_handler(RequestValidationError)
async def requete_invalide(_requete: Request, erreur: RequestValidationError):
    """Une requête mal formée : un message en français, jamais le jargon de l'outil."""
    champs = ", ".join(sorted({str(e["loc"][-1]) for e in erreur.errors() if e.get("loc")}))
    return JSONResponse({"detail": "La demande est incomplète ou invalide"
                                   + (f" (à vérifier : {champs})." if champs else ".")},
                        status_code=422)
_taches = {}  # id -> (fiche, processus)
_verrou = threading.Lock()
_cache_r = {"t": 0.0, "v": None}


# ------------------------------------------------------------------ ordinateur
def _present(module):
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _outil_par_id(identifiant):
    return next(o for o in OUTILS if o["id"] == identifiant)


def _etat_outil(o):
    """« ok », « incomplet » (fichiers présents mais installation interrompue) ou « absent »."""
    if not _present(o["id"]):
        return "absent"
    return "ok" if _version(o["pip"]) else "incomplet"


def _version(nom_pip):
    try:
        return md.version(nom_pip)
    except md.PackageNotFoundError:
        return ""


def _machine():
    info = {
        "systeme": f"{platform.system()} {platform.release()}",
        "processeur": platform.processor() or platform.machine(),
        "coeurs": os.cpu_count(),
        "ram_go": None,
        "disque_libre_go": round(shutil.disk_usage(ROOT).free / 1e9, 1),
    }
    try:
        import psutil

        info["ram_go"] = round(psutil.virtual_memory().total / 1e9, 1)
    except Exception:  # psutil absent : on n'affiche simplement pas la mémoire
        pass
    return info


def _r():
    if time.time() - _cache_r["t"] < 20 and _cache_r["v"] is not None:
        return _cache_r["v"]
    exe = shutil.which("Rscript")
    if not exe and WIN:
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        trouves = sorted(base.glob("R/R-*/bin/Rscript.exe"))
        exe = str(trouves[-1]) if trouves else None
    res = {"installe": False, "winget": bool(shutil.which("winget")) if WIN else False,
           "lien": LIEN_R}
    if exe:
        res.update(installe=True, chemin=exe, version="")
        try:
            sortie = subprocess.run([exe, "--version"], capture_output=True, text=True,
                                    timeout=15)
            m = re.search(r"version (\d+\.\d+\.\d+)", (sortie.stderr or "") + (sortie.stdout or ""))
            res["version"] = m.group(1) if m else ""
        except (OSError, subprocess.SubprocessError):
            pass
    _cache_r.update(t=time.time(), v=res)
    return res


def _ressources():
    pil = ressources.pillow_present()
    return [{**{k: r[k] for k in ("id", "nom", "role", "poids", "licence")},
             "installe": ressources.installee(r["id"]), "octets": ressources.taille(r["id"]),
             "bloque": "Installe d'abord Pillow (même catégorie)." if r["pillow"] and not pil
             else ""} for r in ressources.RESSOURCES]


_cache_disque = {"t": 0, "v": None}


def _taille_paquet(nom):
    """Taille des fichiers propres d'un paquet pip (les bibliothèques qu'il fait venir ne sont
    pas comptées)."""
    try:
        d = md.distribution(nom)
    except md.PackageNotFoundError:
        return 0
    total = 0
    for f in d.files or []:
        try:
            total += d.locate_file(f).stat().st_size
        except OSError:
            pass
    return total


def _taille_dossier(dossier):
    if not dossier.exists():
        return 0
    return sum(p.stat().st_size for p in dossier.rglob("*") if p.is_file())


@app.get("/api/disque")
def api_disque():
    """Espace pris par DST, par catégorie (outils Python, projets, ressources de la carte)."""
    if time.time() - _cache_disque["t"] < 30 and _cache_disque["v"] is not None:
        return _cache_disque["v"]
    noms = dict(CATEGORIES)
    tailles = {c: 0 for c, _ in CATEGORIES}
    for o in OUTILS:
        tailles[o["cat"]] += _taille_paquet(o["pip"])
    tailles["necessaire"] += sum(_taille_paquet(p) for _, p in SERVEUR)
    tailles["carte"] += sum(ressources.taille(r["id"]) for r in ressources.RESSOURCES)
    projets_o = _taille_dossier(ESPACE / "projets")
    autre = max(0, _taille_dossier(ESPACE) - projets_o
                - sum(ressources.taille(r["id"]) for r in ressources.RESSOURCES))
    segments = [{"id": c, "nom": noms[c], "octets": tailles[c]} for c, _ in CATEGORIES]
    segments += [{"id": "projets", "nom": "Projets", "octets": projets_o},
                 {"id": "autres", "nom": "Autres données de DST", "octets": autre}]
    res = {"segments": [s for s in segments if s["octets"] > 0],
           "total": sum(s["octets"] for s in segments)}
    _cache_disque.update(t=time.time(), v=res)
    return res


@app.get("/api/ressources")
def api_ressources():
    return _ressources()


@app.get("/api/ressources/regions-liste")
def api_regions_liste():
    return ressources.liste_regions()


@app.get("/api/ressources/fichier/{ident}")
def api_ressource_fichier(ident: str):
    if ident not in ressources.PAR_ID or not ressources.installee(ident):
        raise HTTPException(404, "Cette ressource n'est pas téléchargée.")
    chemin = ressources.chemin(ident)
    return FileResponse(chemin, media_type="image/jpeg" if chemin.suffix == ".jpg"
                        else "application/json")


@app.post("/api/ressources/telecharger")
def api_ressource_telecharger(corps: dict = Body(default={})):
    ident = corps.get("id")
    if ident not in ressources.PAR_ID:
        raise HTTPException(400, "Ressource inconnue.")
    r = ressources.PAR_ID[ident]
    if r["pillow"] and not ressources.pillow_present():
        raise HTTPException(400, "Installe d'abord Pillow (Accueil › Mon ordinateur › Carte).")
    if ressources.installee(ident):
        raise HTTPException(400, "Cette ressource est déjà téléchargée.")
    _cache_disque["t"] = 0
    return _demarrer("Téléchargement de", [
        (r["nom"], [sys.executable, str(MOTEUR / "ressources.py"), ident])])


@app.post("/api/ressources/supprimer")
def api_ressource_supprimer(corps: dict = Body(default={})):
    ident = corps.get("id")
    if ident not in ressources.PAR_ID or not ressources.installee(ident):
        raise HTTPException(400, "Cette ressource n'est pas téléchargée.")
    ressources.supprimer(ident)
    _cache_disque["t"] = 0
    return {"ok": True}


@app.get("/api/env")
def api_env():
    """État réel de l'ordinateur : Python, outils installés, R, mémoire, disque."""
    importlib.invalidate_caches()
    outils = []
    for o in OUTILS:
        etat = _etat_outil(o)
        outils.append({**o, "etat": etat, "installe": etat == "ok",
                       "version": _version(o["pip"]) if etat == "ok" else ""})
    manquants = [o["id"] for o in outils if o["requis"] and not o["installe"]]
    return {
        "python": {"version": platform.python_version(), "chemin": sys.executable,
                   "dedie": sys.prefix != sys.base_prefix},
        "machine": _machine(),
        "outils": outils,
        "manquants": manquants,
        "occupe": _occupe(),
        "pip": _version("pip"),
        "serveur": [{"nom": n, "pip": p, "version": _version(p)} for n, p in SERVEUR],
        "r": _r(),
        "categories": [{"id": i, "nom": n} for i, n in CATEGORIES],
        "ressources": _ressources(),
        "maj": miseajour.etat(),
        "dossier": str(ESPACE),
    }


# --------------------------------------------------------------------- tâches
def _ecrire(fiche):
    (TACHES / f"{fiche['id']}.json").write_text(
        json.dumps(fiche, ensure_ascii=False), encoding="utf-8")


def _conseil(journal):
    fin = journal[-4000:]
    for motif, conseil in CONSEILS:
        if re.search(motif, fin, re.I):
            return conseil
    return "L'opération a échoué. Ouvre le détail pour voir le message complet."


def _attendre(fiche, proc):
    code = proc.wait()
    with _verrou:
        if fiche["etat"] == "arrêtée":
            pass
        elif code == 0:
            fiche["etat"] = "terminée"
        else:
            fiche["etat"] = "échec"
            journal = (TACHES / f"{fiche['id']}.log").read_text(encoding="utf-8", errors="replace")
            fiche["conseil"] = _conseil(journal)
        fiche.update(fin=time.time(), code=code)
        _ecrire(fiche)


def _purger(tout=False):
    """Supprime les journaux trop vieux ou en surnombre ; jamais une opération en cours."""
    limite = time.time() - lim('conserve_jours') * 86400
    gardees = 0
    for f in _toutes():
        if f["etat"] == "en cours":
            continue
        gardees += 1
        if tout or gardees > lim('conserve_max') or f["debut"] < limite:
            for suffixe in (".json", ".log"):
                (TACHES / f"{f['id']}{suffixe}").unlink(missing_ok=True)


def lancer(libelle, commande, cwd=ROOT):
    """Lance une commande en arrière-plan, journal dans espace/taches."""
    TACHES.mkdir(parents=True, exist_ok=True)
    _purger()
    tid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    fiche = {"id": tid, "libelle": libelle, "etat": "en cours", "debut": time.time(),
             "fin": None, "code": None, "conseil": ""}
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PIP_NO_INPUT": "1",
           "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if WIN else {}
    try:
        with open(TACHES / f"{tid}.log", "wb") as journal:
            proc = subprocess.Popen(commande, cwd=cwd, stdout=journal, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, env=env, **options)
    except OSError as e:
        raise HTTPException(500, f"Impossible de lancer l'opération : {e}")
    fiche["pid"] = proc.pid
    with _verrou:
        _taches[tid] = (fiche, proc)
        _ecrire(fiche)
    threading.Thread(target=_attendre, args=(fiche, proc), daemon=True).start()
    return fiche


def _en_cours(libelle_debut):
    with _verrou:
        return any(f["etat"] == "en cours" and f["libelle"].startswith(libelle_debut)
                   for f, _ in _taches.values())


def _toutes():
    """Tâches de cette session + celles des sessions précédentes (interrompues si inconnues)."""
    fiches = {}
    if TACHES.exists():
        for p in TACHES.glob("*.json"):
            try:
                f = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if f["etat"] == "en cours" and f["id"] not in _taches:
                f["etat"] = "interrompue"
            fiches[f["id"]] = f
    with _verrou:
        for tid, (f, _) in _taches.items():
            fiches[tid] = dict(f)
    return sorted(fiches.values(), key=lambda f: f["debut"], reverse=True)


def _progression(tid):
    """Avancement lu dans la fin du journal de pip : {pct, texte}, ou None."""
    chemin = TACHES / f"{tid}.log"
    try:
        fin = chemin.read_bytes()[-6000:].decode("utf-8", errors="replace")
    except OSError:
        return None
    ressource = re.findall(r"RESSOURCE (.+)", fin)
    if ressource and "Successfully" not in fin:
        avanc = re.findall(r"Progress (\d+) of (\d+)", fin)
        if "Préparation" in fin:
            return {"pct": None, "texte": "Préparation du fichier…"}
        if avanc:
            fait, total = map(int, avanc[-1])
            return {"pct": round(100 * fait / max(total, 1)),
                    "texte": f"Téléchargement de {ressource[-1]}"}
        return {"pct": None, "texte": f"Téléchargement de {ressource[-1]}…"}
    if "Successfully" in fin:
        return {"pct": 100, "texte": "Terminé"}
    if "Installing collected packages" in fin:
        return {"pct": None, "texte": "Installation des fichiers…"}
    telech = re.findall(r"Downloading (\S+?)-\d", fin)
    avanc = re.findall(r"Progress (\d+) of (\d+)", fin)
    if telech and avanc:
        fait, total = map(int, avanc[-1])
        return {"pct": round(100 * fait / max(total, 1)),
                "texte": f"Téléchargement de {telech[-1]}"}
    if telech:
        return {"pct": None, "texte": f"Téléchargement de {telech[-1]}…"}
    if "Collecting" in fin:
        return {"pct": None, "texte": "Recherche du paquet…"}
    return None


def _avec_progression(fiche):
    if fiche["etat"] == "en cours":
        fiche = {**fiche, "progression": _progression(fiche["id"])}
    return fiche


@app.get("/api/taches")
def api_taches():
    return [_avec_progression(f) for f in _toutes()[:30]]


@app.get("/api/taches/info")
def api_taches_info():
    return {"dossier": str(TACHES), "jours": lim('conserve_jours'), "max": lim('conserve_max')}


@app.post("/api/taches/effacer")
def api_taches_effacer():
    _purger(tout=True)
    return {"ok": True}


@app.get("/api/taches/{tid}")
def api_tache(tid: str, depuis: int = 0):
    fiche = next((f for f in _toutes() if f["id"] == tid), None)
    if not fiche:
        raise HTTPException(404, "Cette opération n'existe plus.")
    chemin = TACHES / f"{tid}.log"
    texte = ""
    if chemin.exists():
        brut = chemin.read_bytes()
        texte = brut[depuis:depuis + 200000].decode("utf-8", errors="replace")
        fiche = {**fiche, "suite": depuis + len(brut[depuis:depuis + 200000])}
    return {**_avec_progression(fiche), "journal": texte}


@app.post("/api/taches/{tid}/arreter")
def api_arreter(tid: str):
    with _verrou:
        trouve = _taches.get(tid)
    if not trouve or trouve[0]["etat"] != "en cours":
        raise HTTPException(404, "Cette opération n'est pas en cours.")
    fiche, proc = trouve
    fiche["etat"] = "arrêtée"
    if WIN:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.terminate()
    return {"ok": True}


# ---------------------------------------------------------------- installations
_file = {"actif": False}   # file d'installations/désinstallations, un outil à la fois
_verrou_file = threading.Lock()


def _occupe():
    return _file["actif"] or _en_cours("Installation") or _en_cours("Désinstallation")


def _parcourir(libelle, commandes):
    """Exécute les commandes l'une après l'autre ; s'arrête si l'une est arrêtée à la main."""
    n = len(commandes)
    try:
        for i, (nom, commande) in enumerate(commandes, 1):
            texte = f"{libelle} {nom}" + (f" ({i}/{n})" if n > 1 else "")
            fiche = lancer(texte, commande)
            fiche["rang"] = [i, n]
            while fiche["etat"] == "en cours":
                time.sleep(0.4)
            if fiche["etat"] == "arrêtée":
                break
    finally:
        _file["actif"] = False


def _demarrer(libelle, commandes):
    with _verrou_file:
        if _occupe():
            raise HTTPException(409, "Une opération est déjà en cours : attends la fin.")
        _file["actif"] = True
    threading.Thread(target=_parcourir, args=(libelle, commandes), daemon=True).start()
    return {"ok": True, "n": len(commandes)}


def _choisir(corps, defaut):
    connus = {o["id"]: o for o in OUTILS}
    ids = corps.get("ids") or defaut
    inconnus = [i for i in ids if i not in connus]
    if inconnus:
        raise HTTPException(400, f"Outil inconnu : {', '.join(inconnus)}.")
    if not ids:
        raise HTTPException(400, "Il n'y a rien à faire.")
    return [connus[i] for i in ids]


_barre = {}


def _barre_pip():
    """« raw » (avancement lisible) n'existe que dans les pip récents ; sinon « off »."""
    version = _version("pip")
    if _barre.get("pip") != version:
        try:
            aide = subprocess.run([sys.executable, "-m", "pip", "install", "--help"],
                                  capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            aide = ""
        _barre.update(pip=version, v="raw" if "raw" in aide else "off")
    return _barre["v"]


@app.post("/api/env/installer")
def api_installer(corps: dict = Body(default={})):
    """Installe les outils demandés (liste blanche), un par un ; par défaut les indispensables.
    Un outil « incomplet » est réinstallé de force."""
    etats = {o["id"]: _etat_outil(o) for o in OUTILS}
    choisis = _choisir(corps, api_env()["manquants"])
    choisis = [o for o in choisis if etats[o["id"]] != "ok"]
    if not choisis:
        raise HTTPException(400, "Tout est déjà installé.")
    base = [sys.executable, "-m", "pip", "install", "--progress-bar", _barre_pip(),
            "--upgrade-strategy", "only-if-needed"]
    return _demarrer("Installation de", [
        (o["nom"], base + (["--force-reinstall"] if etats[o["id"]] == "incomplet" else [])
         + [o["spec"]]) for o in choisis])


@app.post("/api/env/maj-pip")
def api_maj_pip():
    """Met à jour pip lui-même (sans toucher aux autres outils)."""
    return _demarrer("Mise à jour :", [
        ("pip", [sys.executable, "-m", "pip", "install", "--upgrade", "pip"])])


@app.post("/api/env/desinstaller")
def api_desinstaller(corps: dict = Body(default={})):
    """Désinstalle les outils demandés (ou tous), un par un, avec les bibliothèques qu'eux seuls
    réclamaient (voir desinstallation.py). Ne touche jamais au serveur."""
    choisis = [o for o in _choisir(corps, [o["id"] for o in OUTILS])
               if _etat_outil(o) != "absent"]
    if not choisis:
        raise HTTPException(400, "Ces outils ne sont pas installés.")
    garde = ",".join([o["pip"] for o in OUTILS] + [p for _, p in SERVEUR])
    return _demarrer("Désinstallation de", [
        (o["nom"], [sys.executable, str(MOTEUR / "desinstallation.py"), o["pip"], "--garde", garde])
        for o in choisis])


@app.post("/api/env/installer-r")
def api_installer_r():
    """Installe R via winget (Windows 10/11) ; sinon indique où le télécharger."""
    if _r()["installe"]:
        raise HTTPException(400, "R est déjà installé.")
    if not (WIN and shutil.which("winget")):
        raise HTTPException(400, f"L'installation automatique de R n'est pas disponible ici. "
                                 f"Télécharge-le sur {LIEN_R} puis relance DST.")
    if _occupe():
        raise HTTPException(409, "Une opération est déjà en cours : attends la fin.")
    _cache_r["t"] = 0
    return lancer("Installation de R", ["winget", "install", "-e", "--id", WINGET_R,
                                         "--accept-package-agreements",
                                         "--accept-source-agreements"])


@app.post("/api/env/desinstaller-r")
def api_desinstaller_r():
    """Désinstalle R via winget (Windows 10/11)."""
    if not _r()["installe"]:
        raise HTTPException(400, "R n'est pas installé.")
    if not (WIN and shutil.which("winget")):
        raise HTTPException(400, "La désinstallation automatique de R n'est pas disponible ici : "
                                 "désinstalle-le depuis les paramètres de ton système.")
    if _occupe():
        raise HTTPException(409, "Une opération est déjà en cours : attends la fin.")
    _cache_r["t"] = 0
    return lancer("Désinstallation de R", ["winget", "uninstall", "-e", "--id", WINGET_R,
                                            "--accept-source-agreements"])


# ------------------------------------------------------------- mise à jour de DST
@app.get("/api/maj")
def api_maj(frais: bool = False):
    """`frais` : relit la version dans git au lieu de la mémoire de 20 s (après une mise à jour)."""
    return miseajour.etat(force=frais)


@app.get("/api/maj/nouveautes")
def api_maj_nouveautes():
    return miseajour.nouveautes()


@app.post("/api/maj/verifier")
async def api_maj_verifier():
    return await run_in_threadpool(miseajour.verifier)


@app.post("/api/maj/appliquer")
def api_maj_appliquer():
    """Récupère la dernière version (git pull) ; si le dossier vient d'un ZIP, le relie d'abord."""
    e = miseajour.etat(force=True)
    if not e["git"]:
        raise HTTPException(400, "git n'est pas installé : installe-le d'abord, ou télécharge "
                                 "le ZIP sur GitHub.")
    miseajour.oublier()
    if e["depot"]:
        return _demarrer("Mise à jour :", [("DST", miseajour.commande_maj())])
    return _demarrer("Mise à jour :", miseajour.commandes_relier())


@app.post("/api/maj/installer-git")
def api_installer_git():
    """Installe git via winget (Windows 10/11)."""
    if shutil.which("git"):
        raise HTTPException(400, "git est déjà installé.")
    if not (WIN and shutil.which("winget")):
        raise HTTPException(400, "L'installation automatique de git n'est pas disponible ici : "
                                 "télécharge-le sur https://git-scm.com/download/win")
    if _occupe():
        raise HTTPException(409, "Une opération est déjà en cours : attends la fin.")
    miseajour.oublier()
    return lancer("Installation de git", ["winget", "install", "-e", "--id", miseajour.WINGET_GIT,
                                          "--accept-package-agreements",
                                          "--accept-source-agreements"])


@app.post("/api/maj/desinstaller-git")
def api_desinstaller_git():
    """Désinstalle git via winget (Windows 10/11)."""
    if not (WIN and shutil.which("winget")):
        raise HTTPException(400, "Désinstalle git depuis les paramètres de ton système.")
    if _occupe():
        raise HTTPException(409, "Une opération est déjà en cours : attends la fin.")
    miseajour.oublier()
    return lancer("Désinstallation de git", ["winget", "uninstall", "-e", "--id",
                                             miseajour.WINGET_GIT, "--accept-source-agreements"])


@app.post("/api/redemarrer")
def api_redemarrer():
    """Ferme DST avec un code que lancer.bat reconnaît pour le relancer aussitôt."""
    if not os.environ.get("DST_LANCEUR"):
        raise HTTPException(400, "DST n'a pas été lancé par lancer.bat : ferme cette fenêtre "
                                 "puis double-clique de nouveau sur lancer.bat.")
    threading.Timer(0.5, lambda: os._exit(miseajour.CODE_REDEMARRAGE)).start()
    return {"ok": True}


@app.post("/api/remettre-a-neuf")
def api_remettre_a_neuf():
    """Ferme DST avec un code qui demande à lancer.bat de supprimer l'environnement Python (.venv),
    de le recréer avec l'essentiel, puis de relancer DST. Les données et les modèles ne sont pas
    touchés : ils sont dans le dossier « espace »."""
    if not os.environ.get("DST_LANCEUR"):
        raise HTTPException(400, "DST n'a pas été lancé par lancer.bat : ferme cette fenêtre puis "
                                 "double-clique de nouveau sur lancer.bat.")
    threading.Timer(0.5, lambda: os._exit(miseajour.CODE_REMISE_A_NEUF)).start()
    return {"ok": True}


@app.post("/api/quitter")
def api_quitter():
    """Ferme DST proprement (la fenêtre noire se ferme aussi)."""
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return {"ok": True}


# ------------------------------------------------------------------- mode GIGO
ANALYSES_GET = ("/api/univarie/ensemble", "/api/univarie/variable", "/api/bivarie")
ANALYSES_POST = ("/api/multivarie/", "/api/clustering/", "/api/serie", "/api/carte",
                 "/api/texte/",
                 "/api/regression/", "/api/entrainer", "/api/multiples", "/api/architectures/",
                 "/api/exploitation/ajouter", "/api/exploitation/maj")


HOTES_LOCAUX = {"127.0.0.1", "localhost", "[::1]"}


# Un seul écrivain à la fois : deux requêtes qui modifient le projet au même instant (deux
# onglets, double clic) se succèdent au lieu de s'écraser. Les calculs seuls ne sont pas concernés.
_verrou_projet = threading.Lock()
ECRITURES = ("/api/projet", "/api/verification", "/api/exploitation", "/api/graphiques",
             "/api/parametres", "/api/decoupage", "/api/modeles", "/api/architectures",
             "/api/regression", "/api/clustering", "/api/entrainer", "/api/texte/lexiques",
             "/api/historique")


@app.middleware("http")
async def ecritures_en_file(requete: Request, suite):
    chemin = requete.url.path
    if requete.method in ("GET", "HEAD", "OPTIONS") or not chemin.startswith(ECRITURES):
        return await suite(requete)
    while not _verrou_projet.acquire(blocking=False):
        await asyncio.sleep(0.02)
    try:
        cliche = None
        if chemin in historique.CHEMINS:
            cliche = historique.photo(chemin == historique.AJOUT)
        reponse = await suite(requete)
        if cliche and reponse.status_code == 200:
            historique.noter(cliche, chemin)
        return reponse
    finally:
        _verrou_projet.release()


@app.middleware("http")
async def numero_de_calcul(requete: Request, suite):
    arret.JETON.set(requete.headers.get("x-calcul"))
    return await suite(requete)


@app.middleware("http")
async def garde_locale(requete: Request, suite):
    """DST ne répond qu'à ce qui vient de cet ordinateur et de sa propre page : un autre site
    ouvert dans le navigateur ne peut ni lire ni modifier les projets (rebinding DNS, requêtes
    envoyées depuis une autre origine)."""
    hote = requete.headers.get("host", "")
    if hote.rsplit(":", 1)[0] not in HOTES_LOCAUX:
        return JSONResponse({"detail": "DST ne répond qu'à cet ordinateur."}, status_code=403)
    origine = requete.headers.get("origin")
    if origine is not None and origine.split("://", 1)[-1] != hote:
        return JSONResponse({"detail": "Requête refusée : elle ne vient pas de la page de DST."},
                            status_code=403)
    return await suite(requete)


@app.middleware("http")
async def mode_gigo(requete: Request, suite):
    """Refuse de lancer une analyse tant que le mode GIGO est actif et que les données ne sont
    pas propres (code 423). Les pages affichent alors un message avec des liens."""
    chemin = requete.url.path
    analyse = (requete.method == "GET" and chemin in ANALYSES_GET) or \
        (requete.method == "POST" and chemin.startswith(ANALYSES_POST))
    if analyse:
        ignorer = ("doublons",) if chemin.startswith("/api/texte/") else ()
        message = await run_in_threadpool(sante.gigo, ignorer)
        if message:
            return JSONResponse({"detail": message, "gigo": True}, status_code=423)
    return await suite(requete)


# ------------------------------------------------------------------- jeu de données
def _importe(fonction, *args):
    try:
        return fonction(*args)
    except prefs.ErreurImport as e:
        raise HTTPException(422, str(e))


@app.post("/api/calcul/{jeton}/arreter")
def api_calcul_arreter(jeton: str):
    arret.demander(jeton)
    return {"ok": True}


@app.get("/api/historique")
def api_annulations():
    return historique.etat()


@app.post("/api/historique/{sens}")
def api_annulations_deplacer(sens: str):
    if sens == "jointure":
        return _importe(historique.annuler_jointure)
    return _importe(historique.deplacer, sens)


@app.get("/api/projet")
def api_projet():
    return donnees.etat()


@app.post("/api/projet/fichier")
async def api_fichier(request: Request, nom: str = "", mode: str = "remplacer"):
    """Reçoit le fichier par morceaux (jamais en entier en mémoire) puis l'analyse."""
    ext = Path(nom).suffix.lower()
    if ext not in prefs.EXTENSIONS:
        raise HTTPException(400, "Ce format n'est pas pris en charge. Formats acceptés : .csv, "
                                 ".txt, .tsv, .xlsx, .sav (SPSS), .dta (Stata), .parquet. Pour un "
                                 "ancien fichier Excel (.xls), enregistre-le en .xlsx ou .csv.")
    plafond = prefs.taille_max_octets()
    limite = f"{plafond / 1e9:g}".replace(".", ",")
    trop_gros = (f"Ce fichier dépasse la taille maximale de {limite} Go. "
                 "Tu peux la modifier dans « Lecture du fichier ».")
    annonce = request.headers.get("content-length")
    if annonce and annonce.isdigit() and int(annonce) > plafond:
        raise HTTPException(413, trop_gros)
    ESPACE.mkdir(parents=True, exist_ok=True)
    temporaire, taille = ESPACE / "televersement.tmp", 0
    with open(temporaire, "wb") as f:
        async for morceau in request.stream():
            taille += len(morceau)
            if taille > plafond:
                f.close()
                temporaire.unlink(missing_ok=True)
                raise HTTPException(413, trop_gros)
            f.write(morceau)
    if taille == 0:
        temporaire.unlink(missing_ok=True)
        raise HTTPException(400, "Le fichier est vide.")
    try:
        action = fusion.preparer if mode == "ajouter" else donnees.importer
        return await run_in_threadpool(_importe, action, temporaire, nom, ext)
    finally:
        temporaire.unlink(missing_ok=True)


@app.post("/api/projet/ajout/apercu")
def api_ajout_apercu(corps: dict = Body(default={})):
    return _importe(fusion.apercu, corps)


@app.post("/api/projet/ajout/appliquer")
def api_ajout_appliquer(corps: dict = Body(default={})):
    return _importe(fusion.appliquer, corps)


@app.delete("/api/projet/ajout")
def api_ajout_annuler():
    return fusion.annuler()


@app.post("/api/tableau")
def api_tableau(corps: dict = Body(default={})):
    return _importe(tableau.tableau, corps)


@app.get("/api/tableau/ligne")
def api_tableau_ligne(n: int):
    return _importe(tableau.ligne, n)


@app.post("/api/projet/reglages")
async def api_relire(corps: dict = Body(default={})):
    return await run_in_threadpool(_importe, donnees.relire, corps)


@app.get("/api/univarie")
def api_univarie():
    return _importe(univarie.liste)


@app.get("/api/univarie/ensemble")
def api_ensemble():
    return _importe(univarie.ensemble)


@app.get("/api/univarie/variable")
def api_variable(col: str, ref: Optional[float] = None, centiles: Optional[str] = None):
    return _importe(univarie.variable, col, ref, centiles)


@app.get("/api/multivarie/candidats")
def api_candidats():
    return _importe(multivarie.candidats)


@app.get("/api/multivarie/correlations/candidats")
def api_corr_candidats():
    return _importe(multivarie.candidats_correlations)


@app.post("/api/multivarie/correlations")
def api_corr(corps: dict = Body(default={})):
    return _importe(multivarie.correlations, corps.get("variables"),
                    corps.get("methode", "pearson"))


@app.post("/api/multivarie/acp")
def api_acp(corps: dict = Body(default={})):
    return _importe(multivarie.acp, corps.get("variables"), corps.get("colorer"),
                    corps.get("axes"))


@app.post("/api/multivarie/tsne")
def api_tsne(corps: dict = Body(default={})):
    _exiger({"pandas", "numpy", "sklearn", "scipy"})
    return _importe(multivarie.tsne, corps.get("variables"), corps.get("colorer"),
                    corps.get("perplexite"))


@app.post("/api/multivarie/afcm")
def api_afcm(corps: dict = Body(default={})):
    return _importe(multivarie.afcm, corps.get("variables"), corps.get("colorer"),
                    corps.get("axes"))


@app.get("/api/verification")
def api_verification():
    return _importe(donnees.diagnostic)


@app.get("/api/verification/atypiques")
def api_verification_atypiques(col: str):
    return _importe(donnees.lignes_atypiques, col)


@app.get("/api/projet/comparaison")
def api_comparaison():
    return _importe(donnees.comparaison)


@app.get("/api/verification/valeurs")
def api_valeurs(col: str):
    return _importe(donnees.valeurs_colonne, col)


@app.get("/api/projet/export")
def api_export(nom: str = "jeu_de_donnees_dst"):
    propre = re.sub(r"[^\w .-]", "", nom, flags=re.UNICODE).strip(" .") or "jeu_de_donnees_dst"
    dossier = prefs.ESPACE / "export"
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / "export.csv"
    _importe(donnees.exporter, fichier)
    return FileResponse(fichier, filename=propre + ".csv", media_type="text/csv")


@app.post("/api/verification/operation")
def api_operation(corps: dict = Body(default={})):
    _importe(donnees.ajouter_operation, corps)
    return _importe(donnees.diagnostic)


@app.post("/api/verification/normal")
def api_normal(corps: dict = Body(default={})):
    _importe(donnees.marquer_normal, corps.get("quoi"), corps.get("cle"), bool(corps.get("normal")))
    return _importe(donnees.diagnostic)


@app.get("/api/verification/fusion-colonnes")
def api_fusion_colonnes(a: str, b: str):
    return _importe(donnees.diagnostic_fusion, a, b)


@app.post("/api/verification/retirer")
def api_retirer(corps: dict = Body(default={})):
    _importe(donnees.retirer_operation, corps.get("indice"))
    return _importe(donnees.diagnostic)


@app.post("/api/verification/actif")
def api_actif(corps: dict = Body(default={})):
    _importe(donnees.jeu)          # sans jeu chargé : une phrase, pas une erreur du serveur
    donnees.activer_operations(corps.get("actif"))
    return _importe(donnees.diagnostic)


@app.get("/api/projet/modalites")
def api_modalites(col: str):
    return _importe(donnees.modalites, col)


@app.post("/api/projet/ordre")
def api_ordre(corps: dict = Body(default={})):
    return _importe(donnees.enregistrer_ordre, corps.get("col"), corps.get("ordre"))


@app.post("/api/projet/colonne")
def api_colonne(corps: dict = Body(default={})):
    return _importe(donnees.modifier_colonne, corps.get("col"), corps.get("type"), corps.get("nom"))


@app.post("/api/projet/valider")
def api_valider(corps: dict = Body(default={})):
    return _importe(donnees.valider_colonne, corps.get("col"))


@app.delete("/api/projet")
def api_supprimer_projet():
    exploitation.vider()      # les blocs de code décrivaient ce jeu de données
    return donnees.supprimer()


@app.post("/api/fuites")
async def api_fuites(corps: dict = Body(default={})):
    variables = corps.get("variables")
    if not isinstance(variables, list) or not isinstance(corps.get("cible"), str):
        raise HTTPException(422, "Il faut une cible et une liste de variables.")
    return await run_in_threadpool(_importe, fuites.chercher, corps["cible"], variables)


@app.get("/api/graphiques")
def api_graphiques():
    return graphiques.lire()


@app.put("/api/graphiques")
def api_graphiques_ecrire(corps: dict = Body(default={})):
    return _importe(graphiques.ecrire, corps.get("cle"), corps.get("spec"))


@app.get("/api/parametres")
def api_parametres():
    return {"valeurs": prefs.lire_config(),
            "choix": {k: list(v) for k, v in prefs.CHOIX.items()},
            "limites": [dict(zip(("cle", "groupe", "nom", "aide", "defaut", "min", "max", "entier"),
                                 c)) for c in prefs.LIMITES]}


@app.post("/api/parametres")
def api_parametres_ecrire(corps: dict = Body(default={})):
    return {"valeurs": _importe(prefs.ecrire_config, corps)}


# ------------------------------------------------- modèles, architectures, entraînement
def _modele(fonction, *args):
    try:
        return fonction(*args)
    except (modeles.ErreurModele, prefs.ErreurImport) as e:
        raise HTTPException(422, str(e))


def _archi(aid):
    return _modele(modeles.architecture, aid) if aid else None


@app.get("/api/colonnes")
def api_colonnes():
    return {"colonnes": modeles.colonnes()}


@app.get("/api/sante")
def api_sante():
    return _importe(sante.bilan)


@app.get("/api/preparation")
def api_preparation():
    return _importe(sante.preparation)


@app.get("/api/optuna")
def api_optuna():
    return {"installe": _etat_outil(_outil_par_id("optuna")) == "ok"}


@app.get("/api/methodes")
def api_methodes():
    return modeles.methodes()


@app.get("/api/decoupage")
def api_decoupage():
    etat = donnees.etat()
    # les lignes du jeu utilisé (avec tes opérations : doublons retirés, etc.), pas du fichier brut
    return {"decoupage": prefs.lire_decoupage(), "defaut": prefs.DECOUPAGE_DEFAUT,
            "lignes": None if etat["vide"] else len(donnees.jeu()[0])}


@app.post("/api/decoupage")
def api_fixer_decoupage(corps: dict = Body(default={})):
    return _importe(prefs.ecrire_decoupage, corps)


@app.get("/api/modeles")
def api_modeles(archi: str = "", garder: str = None):
    if garder is not None:
        _modele(modeles.purger_vides, garder or None)
    return {"modeles": _modele(lambda: modeles.etat_modeles(_archi(archi)))}


@app.post("/api/modeles")
def api_sauver_modele(corps: dict = Body(default={})):
    return _modele(modeles.sauver_modele, corps)


@app.delete("/api/modeles/{mid}")
def api_supprimer_modele(mid: str):
    return _modele(modeles.supprimer_modele, mid)


@app.get("/api/modeles/{mid}/resultat")
def api_resultat(mid: str, archi: str = ""):
    return _modele(lambda: modeles.resultat(mid, _archi(archi)))


@app.get("/api/modeles/{mid}/historique")
def api_historique(mid: str, archi: str = ""):
    return _modele(lambda: modeles.historique(mid, _archi(archi)))


@app.get("/api/architectures")
def api_architectures():
    return {"architectures": modeles.liste_architectures()}


@app.get("/api/architectures/{aid}")
def api_architecture(aid: str):
    a = _modele(modeles.architecture, aid)
    if a.get("tache") == "regression":
        return {"architecture": a, "etat": _importe(archi_regression.etat, a)}
    return {"architecture": a, "etat": _modele(modeles.etat_architecture, a)}


@app.post("/api/architectures/{aid}/regression")
async def api_entrainer_architecture_regression(aid: str):
    a = _modele(modeles.architecture, aid)
    if a.get("tache") != "regression":
        raise HTTPException(422, "Cette architecture n'est pas une architecture de régression.")
    kinds = {m["kind"] for m in regression.modeles() if m["id"] in
             {x for e in a["etages"] for x in e["modeles"]}}
    _exiger({"pandas", "numpy", "sklearn", "scipy"} | ({"torch"} if "mlp" in kinds else set()))
    return await run_in_threadpool(_importe, archi_regression.entrainer, a)


@app.post("/api/architectures")
def api_sauver_architecture(corps: dict = Body(default={})):
    return _modele(modeles.sauver_architecture, corps)


@app.delete("/api/architectures/{aid}")
def api_supprimer_architecture(aid: str):
    return _modele(modeles.supprimer_architecture, aid)


def _exiger(ids):
    """Refuse de lancer un calcul si un outil nécessaire manque ou est incomplet."""
    for o in OUTILS:
        if o["id"] in ids and _etat_outil(o) != "ok":
            raise HTTPException(422, (
                f"L'outil « {o['nom']} » n'est pas installé, ou son installation est incomplète. "
                "Ouvre l'Accueil, onglet « Mon ordinateur », puis installe-le ou répare-le."))


@app.post("/api/entrainer")
def api_entrainer(corps: dict = Body(default={})):
    if _en_cours("Entraînement"):
        raise HTTPException(409, "Un entraînement est déjà en cours : attends qu'il se termine.")
    a = _archi(corps.get("architecture"))
    chemin, nom = _modele(modeles.plan, None if a else corps.get("modele"), a)
    necessaires = {"pandas", "numpy", "sklearn"}
    contenu = json.loads(Path(chemin).read_text(encoding="utf-8"))
    if any(m["spec"]["kind"] == "mlp" for m in contenu["modeles"]):
        necessaires.add("torch")
    _exiger(necessaires)
    modeles.effacer_live()
    return lancer(f"Entraînement : {nom}",
                  [sys.executable, str(MOTEUR / "entrainer.py"), str(chemin)])


@app.get("/api/live")
def api_live():
    return modeles.live() or {"en_cours": False}


_purger()

def _prechauffer():
    """Charge en arrière-plan les bibliothèques lourdes : la première page d'analyse s'ouvre
    alors sans attendre (le chargement prend plusieurs secondes sous Windows)."""
    for nom in ("pandas", "numpy", "scipy.stats", "sklearn.linear_model", "sklearn.cluster"):
        try:
            importlib.import_module(nom)
        except ImportError:
            pass   # outil non installé : l'écran concerné l'expliquera


threading.Thread(target=_prechauffer, daemon=True).start()


# -------------------------------------------------------------------- bivariée
@app.get("/api/bivarie/candidats")
def api_bivarie_candidats():
    return _importe(bivarie.candidats)


@app.get("/api/bivarie")
def api_bivarie(a: str, b: str, forcer: bool = False):
    return _importe(bivarie.analyse, a, b, forcer)


# ------------------------------------------------------------------- clustering
@app.get("/api/clustering/candidats")
def api_clustering_candidats():
    return _importe(clustering.candidats)


@app.get("/api/cah/candidats")
def api_cah_candidats():
    return _importe(cah.candidats)


@app.get("/api/clustering/resumes")
def api_clustering_resumes(kind: str = None, garder: str = None):
    return _importe(groupes.resumes, kind, garder)


@app.get("/api/clustering/modeles")
def api_clustering_modeles(kind: str = None):
    return _importe(groupes.modeles, kind)


@app.post("/api/clustering/modeles")
def api_clustering_creer(corps: dict = Body(default={})):
    return _importe(groupes.creer, corps.get("kind"), corps.get("nom"))


@app.put("/api/clustering/modeles/{mid}")
def api_clustering_renommer(mid: str, corps: dict = Body(default={})):
    return _importe(groupes.renommer, mid, corps.get("nom"))


@app.get("/api/clustering/{mid}/historique")
def api_clustering_historique(mid: str):
    return _importe(groupes.historique, mid)


@app.delete("/api/clustering/{mid}")
def api_clustering_supprimer(mid: str):
    return _importe(groupes.supprimer, mid)


@app.post("/api/clustering/{mid}/comparer")
def api_clustering_comparer(mid: str, corps: dict = Body(default={})):
    return _importe(clustering.comparer, mid, corps.get("variables"))


@app.get("/api/clustering/{mid}")
def api_clustering_lire(mid: str):
    kind = _importe(lambda: groupes.modele(mid)["kind"])
    return _importe((clustering if kind == "kmeans" else cah).lire, mid) or {"vide": True}


@app.post("/api/clustering/{mid}")
async def api_clustering_lancer(mid: str, corps: dict = Body(default={})):
    _exiger({"pandas", "numpy", "sklearn", "scipy"})
    if _importe(lambda: groupes.modele(mid)["kind"]) == "cah":
        return await run_in_threadpool(_importe, cah.cah, mid, corps.get("variables"),
                                       corps.get("lien", "ward"), corps.get("k"))
    return await run_in_threadpool(_importe, clustering.kmeans, mid, corps.get("variables"),
                                   corps.get("k"))


# ------------------------------------------------------------------- série temporelle
@app.get("/api/serie/candidats")
def api_serie_candidats():
    return _importe(serie.candidats)


@app.post("/api/serie")
async def api_serie(corps: dict = Body(default={})):
    _exiger({"pandas", "numpy", "scipy"})
    return await run_in_threadpool(
        _importe, serie.analyser, corps.get("date"), corps.get("valeur"), corps.get("pas"),
        corps.get("agregation", "moyenne"), corps.get("saison"), corps.get("test"),
        corps.get("horizon"), corps.get("multiplicatif"))


# ------------------------------------------------------------------------------- carte
@app.get("/api/carte/candidats")
def api_carte_candidats():
    return _importe(carte.candidats)


@app.post("/api/carte")
async def api_carte(corps: dict = Body(default={})):
    _exiger({"pandas", "numpy", "scipy"} if str(corps.get("couleur") or "").startswith("@")
            else {"pandas", "numpy"})
    _champs(corps, "lat", "lon")
    return await run_in_threadpool(_importe, carte.points, corps.get("lat"), corps.get("lon"),
                                   corps.get("couleur") or None, corps.get("taille") or None,
                                   corps.get("zone") or None)


# ------------------------------------------------------------------ analyse de texte
def _champs(corps, *noms):
    """Une demande incomplète reçoit une phrase en français, jamais une erreur technique."""
    manque = [n for n in noms if corps.get(n) in (None, "")]
    if manque:
        raise HTTPException(400, "La demande est incomplète : il manque " + ", ".join(manque)
                            + ". Recharge la page ; si cela continue, signale-le.")


@app.get("/api/texte/candidats")
def api_texte_candidats():
    return _importe(texte.candidats)


@app.post("/api/texte/lancer")
async def api_texte_lancer(corps: dict = Body(default={})):
    _exiger({"pandas", "numpy", "scipy"})
    return await run_in_threadpool(_importe, texte.lancer, corps.get("colonnes") or [],
                                   corps.get("langue", "fr"), corps.get("entites"))


@app.get("/api/texte/etat")
def api_texte_etat():
    return texte.etat()


@app.post("/api/texte/analyse")
async def api_texte_analyse(corps: dict = Body(default={})):
    _champs(corps, "colonne", "langue")
    return await run_in_threadpool(_importe, texte.analyse, corps)


@app.post("/api/texte/mots")
async def api_texte_mots(corps: dict = Body(default={})):
    _champs(corps, "colonne", "langue")
    return await run_in_threadpool(_importe, texte.mots, corps)


@app.post("/api/texte/annoter")
async def api_texte_annoter(corps: dict = Body(default={})):
    _champs(corps, "colonne", "langue", "ligne")
    return await run_in_threadpool(_importe, texte.annoter, corps)


@app.post("/api/texte/csv")
async def api_texte_csv(corps: dict = Body(default={})):
    _champs(corps, "colonne", "langue")
    contenu = await run_in_threadpool(_importe, texte.csv, corps)
    return Response(contenu.encode("utf-8-sig"), media_type="text/csv; charset=utf-8")


@app.put("/api/texte/lexiques/{cle}")
def api_texte_lexique(cle: str, corps: dict = Body(default={})):
    return _importe(texte.lexiques.enregistrer, cle, corps.get("mots"))


# ------------------------------------------------------------------ tests multiples
@app.post("/api/multiples")
async def api_multiples(corps: dict = Body(default={})):
    _exiger({"pandas", "numpy", "scipy"})
    return await run_in_threadpool(_importe, multiples.analyser, corps.get("variables"))


# ------------------------------------------------------------------- régression
@app.get("/api/regression/candidats")
def api_regression_candidats():
    return _importe(regression.colonnes)


@app.get("/api/regression/resumes")
def api_regression_resumes(garder: str = None):
    return _importe(regression.resumes, garder)


@app.get("/api/regression/modeles")
def api_regression_modeles():
    return _importe(regression.modeles)


@app.post("/api/regression/modeles")
def api_regression_creer(corps: dict = Body(default={})):
    return _importe(regression.creer, corps.get("kind"), corps.get("nom"))


@app.put("/api/regression/modeles/{mid}")
def api_regression_renommer(mid: str, corps: dict = Body(default={})):
    return _importe(regression.renommer, mid, corps.get("nom"))


@app.get("/api/regression/{mid}/historique")
def api_regression_historique(mid: str):
    return _importe(regression.historique, mid)


@app.delete("/api/regression/{mid}")
def api_regression_supprimer(mid: str):
    return _importe(regression.supprimer, mid)


@app.get("/api/regression/{mid}")
def api_regression(mid: str):
    return _importe(regression.lire, mid) or {"vide": True}


@app.post("/api/regression/{mid}")
async def api_regression_lancer(mid: str, corps: dict = Body(default={})):
    kind = _importe(regression.kind_de, mid)
    _exiger({"pandas", "numpy", "sklearn", "scipy"} | ({"torch"} if kind == "mlp" else set()))
    if kind == "mlp" and corps.get("optuna") and _etat_outil(_outil_par_id("optuna")) != "ok":
        raise HTTPException(422, "Optuna n'est pas installé : installe-le depuis l'Accueil, "
                                 "onglet « Mon ordinateur », ou décoche l'option.")
    return await run_in_threadpool(_importe, regression.entrainer, mid, corps.get("cible"),
                                   corps.get("variables") or [], corps.get("alpha"),
                                   corps.get("reglages"), bool(corps.get("optuna")))


class PagesFraiches(StaticFiles):
    """Le navigateur redemande les pages à chaque fois : après une mise à jour de DST, le menu
    et les pages ne restent pas ceux de la version précédente."""

    async def get_response(self, path, scope):
        reponse = await super().get_response(path, scope)
        reponse.headers["Cache-Control"] = "no-cache"
        return reponse


# ----------------------------------------------------------------------------- projets
def _projet(fn, *args):
    """Exécute une action sur les projets ; refuse si un calcul est en cours."""
    if any(f["etat"] == "en cours" for f in _toutes()):
        raise HTTPException(409, "Un calcul est en cours : attends sa fin avant de changer de "
                                 "projet (onglet « Activité » de l'Accueil).")
    try:
        res = fn(*args)
    except projets.ErreurProjet as e:
        raise HTTPException(422, str(e))
    _cache_r["t"] = 0
    univarie._cache.update(sig=None, jeu=None)
    return res


@app.get("/api/projets")
def api_projets():
    return {"projets": projets.liste(), "actif": projets.actif()["id"]}


# ---------------------------------------------------------------------- exploitation (code R)
def _exploit(fn, *args):
    try:
        return fn(*args)
    except prefs.ErreurImport as e:
        raise HTTPException(422, str(e))
    except modeles.ErreurModele as e:
        raise HTTPException(422, str(e))
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(422, f"Cette analyse ne peut pas être exportée en R "
                                 f"({type(e).__name__} : {e}). Relance-la puis réessaie.")


@app.get("/api/exploitation")
def api_exploitation():
    return exploitation.etat()


@app.post("/api/exploitation/elements")
def api_exploitation_elements(corps: dict = Body(default={})):
    return _exploit(lambda: [{"id": i, "libelle": t, "coche": c} for i, t, c in
                             exploitation.elements_possibles(corps.get("type"),
                                                             corps.get("params") or {})])


@app.post("/api/exploitation/ajouter")
def api_exploitation_ajouter(corps: dict = Body(default={})):
    blocs, ignores = _exploit(exploitation.ajouter, corps.get("lot"))
    return {"blocs": [{"id": b["id"], "titre": b["titre"]} for b in blocs], "ignores": ignores}


@app.delete("/api/exploitation/bloc/{ident}")
def api_exploitation_retirer(ident: str):
    _exploit(exploitation.retirer, ident)
    return exploitation.etat()


@app.post("/api/exploitation/ordre")
def api_exploitation_ordre(corps: dict = Body(default={})):
    _exploit(exploitation.ordonner, corps.get("ids"))
    return exploitation.etat()


@app.post("/api/exploitation/trier")
def api_exploitation_trier():
    exploitation.trier()
    return exploitation.etat()


@app.post("/api/exploitation/maj")
def api_exploitation_maj(corps: dict = Body(default={})):
    erreurs = _exploit(exploitation.mettre_a_jour, corps.get("id"))
    return {**exploitation.etat(), "erreurs": erreurs}


@app.post("/api/exploitation/reglages")
def api_exploitation_reglages(corps: dict = Body(default={})):
    _exploit(exploitation.reglages, corps)
    return exploitation.etat()


@app.delete("/api/exploitation")
def api_exploitation_vider():
    exploitation.retirer_tout()
    return exploitation.etat()


@app.post("/api/exploitation/verrou")
def api_exploitation_verrou(corps: dict = Body(default={})):
    _exploit(exploitation.verrouiller, corps.get("id"), corps.get("verrou"))
    return exploitation.etat()


@app.get("/api/exploitation/import")
def api_exploitation_import():
    return _importe(exploitation.code_import)


@app.get("/api/exploitation/apercu")
def api_exploitation_apercu():
    return {"fichiers": _exploit(exploitation.assembler)}


def _envoyer(fabrique):
    dossier = Path(tempfile.mkdtemp(prefix="dst_r_"))
    try:
        chemin, nom, genre = _exploit(fabrique, dossier)
    except HTTPException:
        shutil.rmtree(dossier, ignore_errors=True)
        raise
    return FileResponse(chemin, media_type=genre, filename=nom,
                        background=BackgroundTask(shutil.rmtree, dossier, ignore_errors=True))


@app.get("/api/exploitation/telecharger")
def api_exploitation_telecharger():
    return _envoyer(exploitation.telecharger)


@app.get("/api/exploitation/ouvrir")
def api_exploitation_ouvrir_options():
    return ouvrir_r.options()


@app.post("/api/exploitation/ouvrir")
def api_exploitation_ouvrir(corps: dict = Body(default={})):
    return {"message": _exploit(ouvrir_r.ouvrir, corps.get("avec"))}


@app.get("/api/exploitation/donnees")
def api_exploitation_donnees():
    return _envoyer(lambda d: (*exploitation.donnees_jointes(d), "application/octet-stream"))


@app.get("/api/projets/export")
def api_projet_export(id: str = ""):
    """Le projet dans un .zip (téléchargé par le navigateur)."""
    if not id:
        raise HTTPException(422, "Il manque l'identifiant du projet à exporter.")
    fichier = Path(tempfile.mkstemp(suffix=".zip")[1])
    try:
        nom = projets.exporter(id, fichier)
    except projets.ErreurProjet as e:
        fichier.unlink(missing_ok=True)
        raise HTTPException(422, str(e))
    sur = re.sub(r"[^\w .-]", "", nom).strip() or "projet"
    return FileResponse(fichier, media_type="application/zip", filename=f"{sur}.zip",
                        background=BackgroundTask(fichier.unlink, missing_ok=True))


@app.post("/api/projets/importer")
async def api_projet_importer(request: Request):
    """Reçoit un .zip exporté par DST et en fait un nouveau projet."""
    fichier = Path(tempfile.mkstemp(suffix=".zip")[1])
    try:
        with open(fichier, "wb") as f:
            async for morceau in request.stream():
                f.write(morceau)
        return await run_in_threadpool(_projet, projets.importer, fichier)
    finally:
        fichier.unlink(missing_ok=True)


EXEMPLES = {"dinosaures": ("Dinosaures (exemple)", "dinosaures.csv"),
            "articles": ("Articles d'archéologues (exemple de textes)",
                         "articles_archeologues.csv")}


@app.post("/api/projets/exemple")
def api_projet_exemple(corps: dict = Body(default={})):
    """Crée un projet avec un jeu d'exemple fourni avec DST : « dinosaures » ou « articles »."""
    nom, fichier = EXEMPLES.get(corps.get("jeu"), EXEMPLES["dinosaures"])
    exemple = ROOT / "exemples" / fichier
    if not exemple.exists():
        raise HTTPException(404, "Le fichier d'exemple est introuvable dans le dossier de DST.")
    deja = next((p for p in projets.liste() if p["nom"] == nom), None)
    if deja:        # le projet existe déjà : on le rouvre au lieu d'en créer un deuxième
        actif = _projet(projets.ouvrir, deja["id"])
        if not donnees.etat().get("vide"):
            return actif
        # projet vide (un essai précédent a échoué, outils manquants) : on recharge les données
    else:
        actif = _projet(projets.nouveau, nom)
    copie = ESPACE / "televersement.tmp"
    shutil.copyfile(exemple, copie)
    try:
        _importe(donnees.importer, copie, exemple.name, ".csv")
    finally:
        copie.unlink(missing_ok=True)
    if fichier == EXEMPLES["articles"][1]:     # jeu prêt à analyser : ses types sont confirmés
        for c in donnees.etat()["colonnes"]:
            if c["indice"]:
                donnees.valider_colonne(c["orig"])
    return actif


@app.post("/api/projets/exemple/nettoye")
def api_projet_exemple_nettoye():
    """Remplace le jeu du projet ouvert par le jeu dinosaures nettoyé (fabriqué depuis le brut)."""
    brut = ROOT / "exemples" / "dinosaures.csv"
    if not brut.exists():
        raise HTTPException(404, "Le fichier d'exemple est introuvable dans le dossier de DST.")
    ESPACE.mkdir(parents=True, exist_ok=True)
    copie = ESPACE / "televersement.tmp"
    try:
        exemples.dinosaures_propre(brut, copie)
        _importe(donnees.importer, copie, "dinosaures_nettoye.csv", ".csv")
        return _importe(exemples.declarer_ordres, donnees)
    finally:
        copie.unlink(missing_ok=True)


@app.post("/api/projets/exemple/brut")
def api_projet_exemple_brut():
    """Remet le jeu dinosaures brut (avec ses pièges) dans le projet ouvert."""
    brut = ROOT / "exemples" / "dinosaures.csv"
    ESPACE.mkdir(parents=True, exist_ok=True)
    copie = ESPACE / "televersement.tmp"
    shutil.copyfile(brut, copie)
    try:
        return _importe(donnees.importer, copie, brut.name, ".csv")
    finally:
        copie.unlink(missing_ok=True)


@app.post("/api/projets/nouveau")
def api_projet_nouveau(corps: dict = Body(default={})):
    return _projet(projets.nouveau, corps.get("nom"))


@app.post("/api/projets/ouvrir")
def api_projet_ouvrir(corps: dict = Body(default={})):
    return _projet(projets.ouvrir, corps.get("id"))


@app.post("/api/projets/renommer")
def api_projet_renommer(corps: dict = Body(default={})):
    return _projet(projets.renommer, corps.get("id"), corps.get("nom"))


@app.post("/api/projets/supprimer")
def api_projet_supprimer(corps: dict = Body(default={})):
    return _projet(projets.supprimer, corps.get("id"))


@app.get("/api/dev/present")
def api_dev_present():
    """La page développeur n'existe que chez le développeur (fichiers dans .gitignore)."""
    return {"present": importlib.util.find_spec("dev") is not None and (WEB / "dev.html").exists()}


if importlib.util.find_spec("dev") is not None:
    import dev
    app.include_router(dev.routeur)

app.mount("/", PagesFraiches(directory=WEB, html=True), name="web")

