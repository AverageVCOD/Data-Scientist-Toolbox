"""Modèles et architectures de classification (partie légère : pas de PyTorch ici).

Principes repris de Veria (CONTEXTE §8) :
- un modèle est une définition réutilisable ; une architecture référence des modèles ;
- les liens (qui alimente qui) appartiennent à l'architecture ;
- chaque version entraînée est identifiée par une signature : elle n'est réutilisée que si la
  définition, le jeu de données et les dépendances sont identiques ;
- si quelque chose change, seuls les résultats concernés deviennent obsolètes.
Tout est enregistré dans espace/.
"""
import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path

import donnees
import reglages as prefs

lim = prefs.limite

ESPACE = prefs.ESPACE
MODELES = ESPACE / "modeles"
ARCHIS = ESPACE / "architectures"
ENTRAINEMENTS = ESPACE / "entrainements"
ETAT = ESPACE / "etat.json"
LIVE = ESPACE / "live.json"
PLAN = ESPACE / "plan.json"

MOTEUR = 2                      # à incrémenter si l'entraînement change (invalide les résultats)
ACTIVATIONS = {"relu": "ReLU", "tanh": "tanh", "sigmoid": "sigmoïde", "gelu": "GELU",
               "leaky": "Leaky ReLU", "linear": "linéaire"}


class ErreurModele(Exception):
    """Erreur dont le message est destiné à l'utilisateur."""


# ------------------------------------------------------------------ stockage
def _lire(chemin, defaut=None):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(chemin, donnees_):
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(donnees_, ensure_ascii=False, indent=1), encoding="utf-8")
    # Sous Windows, remplacer un fichier que la page est en train de lire échoue (PermissionError) :
    # on réessaie quelques instants au lieu d'interrompre l'entraînement.
    for essai in range(40):
        try:
            tmp.replace(chemin)
            return
        except PermissionError:
            if essai == 39:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


def _identifiant(nom, existants):
    base = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    mots = re.findall(r"[A-Za-z0-9]+", base)
    ident = (mots[0].lower() + "".join(m.capitalize() for m in mots[1:])) if mots else "modele"
    if not ident[0].isalpha():
        ident = "m" + ident
    ident = ident[:50].ljust(2, "x")
    final, n = ident, 2
    while final in existants:
        final, n = f"{ident}{n}", n + 1
    return final


def _tous(dossier):
    fiches = []
    for p in sorted(Path(dossier).glob("*.json")) if Path(dossier).exists() else []:
        f = _lire(p)
        if f and "id" in f:
            fiches.append(f)
    return sorted(fiches, key=lambda f: f.get("cree", 0))


# --------------------------------------------------------- colonnes utilisables
def colonnes():
    """Colonnes du jeu de données avec leur rôle possible (cible, variable) et la raison."""
    e = donnees.etat()
    if e.get("vide"):
        return None
    res = []
    for c in donnees.colonnes_actives():
        t = prefs.famille(c)
        cible = t == "catégorielle" or (t == "numérique" and c["uniques"] <= 20)
        raison_cible = "" if cible else {
            "numérique": "trop de valeurs différentes : c'est une régression, pas une "
                        "classification",
            "date": "une date ne peut pas être une classe", "texte": "du texte libre",
            "identifiant": "un identifiant"}.get(t, "")
        var = t in ("numérique", "catégorielle", "date")
        raison_var = "" if var else {
            "texte": "le texte libre n'est pas encore pris en charge par DST",
            "identifiant": "un identifiant est ignoré par les modèles"}.get(t, "")
        if t == "texte" and c.get("indice"):
            raison_var = c["indice"]       # ex. des nombres suivis d'une unité : à convertir
        res.append({"nom": c["nom"], "type": c["type"], "uniques": c["uniques"],
                    "na_pct": c["na_pct"],
                    "cible_ok": cible, "raison_cible": raison_cible,
                    "var_ok": var, "raison_var": raison_var})
    return res


