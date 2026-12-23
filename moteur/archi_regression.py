"""Architectures de régression : des modèles de régression assemblés en étages.

Les modèles du premier étage apprennent à partir des données. Un modèle d'un étage suivant reçoit en
plus les prédictions des modèles qu'on lui relie. Pour que ces prédictions ne soient jamais faites
sur des lignes déjà vues par le modèle qui les produit, chaque modèle prédit les lignes
d'entraînement « hors-plis » (validation croisée en 5 plis) ; sur le jeu de test, il utilise sa
version ajustée sur tout l'entraînement. Le jeu de test n'est lu qu'une fois, pour les scores.
"""
import hashlib
import json
import time

import numpy as np

import donnees
import modeles
import regression
import reglages as prefs
from reglages import ErreurImport

lim = prefs.limite



def _ids(a):
    return [m for e in a["etages"] for m in e["modeles"]]


def _etage_de(a, mid):
    return next((i for i, e in enumerate(a["etages"]) if mid in e["modeles"]), -1)


def _ups(a, mid):
    k = _etage_de(a, mid)
    return sorted(u for u in a["liens"].get(mid, []) if 0 <= _etage_de(a, u) < k)


def verifier(a):
    """Contrôles : [{niveau: ok|warn|bad, texte}]."""
    out = []

    def ajoute(niveau, texte):
        out.append({"niveau": niveau, "texte": texte})
    inscrits = {m["id"]: m for m in regression.modeles()}
    ids = _ids(a)
    if not a.get("cible"):
        ajoute("bad", "Choisis la variable à prédire (la cible).")
    if not a.get("variables"):
        ajoute("bad", "Choisis au moins une variable pour prédire la cible.")
    if not ids:
        ajoute("bad", "L'architecture est vide : ajoute des modèles dans ses étages.")
        return out
    for i, e in enumerate(a["etages"], 1):
        if not e["modeles"]:
            ajoute("bad", f"L'étage {i} est vide : ajoute-lui un modèle ou supprime-le.")
    for m in ids:
        if m not in inscrits:
            ajoute("bad", f"Le modèle « {m} » n'existe plus : retire-le de l'architecture.")
    boucle = False
    for m in ids:
        for u in a["liens"].get(m, []):
            if _etage_de(a, u) < 0:
                ajoute("bad", "Un modèle reçoit les sorties d'un modèle absent de l'architecture.")
            elif _etage_de(a, u) >= _etage_de(a, m):
                boucle = True
                ajoute("bad", "Un modèle doit être dans un étage avant celui qu'il alimente.")
    if ids and not boucle and any(a["liens"].get(m) for m in ids):
        ajoute("ok", "Chaque lien part d'un modèle situé dans un étage antérieur.")
    dernier = a["etages"][-1]["modeles"] if a["etages"] else []
    if len(a["etages"]) > 1 and len(dernier) == 1:
        ajoute("ok", "Un seul modèle dans le dernier étage : c'est le modèle final.")
    elif len(a["etages"]) > 1 and len(dernier) > 1:
        ajoute("warn", "Le dernier étage contient plusieurs modèles : il n'y a pas de modèle final "
                       "unique pour juger l'ensemble.")
    if len(a["etages"]) == 1:
        ajoute("warn", "Un seul étage : c'est une simple comparaison de modèles, sans empilement.")
    for m in ids:
        k = _etage_de(a, m)
        if k > 0 and not _ups(a, m):
            ajoute("warn", f"« {inscrits.get(m, {}).get('nom', m)} » ne reçoit les prédictions "
                           "d'aucun modèle des étages précédents : il travaille seul.")
    if not any(o["niveau"] == "bad" for o in out):
        ajoute("ok", "L'architecture est prête à être entraînée.")
    return out


def _signature(a):
    inscrits = {m["id"]: m["kind"] for m in regression.modeles()}
    fiche = {"moteur": regression.MOTEUR, "data": donnees.signature(), "cible": a.get("cible"),
             "vars": sorted(a.get("variables") or []), "etages": a["etages"], "liens": a["liens"],
             "kinds": inscrits, "reglages": {m: _reglages(m) for m in inscrits},
             "test": regression.part_test(), "graine": prefs.graine()}
    return hashlib.sha1(json.dumps(fiche, sort_keys=True, ensure_ascii=False)
                        .encode("utf-8")).hexdigest()[:12]


def _fichier(aid):
    return regression.DOSSIER / f"archi_{aid}.json"


