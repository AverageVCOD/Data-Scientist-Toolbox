"""Désinstaller un outil sans laisser de bibliothèques orphelines.

pip ne retire que le paquet demandé : les bibliothèques qu'il avait fait venir restent. Ici on
calcule le graphe des dépendances des paquets installés et on retire, avec l'outil, tout ce que
lui seul réclamait, en gardant ce dont un autre outil (ou le serveur de DST, ou pip) a besoin.
Le calcul se fait au moment de la désinstallation, donc « Tout désinstaller » vide vraiment tout.

Usage : python moteur/desinstallation.py <paquet pip> --garde nom1,nom2,..."""
import re
import subprocess
import sys
from importlib import metadata as md

try:
    from packaging.requirements import InvalidRequirement, Requirement
except ImportError:     # pas installé : on prend la copie que pip embarque
    from pip._vendor.packaging.requirements import InvalidRequirement, Requirement

TOUJOURS = {"pip", "setuptools", "wheel", "packaging"}
MODELE_SPACY = re.compile(r"^[a-z]{2,3}-core-(news|web)-(sm|md|lg|trf)$")


def canon(nom):
    return re.sub(r"[-_.]+", "-", nom).lower()


def _installes():
    return {canon(d.metadata["Name"]): d for d in md.distributions() if d.metadata["Name"]}


def _dependances(dist, installes):
    """Noms (canoniques) des paquets installés réclamés par `dist` dans cet environnement."""
    sortie = set()
    if MODELE_SPACY.match(canon(dist.metadata["Name"])) and "spacy" in installes:
        sortie.add("spacy")     # les modèles de langue ne déclarent pas toujours cette dépendance
    for ligne in dist.requires or []:
        try:
            req = Requirement(ligne)
        except InvalidRequirement:
            continue
        if req.marker and not req.marker.evaluate({"extra": ""}):
            continue
        if canon(req.name) in installes:
            sortie.add(canon(req.name))
    return sortie


def _fermeture(racines, installes):
    vus, pile = set(), [r for r in racines if r in installes]
    while pile:
        nom = pile.pop()
        if nom in vus:
            continue
        vus.add(nom)
        pile.extend(_dependances(installes[nom], installes) - vus)
    return vus


def a_retirer(cible, garde, installes=None):
    """Liste des paquets à désinstaller avec `cible` : elle-même, ses dépendants protégés par
    personne (ex. les modèles de langue de spaCy) et ce que plus aucun paquet gardé ne réclame."""
    installes = installes or _installes()
    cible, garde = canon(cible), {canon(g) for g in garde} | TOUJOURS
    if cible not in installes:
        return []
    # les paquets qui dépendent de la cible n'ont plus de sens sans elle : ils partent aussi
    dependants = {n for n in garde & set(installes) if cible in _fermeture([n], installes)}
    parties = {cible} | dependants
    candidats = _fermeture(list(parties), installes)
    restent = [n for n in installes if n not in candidats] + [n for n in garde if n in installes
                                                               and n not in parties]
    besoin = _fermeture(restent, installes)
    return sorted(n for n in candidats if n in parties or (n not in besoin and n not in TOUJOURS))


def main(argv):
    cible = argv[0]
    garde = argv[argv.index("--garde") + 1].split(",") if "--garde" in argv else []
    liste = a_retirer(cible, garde)
    if not liste:
        print("Rien à désinstaller.")
        return 0
    print("Désinstallation de : " + ", ".join(liste), flush=True)
    return subprocess.call([sys.executable, "-m", "pip", "uninstall", "-y", *liste])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