# ------------------------------------------------------------------- modèles
# Méthodes de classification : nom affiché et réglages (id, libellé, défaut, mini, maxi, entier).
# Le MLP a ses propres réglages (couches, passages...). 0 = « sans limite » pour les profondeurs.
KINDS = {
    "mlp": {"nom": "MLP"},
    "logreg": {"nom": "Régression logistique", "hp": [
        ("C", "Souplesse C (petit = modèle plus simple)", 1.0, 0.0001, 10000, False),
        ("max_iter", "Itérations maximum", 1000, 50, 100000, True)]},
    "cart": {"nom": "CART (arbre de décision)", "hp": [
        ("max_depth", "Profondeur maximale (0 = sans limite)", 5, 0, 50, True),
        ("min_leaf", "Lignes minimum par feuille", 5, 1, 1000, True)]},
    "rf": {"nom": "Forêt aléatoire", "hp": [
        ("n_arbres", "Nombre d'arbres", 200, 10, 2000, True),
        ("max_depth", "Profondeur maximale (0 = sans limite)", 0, 0, 50, True),
        ("min_leaf", "Lignes minimum par feuille", 1, 1, 1000, True)]},
    "boost": {"nom": "Boosting", "hp": [
        ("n_iter", "Nombre d'étapes", 200, 10, 2000, True),
        ("lr", "Vitesse d'apprentissage", 0.1, 0.001, 1, False),
        ("max_depth", "Profondeur maximale des arbres (0 = sans limite)", 3, 0, 50, True)]},
    "nb": {"nom": "Naive Bayes", "hp": [
        ("lissage", "Lissage (variance minimale)", 1e-9, 1e-12, 1, False)]},
    "knn": {"nom": "KNN (plus proches voisins)", "hp": [
        ("k", "Nombre de voisins", 5, 1, 200, True)]},
    "svm": {"nom": "SVM", "hp": [
        ("noyau", "Frontière (0 = droite, 1 = courbe)", 0, 0, 1, True),
        ("C", "Souplesse C (petit = modèle plus simple)", 1.0, 0.0001, 10000, False),
        ("gamma", "Portée gamma, frontière courbe seulement (0 = automatique)", 0, 0, 100,
         False)]},
}


def methodes():
    """Méthodes disponibles et leurs réglages, pour construire les formulaires."""
    return {k: {"nom": v["nom"], "hp": [
        {"id": h[0], "libelle": h[1], "defaut": h[2], "min": h[3], "max": h[4], "entier": h[5]}
        for h in v.get("hp", [])]} for k, v in KINDS.items()}


def _defaut(kind="mlp"):
    cfg = prefs.lire_config()
    base = {"nom": KINDS[kind]["nom"], "kind": kind, "cible": None, "vars": [], "auto": True,
            "optuna": cfg["optuna"], "optuna_essais": cfg["optuna_essais"],
            "optuna_secondes": cfg["optuna_secondes"]}
    if kind == "mlp":
        return {**base, "hidden": [{"n": 16, "act": "relu"}, {"n": 8, "act": "relu"}],
                "hp": {"epochs": 100, "lr": 0.003, "batch": 32, "dropout": 0.0, "l2": 0.0001}}
    return {**base, "hp": {h[0]: h[2] for h in KINDS[kind]["hp"]}}


def _nombre(valeur, nom, mini, maxi, entier=False):
    try:
        x = float(valeur)
    except (TypeError, ValueError):
        raise ErreurModele(f"« {nom} » doit être un nombre.")
    if not mini <= x <= maxi:
        raise ErreurModele(f"« {nom} » doit être compris entre {mini:g} et {maxi:g}.")
    return int(x) if entier else x


