"""Projets : plusieurs jeux de données de travail, un seul actif à la fois.

Le projet actif vit à la racine de `espace/` (c'est là que tous les modules lisent et écrivent).
Les autres projets sont rangés dans `espace/projets/<id>/`. Changer de projet déplace les fichiers
entre ces deux endroits : aucun chemin ne change, donc aucun module n'a besoin de le savoir.
"""
import json
import re
import shutil
import time
import unicodedata
import zipfile
from pathlib import Path

import donnees
import reglages as prefs

ESPACE = prefs.ESPACE
RANGEMENT = ESPACE / "projets"
ACTIF = ESPACE / "actif.json"
# ce qui ne suit pas le projet
GARDES = {"config.json", "projets", "actif.json", "taches", "exports_r"}
META = "meta.json"


class ErreurProjet(Exception):
    """Erreur dont le message est destiné à l'utilisateur."""


def _lire(chemin, defaut):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(chemin, contenu):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    Path(chemin).write_text(json.dumps(contenu, ensure_ascii=False, indent=1), encoding="utf-8")


def _contenu():
    return [p for p in ESPACE.iterdir() if p.name not in GARDES] if ESPACE.exists() else []


def _identifiant(nom, existants):
    base = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    mots = re.findall(r"[A-Za-z0-9]+", base)
    ident = "-".join(m.lower() for m in mots)[:40] or "projet"
    final, n = ident, 2
    while final in existants:
        final, n = f"{ident}-{n}", n + 1
    return final


RESERVES_WINDOWS = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} \
    | {f"LPT{i}" for i in range(1, 10)}


def _nom_propre(nom):
    nom = " ".join(str(nom or "").split())
    if not nom:
        raise ErreurProjet("Donne un nom au projet.")
    if len(nom) > 60:
        raise ErreurProjet("Ce nom est trop long (60 caractères au maximum).")
    if nom.split(".")[0].strip().upper() in RESERVES_WINDOWS:
        raise ErreurProjet("Ce nom est réservé par Windows (CON, PRN, AUX, NUL, COM1…) : "
                           "choisis-en un autre.")
    return nom


def _ids():
    return {p.name for p in RANGEMENT.iterdir() if p.is_dir()} if RANGEMENT.exists() else set()


def _resume_actif():
    """Ce que l'on sait du jeu de données du projet actif (pour la liste)."""
    e = donnees.etat()
    if e["vide"]:
        return {"fichier": None, "lignes": None, "colonnes": None}
    return {"fichier": e["fichier"], "lignes": e["lignes_total"], "colonnes": len(e["colonnes"])}


def actif():
    """Projet actif ; le crée au premier lancement (en reprenant ce qui existait déjà)."""
    a = _lire(ACTIF, None)
    if not a or "id" not in a:
        a = {"id": _identifiant("Mon projet", _ids()), "nom": "Mon projet", "cree": time.time()}
        _ecrire(ACTIF, a)
    return a


def _meta_actif():
    return {**actif(), **_resume_actif(), "modifie": time.time()}


def _ranger_actif():
    """Déplace le projet actif dans son dossier de rangement."""
    meta = _meta_actif()
    cible = RANGEMENT / meta["id"]
    if cible.exists():
        shutil.rmtree(cible)
    cible.mkdir(parents=True)
    for p in _contenu():
        shutil.move(str(p), str(cible / p.name))
    _ecrire(cible / META, meta)


def _sortir(ident):
    """Ramène un projet rangé à la racine et le déclare actif."""
    source = RANGEMENT / ident
    meta = _lire(source / META, {"id": ident, "nom": ident, "cree": time.time()})
    for p in source.iterdir():
        if p.name != META:
            shutil.move(str(p), str(ESPACE / p.name))
    shutil.rmtree(source)
    _ecrire(ACTIF, {k: meta[k] for k in ("id", "nom", "cree") if k in meta})


def liste():
    a = actif()
    projets = [{**a, **_resume_actif(), "actif": True}]
    for ident in sorted(_ids()):
        meta = _lire(RANGEMENT / ident / META, None)
        if meta:
            projets.append({**meta, "actif": False})
    projets.sort(key=lambda p: (not p["actif"], -(p.get("modifie") or p.get("cree") or 0)))
    return projets


