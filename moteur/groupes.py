"""Modèles de classification non supervisée (K-means, CAH) : plusieurs modèles nommés par méthode,
chacun avec son résultat et son historique, comme les modèles de classification et de régression.

Fichiers (dossier `clustering/` de l'espace de travail) : `modeles.json` (la liste), puis
`<id>.json` (dernier résultat), `<id>_groupes.json` (groupe de chaque ligne) et
`<id>_historique.json`. Le premier modèle d'une méthode a pour id le nom de la méthode
(`kmeans`, `cah`) : c'est le fichier que les versions précédentes écrivaient déjà."""
import json
import re
import time

import donnees
import reglages as prefs
from reglages import ErreurImport

lim = prefs.limite

DOSSIER = prefs.ESPACE / "clustering"
KINDS = {"kmeans": "K-means", "cah": "CAH"}
REGISTRE = DOSSIER / "modeles.json"
NOM_MAX = 40


def _lire_registre():
    """[{"id", "kind", "nom"}]. Un résultat d'avant les modèles nommés est repris sous le nom de
    sa méthode."""
    try:
        liste = json.loads(REGISTRE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        liste = []
    connus = {m["id"] for m in liste}
    for kind, nom in KINDS.items():
        if kind not in connus and (DOSSIER / f"{kind}.json").exists() \
                and not (DOSSIER / f"{kind}.supprime").exists():
            liste.append({"id": kind, "kind": kind, "nom": nom})
    return liste


def _ecrire_registre(liste):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    REGISTRE.write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")


def modeles(kind=None):
    return [m for m in _lire_registre() if kind in (None, m["kind"])]


def modele(mid):
    for m in _lire_registre():
        if m["id"] == mid:
            return m
    raise ErreurImport("Ce modèle de groupes n'existe pas (ou plus).")


def _nom_valide(nom, liste, sauf=None):
    nom = " ".join(str(nom or "").split())
    if not nom:
        raise ErreurImport("Donne un nom au modèle.")
    if len(nom) > NOM_MAX:
        raise ErreurImport(f"Le nom du modèle fait au plus {NOM_MAX} caractères.")
    if any(m["nom"].lower() == nom.lower() and m["id"] != sauf for m in liste):
        raise ErreurImport(f"Un modèle s'appelle déjà « {nom} » : choisis un autre nom.")
    return nom


def creer(kind, nom=None):
    if kind not in KINDS:
        raise ErreurImport("Cette méthode de classification non supervisée n'existe pas.")
    liste = _lire_registre()
    if not nom:
        n = 1 + sum(1 for m in liste if m["kind"] == kind)
        nom = KINDS[kind] if n == 1 else f"{KINDS[kind]} {n}"
        while any(m["nom"].lower() == nom.lower() for m in liste):
            n += 1
            nom = f"{KINDS[kind]} {n}"
    nom = _nom_valide(nom, liste)
    n = 1
    while any(m["id"] == f"{kind}{n if n > 1 else ''}" for m in liste):
        n += 1
    mid = f"{kind}{n if n > 1 else ''}"
    liste.append({"id": mid, "kind": kind, "nom": nom})
    (DOSSIER / f"{mid}.supprime").unlink(missing_ok=True)
    _ecrire_registre(liste)
    return {"id": mid, "kind": kind, "nom": nom}


def renommer(mid, nom):
    liste = _lire_registre()
    m = modele(mid)
    m["nom"] = _nom_valide(nom, liste, sauf=mid)
    _ecrire_registre([m if x["id"] == mid else x for x in liste])
    res = lire_fichier(mid)
    if res:
        res["nom"] = m["nom"]
        ecrire_resultat(mid, res)
    return m


def supprimer(mid):
    modele(mid)
    _ecrire_registre([m for m in _lire_registre() if m["id"] != mid])
    for nom in (f"{mid}.json", f"{mid}_groupes.json", f"{mid}_historique.json"):
        (DOSSIER / nom).unlink(missing_ok=True)
    if mid in KINDS:     # un résultat d'avant les noms ne doit pas être repris une seconde fois
        (DOSSIER / f"{mid}.supprime").write_text("", encoding="utf-8")
    return {"vide": True}


def lire_fichier(mid):
    try:
        return json.loads((DOSSIER / f"{mid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def ecrire_resultat(mid, res):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / f"{mid}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")


def noter_historique(mid, res):
    """Ajoute le bilan de ce calcul à l'historique du modèle (chiffres copiés)."""
    suite = historique(mid)["entrees"][::-1]
    suite.append({"t": time.time(), "n_vars": len(res["variables"]), "k": res["k"],
                  "k_manuel": res["k_manuel"], "silhouette": res["silhouette"],
                  "stabilite": res.get("stabilite"), "lien": res.get("lien"),
                  "n": res["n"]["utilisees"], "donnees": res["donnees"]})
    (DOSSIER / f"{mid}_historique.json").write_text(
        json.dumps(suite[-lim('historique_max'):], ensure_ascii=False), encoding="utf-8")


def historique(mid):
    """Calculs successifs du modèle, du plus récent au plus ancien."""
    modele(mid)
    try:
        suite = json.loads((DOSSIER / f"{mid}_historique.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        suite = []
    return {"entrees": list(reversed(suite)), "donnees_actuelles": donnees.signature()}


def _nom_par_defaut(m):
    base = KINDS[m["kind"]]
    return m["nom"] == base or bool(re.fullmatch(re.escape(base) + r" \d+", m["nom"]))


def purger_vides(garder=None):
    """Retire les modèles jamais calculés ni renommés (créés à un clic sur « + Nouveau » resté
    sans suite) : un modèle existe à partir de son premier calcul."""
    for m in _lire_registre():
        if m["id"] != garder and lire_fichier(m["id"]) is None and _nom_par_defaut(m):
            supprimer(m["id"])


def resumes(kind=None, garder=None):
    """Une ligne par modèle (pour les comparer), à partir des résultats enregistrés."""
    import cah
    import clustering
    if garder is not None:      # seule la page d'un modèle le demande : elle sait lequel est ouvert
        purger_vides(garder or None)
    sortie = []
    for m in modeles(kind):
        r = (clustering if m["kind"] == "kmeans" else cah).lire(m["id"])
        base = {"id": m["id"], "kind": m["kind"], "nom": m["nom"]}
        sortie.append(base if not r else {
            **base, "variables": r["variables"], "a_jour": r["a_jour"], "k": r["k"],
            "k_manuel": r["k_manuel"], "silhouette": r["silhouette"],
            "stabilite": r.get("stabilite"), "lien": r.get("lien"), "n": r["n"]})
    return sortie