def _normaliser(corps, base):
    spec = json.loads(json.dumps(base))
    nom = str(corps.get("nom", spec["nom"])).strip()
    if not nom or len(nom) > 60:
        raise ErreurModele("Le nom du modèle doit contenir de 1 à 60 caractères.")
    spec["nom"] = nom
    if "cible" in corps:
        spec["cible"] = corps["cible"] or None
    if "vars" in corps:
        if not isinstance(corps["vars"], list):
            raise ErreurModele("La liste des variables est invalide.")
        spec["vars"] = [str(v) for v in dict.fromkeys(corps["vars"])]
    if "auto" in corps:
        spec["auto"] = bool(corps["auto"])
    if "optuna" in corps:
        spec["optuna"] = bool(corps["optuna"])
    for cle, bas, haut in (("optuna_essais", 2, 100), ("optuna_secondes", 5, 3600)):
        if cle in corps:
            try:
                valeur = int(corps[cle])
            except (TypeError, ValueError):
                raise ErreurModele("Le budget de la recherche doit être un nombre entier.")
            if not bas <= valeur <= haut:
                raise ErreurModele(f"« {cle} » doit être compris entre {bas} et {haut}.")
            spec[cle] = valeur
    if "hidden" in corps and spec["kind"] == "mlp":
        couches = corps["hidden"]
        if not isinstance(couches, list) or not 1 <= len(couches) <= 6:
            raise ErreurModele("Le réseau doit avoir de 1 à 6 couches cachées.")
        spec["hidden"] = []
        for i, c in enumerate(couches, 1):
            act = c.get("act", "relu")
            if act not in ACTIVATIONS:
                raise ErreurModele(f"Fonction d'activation inconnue pour la couche {i}.")
            spec["hidden"].append({"n": _nombre(c.get("n"), f"Neurones de la couche {i}", 1, 256,
                                                True), "act": act})
    if "hp" in corps and spec["kind"] != "mlp":
        h = corps["hp"]
        spec["hp"] = {k: _nombre(h.get(k, spec["hp"][k]), lib, mini, maxi, ent)
                      for k, lib, _, mini, maxi, ent in KINDS[spec["kind"]]["hp"]}
    elif "hp" in corps:
        h = corps["hp"]
        spec["hp"] = {
            "epochs": _nombre(h.get("epochs", spec["hp"]["epochs"]), "Passages (époques)", 1,
                              1000, True),
            "lr": _nombre(h.get("lr", spec["hp"]["lr"]), "Vitesse d'apprentissage", 1e-5, 1),
            "batch": _nombre(h.get("batch", spec["hp"]["batch"]), "Taille des paquets", 1, 4096,
                             True),
            "dropout": _nombre(h.get("dropout", spec["hp"]["dropout"]), "Dropout", 0, 0.9),
            "l2": _nombre(h.get("l2", spec["hp"]["l2"]), "Régularisation L2", 0, 1)}
    return spec


def problemes(spec):
    """Ce qui empêche d'entraîner ce modèle (liste vide = prêt). Sert à griser le bouton (S13)."""
    cols = colonnes()
    if cols is None:
        return ["Importe d'abord un jeu de données (menu Données → Import)."]
    par_nom, res = {c["nom"]: c for c in cols}, []
    cible = spec.get("cible")
    if not cible:
        res.append("Choisis la variable à prédire (la cible).")
    elif cible not in par_nom:
        res.append(f"La cible « {cible} » n'existe plus dans le jeu de données.")
    elif not par_nom[cible]["cible_ok"]:
        res.append(f"« {cible} » ne peut pas être une cible de classification "
                   f"({par_nom[cible]['raison_cible']}).")
    if not spec.get("vars"):
        res.append("Coche au moins une variable que le modèle peut utiliser.")
    for v in spec.get("vars", []):
        if v not in par_nom:
            res.append(f"La variable « {v} » n'existe plus dans le jeu de données.")
        elif v == cible:
            res.append(f"« {v} » est la cible : elle ne peut pas aussi servir de variable.")
        elif not par_nom[v]["var_ok"]:
            res.append(f"« {v} » ne peut pas servir de variable ({par_nom[v]['raison_var']}).")
    return res


def liste_modeles():
    return _tous(MODELES)


def purger_vides(garder=None):
    """Retire les modèles jamais réglés, jamais calculés, jamais renommés et absents des
    architectures : un modèle existe à partir de son premier réglage ou calcul, pas d'un clic sur
    « + Nouveau » laissé sans suite."""
    derniere = _lire(ETAT, {"derniere": {}})["derniere"]
    en_archi = {m for a in liste_architectures() for e in a["etages"] for m in e["modeles"]}
    for m in liste_modeles():
        base = KINDS[m["kind"]]["nom"]
        defaut = m["nom"] == base or re.fullmatch(re.escape(base) + r" \d+", m["nom"])
        calcule = any(c.startswith(f"{m['id']}@") for c in derniere)
        if m["id"] != garder and not m.get("cible") and not m.get("vars") and defaut \
                and not calcule and m["id"] not in en_archi:
            supprimer_modele(m["id"])


def modele(mid):
    spec = _lire(MODELES / f"{mid}.json")
    if not spec:
        raise ErreurModele("Ce modèle n'existe pas.")
    return spec


def sauver_modele(corps):
    mid = corps.get("id")
    if mid:
        base = modele(mid)
    else:
        kind = corps.get("kind", "mlp")
        if kind not in KINDS:
            raise ErreurModele("Cette méthode n'existe pas.")
        base = {**_defaut(kind), "cree": time.time()}
        n = sum(m["kind"] == kind for m in liste_modeles()) + 1
        corps = {**corps, "nom": corps.get("nom") or f"{KINDS[kind]['nom']} {n}"}
    spec = _normaliser(corps, base)
    if not mid:
        spec["id"] = _identifiant(spec["nom"], {m["id"] for m in liste_modeles()})
    else:
        spec["id"] = mid
    _ecrire(MODELES / f"{spec['id']}.json", spec)
    return spec


