"""Étape 3 : entraîne UN modèle (arbre, forêt, boosting, régression logistique, MLP) sur data/final/<langue>.

Entrées : data/final/<langue>/{train,val}.parquet (écrits par preparerData.py) + la fiche (--spec) du modèle.
Sorties : models/<id>/<version>/{spec.json, model.joblib | model.pt + scaler.joblib, metrics.json}
État    : state/train_<id>_<langue>.json (courbes par étape, métriques, journal court)

Choix (DECISIONS.md) : D42 scikit-learn + PyTorch ; D12 Optuna (score au choix, nb d'essais) ;
D47 empilement choisi par l'utilisateur : « cv5 » (validation croisée 5 plis), « direct », « val ».
Fiche (--spec, JSON) : id, name, kind, vars[colonnes], target (« label » ou id d'axe), outputs[noms de classes],
  ups[{id, version}], tp{...}, hidden[{n, act}], hp{epochs, lr, batch, dropout, l2}, opt{on, score, trials},
  stack, seed, version.
"""
import argparse
import json
import math
import sys
import time

import numpy as np
import pandas as pd

import modelutil as mu
from common import ROOT, Stop, log, write_state

SYN = {"human": "humain", "ia": "IA"}      # valeurs de la colonne `label` -> noms de sorties
MAX_EVAL = 20000                           # lignes utilisées pour calculer les courbes (rapide)
DEFAUT_TP = {"cart": {"maxDepth": 6, "minLeaf": 20}, "forest": {"nTrees": 200, "maxDepth": 12, "minLeaf": 5},
             "boost": {"nTrees": 300, "maxDepth": 5, "minLeaf": 20, "lr": 0.1}, "logreg": {"C": 1}}


# ------------------------------------------------------------------ données
def charger(langue, split, spec, cols):
    f = ROOT / "data" / "final" / langue / f"{split}.parquet"
    if not f.exists():
        raise RuntimeError(f"{split}.parquet introuvable : lance d'abord la préparation (page 4).")
    want = ["id", "label"] + mu.cibles_requises(spec) + cols
    df = pd.read_parquet(f, columns=list(dict.fromkeys(want)))
    absent = [c for c in cols if c not in df.columns]
    if absent:
        raise RuntimeError(f"Variables absentes des données : {', '.join(absent[:5])}"
                           f"{'…' if len(absent) > 5 else ''} (relance la préparation avec ces familles).")
    df[cols] = df[cols].astype("float32").replace([np.inf, -np.inf], np.nan).fillna(0)
    return df


def masque(df, spec):
    """(lignes ayant une cible valide, cible entière de ces lignes)."""
    col = df["label"] if spec["target"] == "label" else df[spec["target"]]
    names = col.map(lambda v: SYN.get(v, v) if spec["target"] == "label" else v)
    y = names.map({n: i for i, n in enumerate(spec["outputs"])})
    ok = y.notna().to_numpy()
    return ok, y[ok].astype(int).to_numpy()


def cible(df, spec):
    ok, y = masque(df, spec)
    return df[ok].reset_index(drop=True), y


# ------------------------------------------------------------------ MLP (PyTorch)
def construire_mlp(sizes, acts, drop):
    import torch.nn as nn
    layers = []
    for i in range(len(sizes) - 1):
        layers.append(nn.Linear(sizes[i], sizes[i + 1]))
        if i < len(sizes) - 2:
            layers.append({"relu": nn.ReLU(), "tanh": nn.Tanh(), "sigmoid": nn.Sigmoid(),
                           "gelu": nn.GELU(), "leaky": nn.LeakyReLU(0.01),
                           "linear": nn.Identity()}.get(acts[i], nn.ReLU()))
            if drop:
                layers.append(nn.Dropout(drop))
    return nn.Sequential(*layers)


def metriques_basiques(P, y):
    pred = P.argmax(1)
    acc = float((pred == y).mean()) if len(y) else 0.0
    p = np.clip(P[np.arange(len(y)), y], 1e-9, 1) if len(y) else np.array([1.0])
    return acc, float(-np.log(p).mean())


def sous_echantillon(n, seed=0):
    return np.random.RandomState(seed).choice(n, MAX_EVAL, replace=False) if n > MAX_EVAL else np.arange(n)


LIVE = {"step": None, "lang": None, "trial": None, "t": 0.0}


