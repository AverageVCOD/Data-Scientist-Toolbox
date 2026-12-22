"""« Télécharger et ouvrir dans RStudio » : DST écrit le projet R (ou le script et ses données)
dans un dossier de l'espace de travail, puis demande à Windows de l'ouvrir. Tout reste sur ton
ordinateur. Hors de Windows, ou sans RStudio, on propose seulement d'ouvrir le dossier."""
import os
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

import exploitation
import reglages as prefs
from reglages import ErreurImport


def _dossier_sortie():
    return prefs.ESPACE / "exports_r"


def _dossier_date():
    """Un dossier neuf à chaque export : un script que tu as modifié n'est jamais remplacé."""
    nom = time.strftime("%Y-%m-%d_%Hh%Mm%S")
    base = _dossier_sortie()
    cible, n = base / nom, 2
    while cible.exists():
        cible, n = base / f"{nom}_{n}", n + 1
    cible.mkdir(parents=True)
    return cible


def _candidats_rstudio():
    """Emplacements habituels de RStudio sous Windows (installation pour tous ou pour soi)."""
    racines = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    chemins = []
    for r in filter(None, racines):
        base = Path(r)
        chemins += [base / "RStudio" / "rstudio.exe", base / "RStudio" / "bin" / "rstudio.exe",
                    base / "Programs" / "RStudio" / "rstudio.exe"]
    return chemins


def trouver_rstudio():
    """Le chemin de RStudio s'il est installé, sinon None."""
    for c in _candidats_rstudio():
        if c.is_file():
            return str(c)
    return shutil.which("rstudio")


def options():
    """Ce que le menu du bouton peut proposer ici."""
    return {"rstudio": bool(trouver_rstudio()), "windows": hasattr(os, "startfile"),
            "dossier": str(_dossier_sortie())}


def _ecrire():
    """Écrit le contenu à ouvrir ; renvoie (dossier, fichier principal à ouvrir)."""
    etat = exploitation.lire()
    tmp = Path(tempfile.mkdtemp(prefix="dst_r_"))
    try:
        chemin, nom, _ = exploitation.telecharger(tmp)
        base = _dossier_date()
        if etat["mode"] == "projet":
            with zipfile.ZipFile(chemin) as z:
                racine = z.namelist()[0].split("/")[0]
                cible = base / racine
                z.extractall(base)
            projets = sorted(cible.glob("*.Rproj"))
            return cible, (projets[0] if projets else cible)
        cible = base / Path(nom).stem
        (cible / "data").mkdir(parents=True)
        shutil.copyfile(chemin, cible / nom)
        try:
            donnees, nom_donnees = exploitation.donnees_jointes(tmp)
            shutil.copyfile(donnees, cible / "data" / nom_donnees)
        except ErreurImport:
            pass            # pas de jeu chargé : le script est quand même écrit
        return cible, cible / nom
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def ouvrir(avec):
    """Écrit puis ouvre. `avec` : « rstudio » ou « dossier ». Renvoie un message en français."""
    if avec not in ("rstudio", "dossier"):
        raise ErreurImport("Choix inconnu.")
    dossier, principal = _ecrire()
    if avec == "rstudio":
        exe = trouver_rstudio()
        if not exe:
            raise ErreurImport("RStudio n'a pas été trouvé sur cet ordinateur. Les fichiers sont "
                               f"prêts dans « {dossier} » : ouvre-les avec ton éditeur.")
        subprocess.Popen([exe, str(principal)], cwd=str(dossier),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return f"Ouverture dans RStudio… Les fichiers sont dans « {dossier} »."
    if not hasattr(os, "startfile"):
        raise ErreurImport(f"Les fichiers sont prêts dans « {dossier} » (ouverture automatique "
                           "disponible seulement sous Windows).")
    os.startfile(str(dossier))          # noqa: S606 (Windows seulement)
    return f"Dossier ouvert : « {dossier} »."