def supprimer_modele(mid):
    modele(mid)
    etat = _lire(ETAT, {"derniere": {}})
    for table in ("derniere", "historique"):
        for cle in [c for c in etat.get(table, {}) if c.startswith(f"{mid}@")]:
            del etat[table][cle]
    _ecrire(ETAT, etat)
    (MODELES / f"{mid}.json").unlink(missing_ok=True)
    for a in liste_architectures():
        if a.get("tache") == "regression":
            continue     # ses modèles viennent du registre de régression
        etages = [{**e, "modeles": [m for m in e["modeles"] if m != mid]} for e in a["etages"]]
        liens = {k: [u for u in v if u != mid] for k, v in a["liens"].items() if k != mid}
        if etages != a["etages"] or liens != a["liens"]:
            _ecrire(ARCHIS / f"{a['id']}.json", {**a, "etages": etages, "liens": liens})
    return {"ok": True}


# -------------------------------------------------------------- architectures
def liste_architectures():
    return _tous(ARCHIS)


def architecture(aid):
    a = _lire(ARCHIS / f"{aid}.json")
    if not a:
        raise ErreurModele("Cette architecture n'existe pas.")
    return a


def sauver_architecture(corps):
    aid = corps.get("id")
    anciennes = {a["id"] for a in liste_architectures()}
    if aid and aid not in anciennes:
        raise ErreurModele("Cette architecture n'existe pas.")
    nom = str(corps.get("nom", "")).strip()
    if not nom or len(nom) > 60:
        raise ErreurModele("Le nom de l'architecture doit contenir de 1 à 60 caractères.")
    etages = []
    for i, e in enumerate(corps.get("etages") or [], 1):
        etages.append({"nom": str(e.get("nom") or f"Étage {i}")[:40],
                       "modeles": [str(m) for m in dict.fromkeys(e.get("modeles") or [])]})
    liens = {str(k): [str(u) for u in dict.fromkeys(v)]
             for k, v in (corps.get("liens") or {}).items()
             if v}
    ancienne = _lire(ARCHIS / f"{aid}.json") or {}
    tache = corps.get("tache") or ancienne.get("tache") or "classification"
    if tache not in ("classification", "regression"):
        raise ErreurModele("Ce type d'architecture n'existe pas (encore).")
    a = {"id": aid or _identifiant(nom, anciennes), "nom": nom, "etages": etages, "liens": liens,
         "cree": ancienne.get("cree") or time.time(), "tache": tache}
    if tache == "regression":
        a["cible"] = corps.get("cible", ancienne.get("cible")) or None
        a["variables"] = [str(v) for v in dict.fromkeys(
            corps.get("variables", ancienne.get("variables")) or [])]
    _ecrire(ARCHIS / f"{a['id']}.json", a)
    return a


def supprimer_architecture(aid):
    architecture(aid)
    (ARCHIS / f"{aid}.json").unlink(missing_ok=True)
    return {"ok": True}


def _etage_de(a, mid):
    for i, e in enumerate(a["etages"]):
        if mid in e["modeles"]:
            return i
    return -1


def _ups(a, mid):
    """Modèles qui alimentent `mid` dans cette architecture (dans l'ordre des identifiants)."""
    if not a:
        return []
    k = _etage_de(a, mid)
    return sorted(u for u in a["liens"].get(mid, []) if 0 <= _etage_de(a, u) < k)


# ----------------------------------------------------------------- signatures
def _signature(spec, ups_sigs):
    auto = f"auto+optuna{spec.get('optuna_essais')}-{spec.get('optuna_secondes')}" \
        if spec.get("optuna", True) else "auto"
    reglage = auto if spec["auto"] else {"hidden": spec.get("hidden"), **spec["hp"]}
    fiche = {"data": donnees.signature(), "kind": spec["kind"], "cible": spec["cible"],
             "vars": sorted(spec["vars"]), "reglage": reglage,
             "decoupage": prefs.lire_decoupage(), "moteur": MOTEUR, "ups": ups_sigs}
    return hashlib.sha1(json.dumps(fiche, sort_keys=True, ensure_ascii=False)
                        .encode("utf-8")).hexdigest()[:12]