def publier_live(net_lins, sizes, loss, track, names, ep, epochs, force=False):
    """Instantané des poids RÉELS pendant la boucle PyTorch (relu par l'interface toutes les ~2 s)."""
    if not LIVE["step"] or (not force and time.time() - LIVE["t"] < 1.5):
        return
    LIVE["t"] = time.time()
    try:
        W = [np.round(l.weight.detach().cpu().numpy()[:12, :12].T, 3).tolist() for l in net_lins]
        write_state(LIVE["step"], LIVE["lang"], live={
            "sizes": sizes, "W": W, "loss": loss[-150:], "track": [t[-150:] for t in track], "track_names": names,
            "epoch": ep, "epochs": epochs, "trial": LIVE["trial"]})
    except Exception:
        pass


class Modele:
    """Un modèle entraînable : fit(X, y, Xv, yv, params, cb) puis proba(X)."""

    def __init__(self, spec, n_in):
        self.spec, self.n_in, self.k = spec, n_in, len(spec["outputs"])
        self.pred, self.curves = None, []

    def params(self, over=None):
        kind = self.spec["kind"]
        tp = {**DEFAUT_TP.get(kind, {}), **(self.spec.get("tp") or {}), **(over or {})}
        hp = {"epochs": 12, "lr": 0.003, "batch": 256, "dropout": 0.0, "l2": 0.0,
              **(self.spec.get("hp") or {}), **{k: v for k, v in (over or {}).items() if k in
                                               ("epochs", "lr", "batch", "dropout", "l2")}}
        return tp, hp

    def fit(self, X, y, Xv, yv, over=None, cb=None, courbes=True):
        kind, seed = self.spec["kind"], self.spec.get("seed", 42)
        tp, hp = self.params(over)
        t0 = time.time()
        itr, iva = sous_echantillon(len(y), 1), sous_echantillon(len(yv), 2)
        curves = []

        def pt(step, Ptr, Pva):
            a, l = metriques_basiques(Ptr, y[itr])
            av, lv = metriques_basiques(Pva, yv[iva])
            curves.append({"step": step, "train_acc": a, "val_acc": av, "train_loss": l, "val_loss": lv})
            if cb:
                cb(curves[-1])
        if kind == "cart":
            from sklearn.tree import DecisionTreeClassifier
            for d in (range(1, tp["maxDepth"] + 1) if courbes else [tp["maxDepth"]]):
                t = DecisionTreeClassifier(max_depth=d, min_samples_leaf=tp["minLeaf"], random_state=seed).fit(X, y)
                if courbes:
                    pt(d, self._full(t, X[itr]), self._full(t, Xv[iva]))
            self.pred = t
        elif kind == "forest":
            from sklearn.ensemble import RandomForestClassifier
            f = RandomForestClassifier(n_estimators=tp["nTrees"], max_depth=tp["maxDepth"],
                                       min_samples_leaf=tp["minLeaf"], n_jobs=-1, random_state=seed).fit(X, y)
            if courbes:
                steps = sorted({max(1, round(tp["nTrees"] * i / 12)) for i in range(1, 13)})
                tr = [self._full(t, X[itr]) for t in f.estimators_]
                va = [self._full(t, Xv[iva]) for t in f.estimators_]
                for s in steps:
                    pt(s, np.mean(tr[:s], axis=0), np.mean(va[:s], axis=0))
            self.pred = f
        elif kind == "boost":
            from sklearn.ensemble import HistGradientBoostingClassifier
            b = HistGradientBoostingClassifier(max_iter=tp["nTrees"], max_depth=tp["maxDepth"],
                                               min_samples_leaf=tp["minLeaf"], learning_rate=tp["lr"],
                                               early_stopping=False, random_state=seed).fit(X, y)
            if courbes:
                gap = max(1, tp["nTrees"] // 20)
                for i, (a, v) in enumerate(zip(b.staged_predict_proba(X[itr]), b.staged_predict_proba(Xv[iva])), 1):
                    if i % gap == 0 or i == tp["nTrees"]:
                        pt(i, a, v)
            self.pred = b
        elif kind == "logreg":
            from sklearn.linear_model import LogisticRegression
            from sklearn.pipeline import make_pipeline
            from sklearn.preprocessing import StandardScaler
            m = make_pipeline(StandardScaler(), LogisticRegression(C=tp["C"], max_iter=1000)).fit(X, y)
            if courbes:
                pt(1, m.predict_proba(X[itr]), m.predict_proba(Xv[iva]))
            self.pred = m
        elif kind == "mlp":
            self._fit_mlp(X, y, Xv, yv, hp, cb, curves, itr, iva, pt if courbes else None, seed)
        else:
            raise RuntimeError(f"Type de modèle non pris en charge en v1 : {kind}")
        self.curves, self.seconds = curves, time.time() - t0
        return self

    def _full(self, t, X):
        """Probabilités sur TOUTES les classes (un arbre peut n'en avoir vu qu'une partie)."""
        P = np.zeros((len(X), self.k))
        P[:, t.classes_.astype(int)] = t.predict_proba(X)
        return P

    def _fit_mlp(self, X, y, Xv, yv, hp, cb, curves, itr, iva, pt, seed):
        import torch
        from sklearn.preprocessing import StandardScaler
        torch.manual_seed(seed)
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = dev
        sc = StandardScaler().fit(X)
        Xt, Xvt = torch.from_numpy(sc.transform(X).astype("float32")), torch.from_numpy(sc.transform(Xv).astype("float32"))
        yt = torch.from_numpy(np.array(y)).long()
        hidden = self.spec.get("hidden") or [{"n": 32, "act": "relu"}]
        sizes = [self.n_in] + [h["n"] for h in hidden] + [self.k]
        acts = [h.get("act", "relu") for h in hidden]
        net = construire_mlp(sizes, acts, hp["dropout"]).to(dev)
        opt = torch.optim.Adam(net.parameters(), lr=hp["lr"], weight_decay=hp["l2"])
        lossf = torch.nn.CrossEntropyLoss()
        bs = int(hp["batch"])

        def proba(Z):
            net.eval()
            with torch.no_grad():
                return torch.softmax(net(Z.to(dev)), 1).cpu().numpy()
        lins = [m for m in net if isinstance(m, torch.nn.Linear)]
        rs = np.random.RandomState(seed)
        total = int(hp["epochs"]) * math.ceil(len(Xt) / bs)
        rec, nb = max(1, total // 600), 0
        pick = []                       # 6 poids suivis (D51) : un par couche d'abord, puis au hasard
        for q in range(6):
            li = q % len(lins)
            j, i = rs.randint(lins[li].out_features), rs.randint(lins[li].in_features)
            pick.append((li, j, i))
        self.train_viz = {"loss": [], "names": [
            f"w couche {li + 1} n{j + 1} ← {'e' if li == 0 else 'n'}{i + 1}" for li, j, i in pick],
            "track": [[] for _ in pick]}
        for ep in range(1, int(hp["epochs"]) + 1):
            if Stop.flag:
                raise KeyboardInterrupt
            net.train()
            perm = torch.randperm(len(Xt))
            for i in range(0, len(perm), bs):
                idx = perm[i:i + bs]
                opt.zero_grad()
                loss = lossf(net(Xt[idx].to(dev)), yt[idx].to(dev))
                loss.backward()
                opt.step()
                nb += 1
                if nb % rec == 0 or nb == 1:
                    self.train_viz["loss"].append([nb, round(float(loss), 5)])
                    for t, (li, j, i2) in enumerate(pick):
                        self.train_viz["track"][t].append([nb, round(float(lins[li].weight[j, i2]), 5)])
                publier_live(lins, sizes, self.train_viz["loss"], self.train_viz["track"],
                             self.train_viz["names"], ep, int(hp["epochs"]))
            publier_live(lins, sizes, self.train_viz["loss"], self.train_viz["track"],
                         self.train_viz["names"], ep, int(hp["epochs"]), force=True)
            if pt:
                pt(ep, proba(Xt[itr]), proba(Xvt[iva]))
        self.pred = mu.Predicteur("mlp", net, sc, dev)
        self.mlp = {"sizes": sizes, "acts": acts}

    def proba(self, X):
        return self.pred.proba(X) if self.spec["kind"] == "mlp" else self._full(self.pred, X) \
            if self.spec["kind"] in ("cart", "forest") else self.pred.predict_proba(X)

    def sauver(self, d):
        import joblib
        d.mkdir(parents=True, exist_ok=True)
        if self.spec["kind"] == "mlp":
            import torch
            torch.save({"state": self.pred.obj.cpu().state_dict(), **self.mlp}, d / "model.pt")
            joblib.dump(self.pred.scaler, d / "scaler.joblib")
        else:
            joblib.dump(self.pred, d / "model.joblib")


# ------------------------------------------------------------------ visualisation (D51 : données réelles)
def noms_entrees(spec):
    noms = list(spec["vars"])
    for u in spec.get("ups", []):
        us = mu.lire_spec(mu.chemin(u["id"], u.get("version", "base")))
        noms += [f"{us.get('name', u['id'])} : {o}" for o in us["outputs"]]
    return noms


def exporter_viz(m, spec, Xva, yva):
    """Ce que l'interface dessine : poids réels (MLP), arbre réel (CART), importances (autres)."""
    kind, noms = spec["kind"], noms_entrees(spec)
    viz = {"kind": kind, "noms": noms}
    if kind == "mlp":
        import torch
        net = m.pred.obj.cpu()
        lins = [x for x in net if isinstance(x, torch.nn.Linear)]
        viz["W"] = [np.round(l.weight.detach().numpy()[:12, :12].T, 3).tolist() for l in lins]   # [entrée][sortie]
        viz["loss"], viz["track"], viz["track_names"] = m.train_viz["loss"], m.train_viz["track"], m.train_viz["names"]
    elif kind == "cart":
        t = m.pred.tree_
        nodes, file = {}, [(0, "0_0", 0, 0)]
        while file:
            nid, key, d, i = file.pop(0)
            v = t.value[nid][0]
            full = np.zeros(len(spec["outputs"]))
            full[m.pred.classes_.astype(int)] = v / max(v.sum(), 1e-9)
            leaf = t.children_left[nid] == -1
            nodes[key] = {"v": noms[t.feature[nid]] if not leaf else None,
                          "t": round(float(t.threshold[nid]), 3) if not leaf else None,
                          "dist": np.round(full, 3).tolist(), "leaf": bool(leaf), "n": int(t.n_node_samples[nid])}
            if not leaf and d < 3:
                file.append((int(t.children_left[nid]), f"{d + 1}_{2 * i}", d + 1, 2 * i))
                file.append((int(t.children_right[nid]), f"{d + 1}_{2 * i + 1}", d + 1, 2 * i + 1))
        viz["tree"], viz["depth"] = nodes, int(m.pred.get_depth())
    else:
        imp = None
        try:
            if kind == "logreg":
                co = m.pred[-1].coef_
                imp = np.abs(co).mean(0) * np.where(co.mean(0) >= 0, 1, -1)
            elif kind == "forest":
                imp = m.pred.feature_importances_
            else:
                from sklearn.inspection import permutation_importance
                sub = sous_echantillon(len(yva), 3)[:2000]
                imp = permutation_importance(m.pred, Xva[sub], yva[sub], n_repeats=1, random_state=0,
                                             n_jobs=-1).importances_mean
        except Exception as e:
            log(f"Importances indisponibles : {e}")
        if imp is not None:
            top = np.argsort(-np.abs(imp))[:12]
            viz["importance"] = [[noms[i], round(float(imp[i]), 5)] for i in top]
        viz["n_arbres"] = int((spec.get("tp") or {}).get("nTrees", 0)) if kind != "logreg" else 0
    return viz


# ------------------------------------------------------------------ Optuna
def optimiser(spec, X, y, Xv, yv, etat, a):
    import optuna
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
    o = spec["opt"]
    kind = spec["kind"]
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    def score(P):
        pred = P.argmax(1)
        if o.get("score") == "f1":
            return f1_score(yv, pred, average="macro")
        if o.get("score") == "auc":
            try:
                return roc_auc_score(yv, P[:, 1]) if P.shape[1] == 2 else \
                    roc_auc_score(yv, P, multi_class="ovr", labels=list(range(P.shape[1])))
            except ValueError:
                return accuracy_score(yv, pred)
        return accuracy_score(yv, pred)

    def propose(t):
        if kind == "cart":
            return {"maxDepth": t.suggest_int("maxDepth", 2, 20), "minLeaf": t.suggest_int("minLeaf", 1, 100)}
        if kind == "forest":
            return {"nTrees": t.suggest_int("nTrees", 50, 400), "maxDepth": t.suggest_int("maxDepth", 4, 30),
                    "minLeaf": t.suggest_int("minLeaf", 1, 50)}
        if kind == "boost":
            return {"nTrees": t.suggest_int("nTrees", 50, 500), "maxDepth": t.suggest_int("maxDepth", 2, 8),
                    "minLeaf": t.suggest_int("minLeaf", 5, 100), "lr": t.suggest_float("lr", 0.01, 0.3, log=True)}
        if kind == "logreg":
            return {"C": t.suggest_float("C", 1e-3, 100, log=True)}
        return {"lr": t.suggest_float("lr", 1e-4, 1e-2, log=True), "dropout": t.suggest_float("dropout", 0, 0.5),
                "l2": t.suggest_float("l2", 1e-8, 1e-2, log=True)}

    def obj(t):
        if Stop.flag:
            raise KeyboardInterrupt
        p = propose(t)
        LIVE["trial"] = t.number + 1
        m = Modele(spec, X.shape[1]).fit(X, y, Xv, yv, p, courbes=False)
        s = score(m.proba(Xv))
        etat["trials"].append({"n": t.number + 1, "score": round(s, 4), "params": p})
        etat["best"] = max(etat["trials"], key=lambda r: r["score"])
        write_state(etat["step"], a.langue, trials=etat["trials"], best=etat["best"], phase="optuna",
                    pct=round((t.number + 1) / o["trials"] * 40, 1))
        return s
    st = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=spec.get("seed", 42)))
    st.optimize(obj, n_trials=int(o["trials"]))
    return st.best_params