def nouveau(nom):
    nom = _nom_propre(nom)
    _ranger_actif()
    ident = _identifiant(nom, _ids())
    _ecrire(ACTIF, {"id": ident, "nom": nom, "cree": time.time()})
    return actif()


def ouvrir(ident):
    if ident == actif()["id"]:
        return actif()
    if ident not in _ids():
        raise ErreurProjet("Ce projet n'existe plus.")
    _ranger_actif()
    _sortir(ident)
    return actif()


def renommer(ident, nom):
    nom = _nom_propre(nom)
    if ident == actif()["id"]:
        _ecrire(ACTIF, {**actif(), "nom": nom})
    elif ident in _ids():
        meta = _lire(RANGEMENT / ident / META, {})
        _ecrire(RANGEMENT / ident / META, {**meta, "nom": nom})
    else:
        raise ErreurProjet("Ce projet n'existe plus.")
    return {"id": ident, "nom": nom}


def supprimer(ident):
    """Supprime un projet rangé. Le projet actif se vide à la place (on repart d'un projet neuf)."""
    if ident == actif()["id"]:
        for p in _contenu():
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        _ecrire(ACTIF, {**actif(), "cree": time.time()})
        return {"vide": True}
    if ident not in _ids():
        raise ErreurProjet("Ce projet n'existe plus.")
    shutil.rmtree(RANGEMENT / ident)
    return {"vide": False}


# ------------------------------------------------------------ un projet dans un fichier .zip
FICHIER_PROJET = "dst-projet.json"     # dans le .zip : le nom du projet et la version du format


def exporter(ident, destination):
    """Écrit le projet (actif ou rangé) dans un fichier .zip qu'on peut envoyer ou ranger ;
    renvoie son nom."""
    if ident == actif()["id"]:
        racine, nom = ESPACE, actif()["nom"]
        contenu = _contenu()
    elif ident in _ids():
        racine = RANGEMENT / ident
        nom = _lire(racine / META, {}).get("nom", ident)
        contenu = [p for p in racine.iterdir() if p.name != META]
    else:
        raise ErreurProjet("Ce projet n'existe plus.")
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(FICHIER_PROJET, json.dumps({"format": 1, "nom": nom}, ensure_ascii=False))
        for base in contenu:
            for f in ([base] if base.is_file() else base.rglob("*")):
                if f.is_file() and not f.name.endswith(".cache.json"):   # caches : jamais exportés
                    z.write(f, f.relative_to(racine))
    return nom


def importer(chemin_zip):
    """Crée un projet à partir d'un .zip exporté par DST, et l'ouvre. L'ancien projet actif est
    rangé, rien n'est perdu."""
    try:
        z = zipfile.ZipFile(chemin_zip)
    except zipfile.BadZipFile:
        raise ErreurProjet("Ce fichier n'est pas un .zip lisible.")
    with z:
        try:
            nom = _nom_propre(json.loads(z.read(FICHIER_PROJET).decode("utf-8")).get("nom"))
        except (KeyError, ValueError):
            raise ErreurProjet("Ce .zip n'a pas été créé par DST (il manque « "
                               f"{FICHIER_PROJET} »).")
        membres = [m for m in z.infolist() if m.filename != FICHIER_PROJET and not m.is_dir()
                   and not m.filename.lower().endswith(".cache.json")]   # caches : jamais lus
        if sum(m.file_size for m in membres) > 2 * prefs.taille_max_octets():
            raise ErreurProjet("Ce projet est trop volumineux pour la taille maximale réglée "
                               "dans les Paramètres.")
        racine = ESPACE.resolve()
        for m in membres:   # on refuse tout ce qui sortirait du dossier ou toucherait aux réglages
            chemin = (ESPACE / m.filename).resolve()
            if racine not in chemin.parents or Path(m.filename).parts[0] in GARDES:
                raise ErreurProjet("Ce .zip contient des fichiers qui n'ont rien à faire dans un "
                                   "projet DST : il n'a pas été importé.")
        _ranger_actif()
        _ecrire(ACTIF, {"id": _identifiant(nom, _ids()), "nom": nom, "cree": time.time()})
        for m in membres:
            cible = ESPACE / m.filename
            cible.parent.mkdir(parents=True, exist_ok=True)
            with z.open(m) as source, open(cible, "wb") as sortie:
                shutil.copyfileobj(source, sortie)
    return actif()