def signatures(a, ids):
    """Signature de chaque modèle de `ids` dans le contexte de l'architecture `a` (ou seul)."""
    memo = {}

    def calc(mid, pile=()):
        if mid in memo:
            return memo[mid]
        if mid in pile:
            raise ErreurModele("Les liens de l'architecture forment une boucle.")
        spec = modele(mid)
        memo[mid] = _signature(spec, [calc(u, pile + (mid,)) for u in _ups(a, mid)])
        return memo[mid]
    return {m: calc(m) for m in ids}


def _cle(mid, a):
    return f"{mid}@{a['id'] if a else '-'}"


def dossier(sig):
    return ENTRAINEMENTS / sig


def lire_resultat(sig):
    return _lire(dossier(sig) / "resultat.json")


def lire_viz(sig):
    return _lire(dossier(sig) / "viz.json")




def noter_cle(cle, sig, bilan=None):
    """Retient le dernier entraînement du modèle ; s'il y a un bilan (entraînement neuf), l'ajoute à
    l'historique. Les chiffres sont copiés : ils restent lisibles si les calculs sont effacés."""
    etat = _lire(ETAT, {"derniere": {}})
    etat["derniere"][cle] = sig
    if bilan:
        suite = etat.setdefault("historique", {}).setdefault(cle, [])
        suite.append({"t": time.time(), "sig": sig, **bilan})
        etat["historique"][cle] = suite[-lim('historique_max'):]
    _ecrire(ETAT, etat)


def historique(mid, a=None):
    """Entraînements successifs du modèle, du plus récent au plus ancien."""
    modele(mid)
    suite = _lire(ETAT, {}).get("historique", {}).get(_cle(mid, a), [])
    return {"entrees": list(reversed(suite)), "donnees_actuelles": donnees.signature()}


def statut(mid, a, sigs):
    """jamais | a_jour | obsolete, pour ce modèle dans ce contexte."""
    if lire_resultat(sigs[mid]):
        return "a_jour"
    derniere = _lire(ETAT, {"derniere": {}})["derniere"].get(_cle(mid, a))
    return "obsolete" if derniere and derniere != sigs[mid] else "jamais"


def _resume(res):
    if not res:
        return None
    return {"decoupage": res.get("decoupage", "tvt"), "val_accuracy": res["val"]["accuracy"],
            "test_accuracy": res["test"]["accuracy"],
            "baseline": res["baseline"], "duree": res.get("duree"),
            "n_classes": len(res["classes"])}


def etat_modeles(a=None):
    """Tous les modèles de la bibliothèque, avec leur statut dans le contexte donné."""
    specs, res = liste_modeles(), []
    for s in specs:
        try:
            sig = signatures(a, [s["id"]])[s["id"]]
            st = statut(s["id"], a, {s["id"]: sig})
            r = _resume(lire_resultat(sig))
        except ErreurModele:
            st, r = "jamais", None
        res.append({**s, "statut": st, "resume": r, "problemes": problemes(s)})
    return res


# ---------------------------------------------------------------- vérifications
def verifier(a):
    """Contrôles d'une architecture : [{niveau: ok|warn|bad, texte}]."""
    out = []

    def ajoute(niveau, texte):
        out.append({"niveau": niveau, "texte": texte})
    ids = [m for e in a["etages"] for m in e["modeles"]]
    if not ids:
        ajoute("bad", "L'architecture est vide : ajoute des modèles dans ses étages.")
        return out
    biblio = {m["id"]: m for m in liste_modeles()}
    for i, e in enumerate(a["etages"], 1):
        if not e["modeles"]:
            ajoute("bad", f"L'étage {i} est vide : ajoute-lui un modèle ou supprime-le.")
    absents = [m for m in ids if m not in biblio]
    for m in absents:
        ajoute("bad", f"Le modèle « {m} » n'existe plus dans la bibliothèque.")
    presents = [m for m in ids if m in biblio]
    cibles = {biblio[m]["cible"] for m in presents}
    if len(cibles) > 1:
        ajoute("bad", "Tous les modèles d'une architecture doivent prédire la même cible "
                      f"(ici : {', '.join(sorted(str(c) for c in cibles))}).")
    boucle = False
    for m in presents:
        k = _etage_de(a, m)
        for u in a["liens"].get(m, []):
            if u not in biblio or _etage_de(a, u) < 0:
                ajoute("bad", f"« {biblio[m]['nom']} » reçoit les sorties d'un modèle absent de "
                              "l'architecture.")
            elif _etage_de(a, u) >= k:
                boucle = True
                ajoute("bad", f"« {biblio[u]['nom']} » doit être dans un étage avant "
                              f"« {biblio[m]['nom']} » pour l'alimenter.")
    if presents and not boucle and any(a["liens"].get(m) for m in presents):
        ajoute("ok", "Chaque lien part d'un modèle situé dans un étage antérieur.")
    dernier = a["etages"][-1]["modeles"] if a["etages"] else []
    if len(a["etages"]) > 1 and len(dernier) == 1:
        ajoute("ok", "Un seul modèle dans le dernier étage : c'est le modèle final.")
    elif len(a["etages"]) > 1 and len(dernier) > 1:
        ajoute("warn", "Le dernier étage contient plusieurs modèles : il n'y a pas de modèle final "
                       "unique pour juger l'ensemble.")
    for m in presents:
        k = _etage_de(a, m)
        if k > 0 and not _ups(a, m):
            ajoute("warn", f"« {biblio[m]['nom']} » ne reçoit les sorties d'aucun modèle des "
                           "étages précédents : il travaille seul.")
        if k < len(a["etages"]) - 1 and not any(m in _ups(a, o) for o in presents):
            ajoute("warn", f"Les sorties de « {biblio[m]['nom']} » ne servent à aucun modèle des "
                           "étages suivants.")
    for m in presents:
        for p in problemes(biblio[m]):
            ajoute("bad", f"« {biblio[m]['nom']} » : {p}")
    if not any(o["niveau"] == "bad" for o in out):
        ajoute("ok", "L'architecture est prête à être entraînée.")
    return out