# ------------------------------------------------------------------ empilement (D47)
def entrees_empilees(spec, dtr, dva, dte, ytr, mode, a, etat):
    """Retourne (Xtr, ytr, Xva, yva_ou_None, Xte) avec les sorties des amonts selon la méthode choisie."""
    ups = spec.get("ups", [])
    cols = spec["vars"]
    base = lambda d: d[cols].to_numpy(dtype="float32") if cols else np.zeros((len(d), 0), "float32")
    if not ups:
        return base(dtr), base(dva), base(dte)
    sur_va = {u["id"]: mu.predire(mu.chemin(u["id"], u.get("version", "base")), dva) for u in ups}
    sur_te = {u["id"]: mu.predire(mu.chemin(u["id"], u.get("version", "base")), dte) for u in ups}
    sur_tr = {}
    for u in ups:
        d = mu.chemin(u["id"], u.get("version", "base"))
        if mode == "cv5":
            sur_tr[u["id"]] = oof(d, dtr, a, etat)
        else:                                    # « direct » ; « val » est traité plus haut
            sur_tr[u["id"]] = mu.predire(d, dtr)
    mk = lambda d, s: np.concatenate([base(d)] + [s[u["id"]] for u in ups], axis=1)
    return mk(dtr, sur_tr), mk(dva, sur_va), mk(dte, sur_te)


