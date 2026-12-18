"""Recherche automatique des réglages avec Optuna, pour la classification (mode simple, H23).

Critère : F1 moyen sur des lignes mises de côté *à l'intérieur de l'entraînement* (validation
croisée à 3 plis ; un seul tirage 80/20 pour le réseau, plus long à entraîner). Le jeu de
validation et le jeu de test ne sont jamais vus par la recherche.

Le premier essai est toujours les réglages usuels de la méthode : la recherche ne peut donc pas
faire moins bien que ce point de départ (à égalité, il est gardé).
"""
import time

import numpy as np

PLIS = 3
ESSAIS_DEFAUT, SECONDES_DEFAUT = 15, 60
ECHANTILLON = 20_000             # au-delà, la recherche se fait sur un échantillon


def budget(spec):
    """(essais, secondes) au plus. Le réseau de neurones, dont chaque essai est long, en fait
    deux fois moins avec deux fois et demie plus de temps."""
    essais = int(spec.get("optuna_essais", ESSAIS_DEFAUT))
    secondes = int(spec.get("optuna_secondes", SECONDES_DEFAUT))
    if spec["kind"] == "mlp":
        return max(4, essais // 2), int(secondes * 2.5)
    return essais, secondes


def proposer(kind, t, n, rg):
    """Réglages essayés pour la méthode (bornes raisonnables, choisies par DST)."""
    if kind == "logreg":
        return {"C": t.suggest_float("C", 1e-3, 1e2, log=True)}
    if kind == "cart":
        return {"max_depth": t.suggest_int("max_depth", 2, 12),
                "min_leaf": t.suggest_int("min_leaf", 1, 30)}
    if kind == "rf":
        return {"n_arbres": t.suggest_int("n_arbres", 50, 300, step=50),
                "max_depth": t.suggest_int("max_depth", 3, 20),
                "min_leaf": t.suggest_int("min_leaf", 1, 10)}
    if kind == "boost":
        return {"n_iter": t.suggest_int("n_iter", 50, 300, step=50),
                "lr": t.suggest_float("lr", 0.02, 0.3, log=True),
                "max_depth": t.suggest_int("max_depth", 2, 8)}
    if kind == "nb":
        return {"lissage": t.suggest_float("lissage", 1e-11, 1e-1, log=True)}
    if kind == "knn":
        return {"k": t.suggest_int("k", 1, max(1, min(50, n // 3)))}
    if kind == "svm":
        p = {"C": t.suggest_float("C", 1e-2, 1e3, log=True)}
        if rg["hp"].get("noyau"):
            p["gamma"] = t.suggest_float("gamma", 1e-4, 1e1, log=True)
        return p
    couches = t.suggest_int("couches", 1, 3)
    return {"hidden": [{"n": t.suggest_int(f"neurones{i}", 8, 64, log=True), "act": "relu"}
                       for i in range(1, couches + 1)],
            "lr": t.suggest_float("lr", 1e-3, 2e-2, log=True),
            "dropout": t.suggest_float("dropout", 0.0, 0.3),
            "l2": t.suggest_float("l2", 1e-6, 1e-2, log=True)}


def depart(kind, rg):
    """Les réglages usuels, écrits comme les essais d'Optuna (premier essai)."""
    h = rg.get("hp", {})
    if kind == "rf":
        return {"n_arbres": 200, "max_depth": 20, "min_leaf": 1}
    if kind == "knn":
        return {"k": h.get("k", 5)}
    if kind == "svm":
        gamma = {"gamma": h.get("gamma") or 0.1} if h.get("noyau") else {}
        return {"C": h.get("C", 1.0), **gamma}
    if kind == "mlp":
        hid = rg["hidden"]
        return {"couches": len(hid), **{f"neurones{i}": c["n"] for i, c in enumerate(hid, 1)},
                "lr": rg["lr"], "dropout": rg["dropout"], "l2": rg["l2"]}
    return {k: h[k] for k in {"logreg": ["C"], "cart": ["max_depth", "min_leaf"],
                              "boost": ["n_iter", "lr", "max_depth"], "nb": ["lissage"]}[kind]}


def chercher(spec, rg, X, y, k, ajuster, appliquer, lisible, log):
    """Lance Optuna ; renvoie (meilleurs réglages, rapport) ou (None, rapport) si rien n'a abouti.

    `ajuster`, `appliquer` et `lisible` viennent de entrainer.py (évite un import circulaire)."""
    import optuna
    from sklearn.metrics import f1_score
    from sklearn.model_selection import StratifiedKFold, train_test_split
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    kind, graine = spec["kind"], spec["seed"]
    essais, secondes = budget(spec)
    echantillon = None
    if len(y) > ECHANTILLON:
        X, _, y, _ = train_test_split(X, y, train_size=ECHANTILLON, stratify=y,
                                      random_state=graine)
        echantillon = ECHANTILLON
    if kind == "mlp":
        coupes = [train_test_split(np.arange(len(y)), test_size=0.2, stratify=y,
                                   random_state=graine)]
        critere = "F1 moyen sur 20 % des lignes d'entraînement mises de côté"
    else:
        comptes = np.bincount(y, minlength=k)
        plis = max(2, min(PLIS, int(comptes[comptes > 0].min())))
        coupes = list(StratifiedKFold(plis, shuffle=True, random_state=graine).split(X, y))
        critere = f"F1 moyen en validation croisée à {plis} plis, dans l'entraînement"

    def objectif(t):
        params = proposer(kind, t, len(y), rg)
        candidat = appliquer(spec, rg, params)
        notes = []
        for a, b in coupes:
            predire = ajuster(spec, candidat, X[a], y[a], X[b], y[b], k, graine)[0]
            notes.append(f1_score(y[b], predire(X[b]).argmax(1), average="macro",
                                  zero_division=0))
        t.set_user_attr("params", params)
        return float(np.mean(notes))

    debut = time.time()

    def suivi(etude, t):
        # Pas d'essai de plus s'il risque de dépasser le temps : sur un gros jeu de données,
        # chaque essai est long et la recherche en fait donc moins.
        faits = len(etude.trials)
        if faits < essais and (time.time() - debut) * (faits + 1) / faits > secondes:
            etude.stop()
        if t.value is not None:
            log(f"   Optuna, essai {t.number + 1}/{essais} : F1 {t.value:.3f} "
                f"(meilleur : {etude.best_value:.3f})")

    etude = optuna.create_study(direction="maximize",
                                sampler=optuna.samplers.TPESampler(seed=graine))
    etude.enqueue_trial(depart(kind, rg))
    etude.optimize(objectif, n_trials=essais, timeout=secondes, callbacks=[suivi],
                   catch=(Exception,))
    finis = [t for t in etude.trials if t.value is not None]
    if not finis:
        return None, {"disponible": True, "echec": True}
    meilleur = etude.best_trial
    rapport = {"disponible": True, "critere": critere, "echantillon": echantillon,
               "budget": {"essais": essais, "secondes": secondes,
                          "demande": [spec.get("optuna_essais"), spec.get("optuna_secondes")]},
               "faits": len(finis),
               "arret": "temps" if len(etude.trials) < essais else "essais",
               "depart": round(finis[0].value, 4), "meilleur": meilleur.number + 1,
               "score": round(meilleur.value, 4),
               "essais": [{"n": t.number + 1, "reglages": lisible(spec, t.user_attrs["params"]),
                           "score": round(t.value, 4)} for t in finis]}
    return meilleur.user_attrs["params"], rapport