def etat_architecture(a):
    ids = [m for e in a["etages"] for m in e["modeles"] if m in {x["id"] for x in liste_modeles()}]
    contr = verifier(a)
    try:
        sigs = signatures(a, ids)
    except ErreurModele:
        sigs = {}
    modeles_ = []
    for e in a["etages"]:
        for m in e["modeles"]:
            if m in sigs:
                spec = modele(m)
                modeles_.append({"id": m, "nom": spec["nom"], "statut": statut(m, a, sigs),
                                 "sig": sigs[m], "resume": _resume(lire_resultat(sigs[m])),
                                 "ups": _ups(a, m)})
    a_faire = [m["id"] for m in modeles_ if m["statut"] != "a_jour"]
    return {"controles": contr, "modeles": modeles_, "a_faire": a_faire,
            "bloque": any(c["niveau"] == "bad" for c in contr)}


# ------------------------------------------------------------ plan d'entraînement
def plan(mid=None, a=None):
    """Écrit le plan lu par entrainer.py : modèles à entraîner, dans l'ordre des dépendances."""
    if a:
        ordre = [m for e in a["etages"] for m in e["modeles"]]
        if not ordre:
            raise ErreurModele("L'architecture est vide.")
        if any(c["niveau"] == "bad" for c in verifier(a)):
            raise ErreurModele("L'architecture a des erreurs : corrige-les d'abord (voir "
                               "« Vérification »).")
    else:
        ordre = [mid]
    sigs = signatures(a, ordre)
    utiles = {u for m in ordre for u in _ups(a, m)}
    elements = []
    for m in ordre:
        spec = modele(m)
        p = problemes(spec)
        if p:
            raise ErreurModele(f"« {spec['nom']} » n'est pas prêt : {p[0]}")
        elements.append({"id": m, "spec": spec, "sig": sigs[m], "besoin_oof": m in utiles,
                         "ups": [{"id": u, "sig": sigs[u]} for u in _ups(a, m)],
                         "cle": _cle(m, a)})
    contenu = {"moteur": MOTEUR, "cible": elements[0]["spec"]["cible"],
               "decoupage": prefs.lire_decoupage(),
               "modeles": elements}
    _ecrire(PLAN, contenu)
    nom = a["nom"] if a else modele(ordre[0])["nom"]
    return PLAN, nom


def resultat(mid, a=None):
    """Résultat complet (+ visualisation) du modèle `mid` dans ce contexte, ou None."""
    sig = signatures(a, [mid])[mid]
    res = lire_resultat(sig)
    if not res:
        return None
    # deux modèles aux réglages identiques partagent le même calcul : on rend à chacun son nom
    propre = next((s for s in liste_modeles() if s["id"] == mid), {})
    return {**res, "id": mid, "nom": propre.get("nom", res["nom"]),
            "viz": lire_viz(sig), "statut": "a_jour"}


def live():
    return _lire(LIVE)


def effacer_live():
    LIVE.unlink(missing_ok=True)