def lire(aid):
    try:
        return json.loads(_fichier(aid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def etat(a):
    """Contrôles, statut du dernier entraînement et résultats."""
    contr = verifier(a)
    res = lire(a["id"])
    sig = _signature(a)
    if res and res.get("sig") == sig:
        statut = "a_jour"
    else:
        statut = "obsolete" if res else "jamais"
    return {"controles": contr, "bloque": any(c["niveau"] == "bad" for c in contr),
            "statut": statut, "resultat": res if statut == "a_jour" else None}


def _reglages(mid):
    """Réglages choisis à la création (ou au dernier calcul) du modèle `mid` : son coefficient de
    régularisation s'il l'a fixé à la main, les réglages de son réseau. Vide si le modèle n'a pas
    encore de résultat : l'architecture utilise alors les réglages automatiques."""
    res = regression.lire(mid) or {}
    rg = {}
    if res.get("alpha_manuel") and res.get("alpha"):
        rg["alpha"] = res["alpha"]
    if res.get("reseau"):
        rg["reseau"] = res["reseau"]["reglages"]
    return rg


def _ajuster(kind, Xtr, ytr, rg=None):
    """Ajuste un modèle de régression avec ses réglages ; renvoie un objet avec `predict`."""
    rg = rg or {}
    from sklearn.linear_model import Lasso, LinearRegression, Ridge
    if kind == "lineaire":
        return LinearRegression().fit(Xtr, ytr)
    if kind == "ridge":
        alpha, _, _ = regression._choisir_ridge(Xtr, ytr, rg.get("alpha"))
        return Ridge(alpha=alpha).fit(Xtr, ytr)
    if kind == "lasso":
        alpha, _, _ = regression._choisir_lasso(Xtr, ytr, rg.get("alpha"))
        return Lasso(alpha=alpha, max_iter=20000).fit(Xtr, ytr)
    import reseau_regression
    reseau = rg.get("reseau") or reseau_regression.recommande(len(ytr))
    return reseau_regression.ajuster(Xtr, ytr, reseau, prefs.graine())[0]


def _oof(kind, X, y, tr, rg):
    """Prédictions hors-plis des lignes d'entraînement."""
    from sklearn.model_selection import KFold
    sortie = np.zeros(len(tr))
    for t, v in KFold(lim('plis'), shuffle=True, random_state=prefs.graine()).split(tr):
        sortie[v] = _ajuster(kind, X[tr[t]], y[tr[t]], rg).predict(X[tr[v]])
    return sortie


def entrainer(a):
    """Entraîne l'architecture étage par étage et enregistre le résultat."""
    contr = verifier(a)
    mauvais = [c["texte"] for c in contr if c["niveau"] == "bad"]
    if mauvais:
        raise ErreurImport(mauvais[0])
    debut = time.time()
    inscrits = {m["id"]: m for m in regression.modeles()}
    D = regression._preparer(a["cible"], a["variables"])
    X, y, parts = D["X"], D["y"], D["parts"]
    tr, te = parts["train"], parts["test"]
    sorties = {}     # id -> (prédictions hors-plis du train, prédictions du test)
    lignes = []
    base = regression._metriques(y[te], np.full(len(te), float(y[tr].mean())))
    for i, e in enumerate(a["etages"]):
        for mid in e["modeles"]:
            ups = _ups(a, mid)
            Xm = X
            if ups:
                extra = np.zeros((len(y), len(ups)))
                for j, u in enumerate(ups):
                    extra[tr, j], extra[te, j] = sorties[u]
                Xm = np.hstack([X, extra])
            kind = inscrits[mid]["kind"]
            rg = _reglages(mid)
            modele = _ajuster(kind, Xm[tr], y[tr], rg)
            pred_te = modele.predict(Xm[te])
            if any(mid in _ups(a, o) for o in _ids(a)):
                sorties[mid] = (_oof(kind, Xm, y, tr, rg), pred_te)
            lignes.append({"id": mid, "nom": inscrits[mid]["nom"], "kind": kind, "etage": i + 1,
                           "ups": ups, "reglages": "ceux du modèle" if rg else "automatiques",
                           "train": regression._metriques(y[tr], modele.predict(Xm[tr])),
                           "test": regression._metriques(y[te], pred_te)})
    dernier = a["etages"][-1]["modeles"]
    final = lignes[-1]["id"] if len(a["etages"]) > 1 and len(dernier) == 1 else None
    avis = []
    if final:
        fin = next(x for x in lignes if x["id"] == final)
        autres = [x for x in lignes if x["id"] != final]
        meilleur = min(autres, key=lambda x: x["test"]["rmse"])
        gain = 100 * (meilleur["test"]["rmse"] - fin["test"]["rmse"]) / meilleur["test"]["rmse"]
        if abs(gain) < 1:
            avis.append("L'écart est trop petit pour dire que l'empilement apporte quelque chose.")
        elif gain > 0:
            avis.append(f"L'empilement semble aider : l'erreur (RMSE) baisse de {gain:.1f} % par "
                        f"rapport à « {meilleur['nom']} », le meilleur modèle seul.")
        else:
            avis.append("L'empilement ne fait pas mieux que le meilleur modèle seul : il est donc "
                        "inutile ici.")
    res = {"sig": _signature(a), "id": a["id"], "cible": a["cible"], "variables": a["variables"],
           "n": {"train": int(len(tr)), "test": int(len(te)), "utilisees": int(len(y)),
                 "incompletes": D["vides"][1], "cible_vides": D["vides"][0]},
           "reference": base, "modeles": lignes, "final": final, "avis": avis,
           "duree": round(time.time() - debut, 1)}
    regression.DOSSIER.mkdir(parents=True, exist_ok=True)
    _fichier(a["id"]).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return {**etat(a), "a_jour": True}


def utilise(mid):
    """Le modèle fait-il partie d'une architecture de régression ?"""
    return any(mid in e["modeles"] for a in modeles.liste_architectures()
               if a.get("tache") == "regression" for e in a["etages"])


def retirer_modele(mid):
    """Retire un modèle de régression supprimé de toutes les architectures de régression."""
    for a in modeles.liste_architectures():
        if a.get("tache") != "regression":
            continue
        etages = [{**e, "modeles": [m for m in e["modeles"] if m != mid]} for e in a["etages"]]
        liens = {k: [u for u in v if u != mid] for k, v in a["liens"].items() if k != mid}
        if etages != a["etages"] or liens != a["liens"]:
            modeles.sauver_architecture({**a, "etages": etages, "liens": liens})