def oof(dossier, df, a, etat, plis=5):
    """Prédictions « hors pli » d'un modèle amont : réentraîné 5 fois, chacune sur 4/5 des textes."""
    from sklearn.model_selection import StratifiedKFold
    spec = mu.lire_spec(dossier)
    ok, y = masque(df, spec)
    X = mu.entrees(spec, df)
    out = mu.predire(dossier, df).astype("float32")     # lignes sans cible : prédiction directe
    Xo = X[ok]
    log(f"Validation croisée de l'amont « {spec['name']} » ({plis} plis)…")
    P = np.zeros((len(y), len(spec["outputs"])), "float32")
    for k, (i, j) in enumerate(StratifiedKFold(plis, shuffle=True, random_state=1).split(Xo, y), 1):
        m = Modele(spec, Xo.shape[1]).fit(Xo[i], y[i], Xo[j], y[j], courbes=False)
        P[j] = m.proba(Xo[j])
        write_state(etat["step"], a.langue, phase=f"validation croisée {k}/{plis}")
    out[ok] = P
    return out


# ------------------------------------------------------------------ programme
def finaliser_metriques(m, Xv, yv, spec):
    from sklearn.metrics import confusion_matrix, f1_score, roc_auc_score
    P = m.proba(Xv)
    pred = P.argmax(1)
    k = len(spec["outputs"])
    try:
        auc = roc_auc_score(yv, P[:, 1]) if k == 2 else roc_auc_score(yv, P, multi_class="ovr", labels=list(range(k)))
    except ValueError:
        auc = None
    cm = confusion_matrix(yv, pred, labels=list(range(k)))
    return {"acc": float((pred == yv).mean()), "f1": float(f1_score(yv, pred, average="macro")), "auc": auc,
            "confusion": cm.tolist(), "outputs": spec["outputs"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--langue", default="fr")
    a = ap.parse_args()
    spec = json.loads(a.spec)
    spec.setdefault("ups", [])
    spec.setdefault("stack", "cv5")
    version = spec.get("version", "base")
    step = f"train_{spec['id']}"
    Stop.install()
    etat = {"step": step, "trials": [], "best": None}
    LIVE.update(step=step, lang=a.langue, trial=None)
    write_state(step, a.langue, status="running", phase="chargement", pct=0, error=None, curves=[], trials=[],
                metrics=None, kind=spec["kind"], name=spec.get("name"), version=version)
    try:
        cols = mu.colonnes_requises({**spec, "ups": spec["ups"]}) if spec["ups"] else list(spec["vars"])
        dtr, ytr = cible(charger(a.langue, "train", spec, cols), spec)
        dva, yva = cible(charger(a.langue, "val", spec, cols), spec)
        dte = charger(a.langue, "test", spec, cols)
        if len(ytr) < 50 or len(yva) < 10:
            raise RuntimeError(f"Trop peu de textes étiquetés pour « {spec['target']} » "
                               f"(entraînement : {len(ytr)}, validation : {len(yva)}).")
        log(f"{len(ytr):,} textes d'entraînement, {len(yva):,} de validation, {len(spec['vars'])} variables.")
        if spec["ups"] and spec["stack"] == "val":    # D47 : le final apprend sur le jeu de validation
            Xva_all, _, Xte = entrees_empilees(spec, dva, dva, dte, yva, "direct", a, etat)
            from sklearn.model_selection import train_test_split
            i, j = train_test_split(np.arange(len(yva)), test_size=0.2, stratify=yva, random_state=1)
            Xtr, ytr_, Xva, yva_ = Xva_all[i], yva[i], Xva_all[j], yva[j]
            ytr, yva = ytr_, yva_
        else:
            Xtr, Xva, Xte = entrees_empilees(spec, dtr, dva, dte, ytr, spec["stack"], a, etat)
        # Optuna : cherche les meilleurs réglages (sur la validation) puis réentraîne avec
        if (spec.get("opt") or {}).get("on"):
            log(f"Optuna : {spec['opt']['trials']} essais, score « {spec['opt'].get('score', 'accuracy')} ».")
            best = optimiser(spec, Xtr, ytr, Xva, yva, etat, a)
            spec["tp_final"] = best
            log(f"Meilleurs réglages : {best}")
        else:
            best = None
        write_state(step, a.langue, phase="entrainement", pct=45 if best else 5)

        def cb(pt):
            c = (read_curves(step, a.langue) + [pt])
            write_state(step, a.langue, curves=c, phase="entrainement")
        m = Modele(spec, Xtr.shape[1]).fit(Xtr, ytr, Xva, yva, best, cb)
        mets = finaliser_metriques(m, Xva, yva, spec)
        mets.update(seconds=round(m.seconds, 1), n_train=int(len(ytr)), n_val=int(len(yva)), n_in=int(Xtr.shape[1]),
                    curves=m.curves, best_params=best, trials=etat["trials"],
                    device=getattr(m, "device", "cpu"), stack=spec["stack"] if spec["ups"] else None)
        d = mu.chemin(spec["id"], version)
        m.sauver(d)
        (d / "spec.json").write_text(json.dumps({**spec, "tp": {**(spec.get("tp") or {}), **(best or {})}},
                                                ensure_ascii=False), encoding="utf-8")
        viz = exporter_viz(m, {**spec, "tp": {**DEFAUT_TP.get(spec["kind"], {}), **(spec.get("tp") or {}),
                                              **(best or {})}}, Xva, yva)
        viz.update(curves=m.curves, trials=etat["trials"], best_params=best,
                   metrics={k: mets.get(k) for k in ("acc", "f1", "auc", "seconds", "n_train", "n_val", "n_in",
                                                     "device", "confusion", "outputs", "stack")})
        (d / "viz.json").write_text(json.dumps(viz, ensure_ascii=False), encoding="utf-8")
        (d / "metrics.json").write_text(json.dumps(mets, ensure_ascii=False), encoding="utf-8")
        write_state(step, a.langue, status="done", phase="fini", pct=100, metrics=mets, curves=m.curves, live=None)
        log(f"Terminé ✓ précision de validation : {mets['acc'] * 100:.1f} %")
    except KeyboardInterrupt:
        write_state(step, a.langue, status="stopped", live=None)
        log("Arrêté.")
    except Exception as e:
        log(f"ERREUR : {e}")
        write_state(step, a.langue, status="error", error=str(e), live=None)
        sys.exit(1)


def read_curves(step, langue):
    try:
        return json.loads((ROOT / "state" / f"{step}_{langue}.json").read_text()).get("curves", [])
    except Exception:
        return []


if __name__ == "__main__":
    main()
