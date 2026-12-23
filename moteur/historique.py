"""Annuler / Rétablir les modifications des données (Import et Vérification), jointure comprise.

Avant chaque modification, DST garde une copie des fichiers du projet qu'elle peut changer (les
réglages, les types, les noms, les opérations ; et les données elles-mêmes quand on ajoute un
fichier). « Annuler » remet la copie, « Rétablir » refait. L'historique suit le projet ; il est
vidé quand on importe un nouveau jeu."""
import json
import shutil

from reglages import DOSSIER, ErreurImport

FICHIERS = ("projet.json", "resume.json", "pipeline.json", "operations.json")
PROFONDEUR = 30
CHEMINS = {       # modification (chemin de l'API) -> nom affiché sur le bouton
    "/api/projet/colonne": "le type ou le nom d'une variable",
    "/api/projet/ordre": "l'ordre des modalités",
    "/api/projet/reglages": "les réglages de lecture",
    "/api/projet/ajout/appliquer": "l'ajout d'un fichier",
    "/api/verification/operation": "la dernière modification",
    "/api/verification/retirer": "le retrait d'une étape",
    "/api/verification/actif": "l'activation du jeu modifié",
}
AJOUT = "/api/projet/ajout/appliquer"


def _racine(sens):
    return DOSSIER / "historique" / sens


def _pile(sens):
    """Les copies gardées, de la plus ancienne à la plus récente."""
    base = _racine(sens)
    return sorted((p for p in base.iterdir() if p.name.isdigit()), key=lambda p: int(p.name)) \
        if base.exists() else []


def _sources():
    return sorted(DOSSIER.glob("source.*"))


def photo(avec_source=False):
    """L'état actuel des fichiers modifiables, en mémoire (les données restent sur le disque)."""
    contenu = {n: (DOSSIER / n).read_bytes() for n in FICHIERS if (DOSSIER / n).exists()}
    sources = {p.name: p.read_bytes() for p in _sources()} if avec_source else {}
    return {"fichiers": contenu, "sources": sources}


def _empiler(sens, cliche, chemin):
    pile = _pile(sens)
    cible = _racine(sens) / str(int(pile[-1].name) + 1 if pile else 1)
    cible.mkdir(parents=True)
    for nom, octets in {**cliche["fichiers"], **cliche["sources"]}.items():
        (cible / nom).write_bytes(octets)
    (cible / "etape.json").write_text(json.dumps(
        {"chemin": chemin, "fichiers": list(cliche["fichiers"]),
         "sources": list(cliche["sources"])}), encoding="utf-8")
    for ancien in _pile(sens)[:-PROFONDEUR]:
        shutil.rmtree(ancien, ignore_errors=True)


def noter(cliche, chemin):
    """Après une modification réussie : garde l'état d'avant, si quelque chose a changé."""
    if not (DOSSIER / "projet.json").exists() or not cliche["fichiers"]:
        return
    if chemin != AJOUT and photo()["fichiers"] == cliche["fichiers"]:
        return
    _empiler("annuler", cliche, chemin)
    shutil.rmtree(_racine("retablir"), ignore_errors=True)


def _etape(dossier):
    return json.loads((dossier / "etape.json").read_text(encoding="utf-8"))


def etat():
    """Ce que les boutons peuvent proposer."""
    res = {}
    for sens in ("annuler", "retablir"):
        pile = _pile(sens)
        res[sens] = CHEMINS.get(_etape(pile[-1])["chemin"], "la dernière modification") \
            if pile else None
    res["jointure"] = any(_etape(p)["chemin"] == AJOUT for p in _pile("annuler"))
    return res


def _remettre(dossier):
    etape = _etape(dossier)
    for nom in FICHIERS:
        if nom in etape["fichiers"]:
            shutil.copyfile(dossier / nom, DOSSIER / nom)
        else:
            (DOSSIER / nom).unlink(missing_ok=True)
    if etape["sources"]:
        for p in _sources():
            p.unlink()
        for nom in etape["sources"]:
            shutil.copyfile(dossier / nom, DOSSIER / nom)


def deplacer(sens):
    """Annule (`sens` = « annuler ») ou rétablit la dernière modification."""
    if sens not in ("annuler", "retablir"):
        raise ErreurImport("Choix inconnu.")
    pile = _pile(sens)
    if not pile:
        raise ErreurImport("Il n'y a rien à " + ("annuler." if sens == "annuler" else "rétablir."))
    dernier = pile[-1]
    etape = _etape(dernier)
    _empiler("retablir" if sens == "annuler" else "annuler",
             photo(bool(etape["sources"])), etape["chemin"])
    _remettre(dernier)
    shutil.rmtree(dernier, ignore_errors=True)
    return etat()


def annuler_jointure():
    """Revient à l'état d'avant le dernier ajout de fichier (les étapes faites depuis sont
    annulées aussi, et restent rétablissables une à une)."""
    if not etat()["jointure"]:
        raise ErreurImport("Il n'y a pas d'ajout de fichier à annuler.")
    while True:
        chemin = _etape(_pile("annuler")[-1])["chemin"]
        deplacer("annuler")
        if chemin == AJOUT:
            return etat()
