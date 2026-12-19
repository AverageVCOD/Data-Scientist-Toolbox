"""Mise à jour de DST : lien vers GitHub, et mise à jour en un clic si git est installé."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPOT = "https://github.com/AverageVCOD/Data-Scientist-Toolbox"
WINGET_GIT = "Git.Git"
CODE_REDEMARRAGE = 42     # lancer.bat relance DST quand il le voit sortir avec ce code
CODE_REMISE_A_NEUF = 43   # lancer.bat supprime .venv, le recrée avec l'essentiel, puis relance DST

_cache = {"t": 0.0, "v": None}


def _git(*args, delai=60):
    """Lance git dans le dossier de DST ; renvoie (réussi, texte)."""
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                           timeout=delai, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def etat(force=False):
    """Ce que l'application sait de sa mise à jour (gardé 20 s : l'écran se rafraîchit souvent)."""
    if not force and time.time() - _cache["t"] < 20 and _cache["v"] is not None:
        return _cache["v"]
    git = shutil.which("git") is not None
    depot = git and (ROOT / ".git").exists()
    version = ""
    if depot:
        ok, sortie = _git("log", "-1", "--format=%h · %cd", "--date=format:%d/%m/%Y")
        version = sortie if ok else ""
    v = {"git": git, "depot": depot, "version": version, "lien": DEPOT,
         "zip": DEPOT + "/archive/refs/heads/main.zip",
         "winget": sys.platform == "win32" and shutil.which("winget") is not None,
         "lanceur": bool(os.environ.get("DST_LANCEUR"))}
    _cache.update(t=time.time(), v=v)
    return v


def oublier():
    _cache["v"] = None


def verifier():
    """Combien de nouveautés sont disponibles sur GitHub (nécessite internet)."""
    if not etat()["depot"]:
        return {"n": None, "texte": "Ce dossier n'est pas relié à GitHub."}
    ok, sortie = _git("fetch", "--quiet", "origin", "main", delai=90)
    if not ok:
        return {"n": None, "texte": "Impossible de joindre GitHub : vérifie ta connexion "
                                    "internet puis réessaie."}
    ok, sortie = _git("rev-list", "--count", "HEAD..origin/main")
    n = int(sortie) if ok and sortie.isdigit() else None
    return {"n": n, "texte": "DST est à jour." if n == 0 else
            f"{n} nouveauté(s) disponible(s)." if n else "Le dossier n'a pas pu être comparé."}


def commande_maj():
    return ["git", "pull", "--ff-only", "origin", "main"]


def commandes_relier():
    """Relie un dossier téléchargé en ZIP au dépôt, puis le met à jour. Les projets
    (dossier `espace`) ne sont pas touchés : ils sont ignorés par git."""
    return [("le dépôt", ["git", "init"]),
            ("l'adresse de GitHub", ["git", "remote", "add", "origin", DEPOT + ".git"]),
            ("les nouveautés", ["git", "fetch", "origin", "main"]),
            ("DST", ["git", "checkout", "-f", "-B", "main", "origin/main"])]


def nouveautes():
    """La section « Changelog depuis le dernier commit » du README du dossier (ce qui a changé dans
    la version installée), en lignes de texte ; liste vide si elle n'existe pas."""
    try:
        lignes = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"lignes": []}
    debut = next((i for i, ligne in enumerate(lignes)
                  if ligne.startswith("## Changelog")), None)
    if debut is None:
        return {"lignes": []}
    section = []
    for ligne in lignes[debut + 1:]:
        if ligne.startswith("## "):
            break
        if ligne.strip():
            section.append(ligne.strip())
    return {"lignes": section}
