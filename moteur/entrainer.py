"""Entraînement de modèles de classification (lancé en sous-processus par le serveur).

Usage : python moteur/entrainer.py espace/plan.json

Tout ce qui est affiché est réel (S10) : poids, activations, courbes et métriques viennent du
réseau entraîné. Le jeu de test n'est lu qu'une fois, à la fin, pour rapporter le score final.
"""
import importlib.util
import json
import math
import sys
import time
import warnings
from pathlib import Path

import numpy as np

import donnees
import reglages as prefs
from reglages import ErreurImport
import modeles as M
import recherche
from modeles import KINDS

lim = prefs.limite

warnings.filterwarnings("ignore")
MAX_AFFICHES = 16           # neurones dessinés par couche
N_EXEMPLES = 20             # lignes de validation dont on montre les activations


def log(texte):
    print(texte, flush=True)


def pct(x):
    return f"{100 * x:.1f}".replace(".", ",") + " %"


def fr3(x):
    return f"{x:.3f}".replace(".", ",")


def etiquette(v):
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    return str(v).strip()


# ------------------------------------------------------------------ prétraitement
class Prepro:
    """Prétraitements automatiques, visibles et non destructifs (DECISIONS T25).

    Appris sur l'entraînement seulement : rien du test ni de la validation n'y entre."""

    def __init__(self, variables, types):
        self.variables, self.types = variables, types
        self.params, self.noms, self.infos = {}, [], []

    @staticmethod
    def _cat(serie):
        if serie.dtype.kind in "fiu":
            return serie.map(lambda x: None if x != x else etiquette(x)).astype(object)
        return serie.astype("string").str.strip().astype(object).where(serie.notna(), None)

    @staticmethod
    def _dates(serie):
        return [serie.dt.year, serie.dt.month, serie.dt.dayofweek]

    def fit(self, df):
        self.params, self.noms, self.infos = {}, [], []
        for v in self.variables:
            t = self.types[v]
            if t == "catégorielle":
                s = self._cat(df[v])
                comptes = s.value_counts()
                gardees = list(comptes.index[:lim('max_modalites')])
                autre = len(comptes) > lim('max_modalites')
                self.params[v] = {"cats": gardees, "autre": autre}
                cols = [f"{v} = {c}" for c in gardees] + ([f"{v} = autre"] if autre else [])
                self.noms += cols
                txt = f"Qualitative à {len(comptes)} modalité(s) : une colonne 0/1 par valeur " \
                      f"({len(cols)} variable(s))."
                if autre:
                    txt += " Les moins fréquentes sont regroupées dans « autre »."
            else:
                series = self._dates(df[v]) if t == "date" else [df[v].astype(float)]
                stats = []
                for s in series:
                    sd = float(s.std(ddof=0))
                    stats.append((float(s.mean()), sd if sd > 1e-12 else 1.0))
                self.params[v] = {"stats": stats}
                if t == "date":
                    self.noms += [f"{v} (année)", f"{v} (mois)", f"{v} (jour de la semaine)"]
                    txt = "Date transformée en année, mois et jour de la semaine (3 colonnes), " \
                          "puis centrée et réduite."
                else:
                    self.noms.append(v)
                    txt = "Nombre, centré et réduit (moyenne 0, écart-type 1)."
            self.infos.append({"col": v, "type": t, "traitement": txt})
        return self

    def transform(self, df):
        blocs = []
        for v in self.variables:
            p, t = self.params[v], self.types[v]
            if t == "catégorielle":
                s = self._cat(df[v]).to_numpy(dtype=object)
                cols = [(s == c) for c in p["cats"]]
                if p["autre"]:
                    cols.append(~np.isin(s, p["cats"]))
                blocs.append(np.stack(cols, 1).astype("float32") if cols
                             else np.zeros((len(df), 0), "float32"))
            else:
                series = self._dates(df[v]) if t == "date" else [df[v].astype(float)]
                cols = [((s - mu) / sd).to_numpy("float32")
                        for s, (mu, sd) in zip(series, p["stats"])]
                blocs.append(np.stack(cols, 1))
        return np.hstack(blocs) if blocs else np.zeros((len(df), 0), "float32")


# ------------------------------------------------------------------------ réseau
def _reseau(tailles, acts, dropout):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    fonctions = {"relu": torch.relu, "tanh": torch.tanh, "sigmoid": torch.sigmoid, "gelu": F.gelu,
                 "leaky": lambda x: F.leaky_relu(x, 0.01), "linear": lambda x: x}

    class MLP(nn.Module):
        def __init__(self):
            super().__init__()
            self.lins = nn.ModuleList(nn.Linear(a, b) for a, b in zip(tailles[:-1], tailles[1:]))
            self.drop = nn.Dropout(dropout)

        def forward(self, x, trace=None):
            for i, lin in enumerate(self.lins):
                x = lin(x)
                if i < len(self.lins) - 1:
                    x = fonctions[acts[i]](x)
                    if trace is not None:
                        trace.append(x)
                    x = self.drop(x)
            return x
    return MLP()


def probas(net, X):
    import torch
    net.eval()
    sortie = []
    with torch.no_grad():
        for i in range(0, len(X), 8192):
            sortie.append(torch.softmax(net(torch.from_numpy(X[i:i + 8192])), 1).numpy())
    return np.vstack(sortie) if sortie else np.zeros((0, 1), "float32")


def logloss(P, y):
    return float(-np.log(np.clip(P[np.arange(len(y)), y], 1e-9, 1)).mean())


def recommande(n_train):
    """Réglages recommandés (mode simple) : toujours affichés dans le résultat."""
    batch = 32 if n_train < 1000 else 64 if n_train < 20000 else 256
    pas = math.ceil(n_train / batch)
    return {"hidden": [{"n": 16, "act": "relu"}, {"n": 8, "act": "relu"}] if n_train >= 300
            else [{"n": 8, "act": "relu"}],
            "epochs": int(min(200, max(20, math.ceil(3000 / pas)))), "lr": 0.003,
            "batch": batch, "dropout": 0.0, "l2": 0.0001}


class Suivi:
    """Écrit régulièrement l'état réel du réseau pour l'interface (poids, activations, perte)."""

    def __init__(self, ctx, sel, X_ex, y_ex, noms, classes):
        self.ctx, self.sel, self.X_ex, self.y_ex = ctx, sel, X_ex, y_ex
        self.noms, self.classes, self.t = noms, classes, 0.0
        self.courbes = []

    def reseau(self, net, n_ex):
        import torch
        net.eval()
        shown_in, W = list(self.sel), []
        for lin in net.lins:
            sortie = list(range(min(lin.out_features, MAX_AFFICHES)))
            w = lin.weight.detach().numpy()[np.ix_(sortie, shown_in)].T
            W.append(np.round(w, 3).tolist())
            shown_in = sortie
        trace = []
        with torch.no_grad():
            X = torch.from_numpy(self.X_ex[:n_ex])
            P = torch.softmax(net(X, trace), 1).numpy()
        ex = []
        for r in range(len(P)):
            ex.append({"vrai": int(self.y_ex[r]), "pred": int(P[r].argmax()),
                       "entrees": np.round(self.X_ex[r, self.sel], 3).tolist(),
                       "acts": [np.round(t[r, :MAX_AFFICHES].numpy(), 3).tolist() for t in trace],
                       "proba": np.round(P[r, :MAX_AFFICHES], 4).tolist()})
        net.train()
        return {"W": W, "echantillons": ex}

    def ecrire(self, net, ep, epochs, pertes, force=False):
        if not force and time.time() - self.t < 0.8:
            return
        self.t = time.time()
        M._ecrire(M.LIVE, {**self.ctx, "en_cours": True, "epoch": ep, "epochs": epochs,
                           "perte": pertes[-200:], "courbes": self.courbes,
                           "noms": self.noms, "classes": self.classes[:MAX_AFFICHES],
                           "couches": self.ctx["couches"], "reseau": self.reseau(net, 1)})


def entrainer_mlp(Xtr, ytr, Xva, yva, k, hidden, hp, seed, suivi=None):
    import torch
    torch.manual_seed(seed)
    rs = np.random.RandomState(seed)
    net = _reseau([Xtr.shape[1]] + [h["n"] for h in hidden] + [k], [h["act"] for h in hidden],
                  hp["dropout"])
    opt = torch.optim.Adam(net.parameters(), lr=hp["lr"], weight_decay=hp["l2"])
    perte_f = torch.nn.CrossEntropyLoss()
    Xt, yt = torch.from_numpy(Xtr), torch.from_numpy(ytr).long()
    n, bs = len(Xt), max(1, min(int(hp["batch"]), len(Xtr)))
    epochs = int(hp["epochs"])
    rec = max(1, epochs * math.ceil(n / bs) // 300)
    sous = rs.choice(n, min(n, 5000), replace=False)
    courbes, pertes, pas = [], [], 0
    for ep in range(1, epochs + 1):
        net.train()
        ordre = torch.randperm(n)
        for i in range(0, n, bs):
            idx = ordre[i:i + bs]
            if len(idx) < 2 and hp["dropout"] == 0 and n > 1:
                continue
            opt.zero_grad()
            perte = perte_f(net(Xt[idx]), yt[idx])
            perte.backward()
            opt.step()
            pas += 1
            if pas % rec == 0 or pas == 1:
                pertes.append([pas, round(float(perte), 5)])
            if suivi:
                suivi.ecrire(net, ep, epochs, pertes)
        if suivi:
            Ptr, Pva = probas(net, Xtr[sous]), probas(net, Xva)
            ytr_s = ytr[sous]
            courbes.append({
                "epoch": ep, "train_acc": float((Ptr.argmax(1) == ytr_s).mean()),
                "val_acc": float((Pva.argmax(1) == yva).mean()),
                "train_loss": logloss(Ptr, ytr_s), "val_loss": logloss(Pva, yva)})
            suivi.courbes = courbes
            suivi.ecrire(net, ep, epochs, pertes, force=ep == epochs or ep == 1)
    return net, courbes, pertes


# ----------------------------------------------------------------------- métriques
def evaluer(P, y, k, positive):
    from sklearn.metrics import (confusion_matrix, precision_recall_fscore_support, roc_auc_score,
                                 roc_curve)
    pred = P.argmax(1)
    p, r, f, s = precision_recall_fscore_support(y, pred, labels=list(range(k)), zero_division=0)
    present = s > 0
    auc, roc = None, None
    try:
        if k == 2:
            vrai = (y == positive).astype(int)
            score = P[:, positive]
            auc = float(roc_auc_score(vrai, score))
            fpr, tpr, _ = roc_curve(vrai, score)
            pas = np.unique(np.linspace(0, len(fpr) - 1, min(len(fpr), 100)).astype(int))
            roc = [[round(float(fpr[i]), 4), round(float(tpr[i]), 4)] for i in pas]
        elif len(np.unique(y)) == k:
            auc = float(roc_auc_score(y, P, multi_class="ovr", average="macro",
                                      labels=list(range(k))))
    except ValueError:
        pass
    return {"accuracy": float((pred == y).mean()),
            "precision": float(p[present].mean()), "recall": float(r[present].mean()),
            "f1": float(f[present].mean()), "auc": auc, "roc": roc,
            "logloss": logloss(P, y),
            "par_classe": [{"precision": float(p[i]), "rappel": float(r[i]), "f1": float(f[i]),
                            "support": int(s[i])} for i in range(k)],
            "confusion": confusion_matrix(y, pred, labels=list(range(k))).tolist()}


PISTES = {   # (contre le surapprentissage, contre le sous-apprentissage)
    "mlp": ("moins de neurones ou de couches, plus de dropout, régularisation L2 plus forte, "
            "moins de passages", "plus de neurones, plus de passages, ou des variables plus "
            "informatives"),
    "logreg": ("une souplesse C plus petite, ou moins de variables",
               "une souplesse C plus grande, ou des variables plus informatives"),
    "cart": ("une profondeur plus faible ou plus de lignes par feuille",
             "une profondeur plus grande ou moins de lignes par feuille"),
    "rf": ("une profondeur limitée ou plus de lignes par feuille",
           "plus d'arbres, une profondeur plus grande, ou des variables plus informatives"),
    "boost": ("moins d'étapes, une vitesse plus faible ou des arbres moins profonds",
              "plus d'étapes ou des arbres plus profonds"),
    "nb": ("moins de variables, surtout celles qui se ressemblent",
           "des variables plus informatives : ce modèle est très simple"),
    "knn": ("plus de voisins", "moins de voisins ou des variables plus informatives"),
    "svm": ("une souplesse C (ou une portée gamma) plus petite, ou moins de variables",
            "une souplesse C (ou une portée gamma) plus grande, ou des variables plus "
            "informatives")}


def diagnostics(kind, der, courbes, val, baseline, n_train_par_classe, n_val, jeu):
    """Lecture des résultats en français. Seuils proposés par DST, à valider (DECISIONS H10)."""
    out = []
    sur, sous = PISTES[kind]
    ecart = der["train_acc"] - der["val_acc"]
    marge = val["accuracy"] - baseline["accuracy"]
    if marge < 0.05:
        out.append({"niveau": "bad", "texte": (
            f"Le modèle ne fait pas mieux que de toujours répondre « {baseline['classe']} » "
            f"({pct(baseline['accuracy'])} de bonnes réponses). Les variables choisies ne "
            "suffisent peut-être pas à prédire la cible.")})
    else:
        out.append({"niveau": "ok", "texte": (
            f"Le modèle fait mieux qu'un choix toujours identique : {pct(val['accuracy'])} contre "
            f"{pct(baseline['accuracy'])}.")})
    hasard = 1 / len(n_train_par_classe)
    if val["accuracy"] < hasard:
        auc = val.get("auc")
        out.append({"niveau": "bad", "texte": (
            f"Le modèle fait moins bien que le hasard ({pct(val['accuracy'])} contre environ "
            f"{pct(hasard)} en tirant la classe au sort). Il se trompe de façon systématique, "
            "par exemple en répondant trop souvent la classe rare. "
            + (f"Son AUC est de {fr3(auc)} : " + (
                "sous 0,5, ses scores classent les lignes à l'envers de la réalité. "
                if auc < 0.5 else "autour de 0,5, ses scores ne classent pas mieux que le hasard. ")
               if auc is not None else "")
            + "Inverser ses réponses ne serait pas une solution fiable : le choix de l'inverser "
              "se ferait sur ces mêmes données. Mieux vaut changer de méthode ou de variables.")})
    if ecart > 0.10:
        out.append({"niveau": "warn", "texte": (
            f"Surapprentissage probable : {pct(der['train_acc'])} de bonnes réponses sur "
            f"l'entraînement mais {pct(der['val_acc'])} sur le jeu de {jeu}. Le modèle retient en "
            f"partie ses exemples par cœur. Pistes : {sur}.")})
    elif marge >= 0.05:
        out.append({"niveau": "ok", "texte": (
            f"Pas de surapprentissage visible : l'écart entre l'entraînement et le jeu de {jeu} "
            "est de "
            f"{100 * ecart:.1f}".replace(".", ",") + " points.")})
    if der["train_acc"] < 0.75 and ecart <= 0.10 and marge >= 0.05:
        out.append({"niveau": "warn", "texte": (
            f"Sous-apprentissage possible : même sur ses propres exemples, le modèle n'atteint que "
            f"{pct(der['train_acc'])}. Pistes : {sous}.")})
    n = len(courbes)
    if n >= 10:
        w = max(2, n // 10)
        avant = np.mean([c["train_loss"] for c in courbes[-2 * w:-w]])
        fin = np.mean([c["train_loss"] for c in courbes[-w:]])
        if avant > 0 and (avant - fin) / avant > 0.05:
            out.append({"niveau": "warn", "texte": (
                "La perte baissait encore à la fin de l'entraînement : le modèle n'avait peut-être "
                "pas fini d'apprendre. Essaie plus de passages (époques).")})
        else:
            out.append({"niveau": "ok", "texte": "L'apprentissage s'est stabilisé avant la fin."})
    if min(n_train_par_classe) / sum(n_train_par_classe) < 0.10:
        out.append({"niveau": "warn", "texte": (
            "Les classes sont très déséquilibrées : l'exactitude peut être trompeuse. Regarde "
            "plutôt le rappel et le F1 de chaque classe.")})
    if n_val < 50:
        out.append({"niveau": "warn", "texte": (
            f"Seulement {n_val} lignes de {jeu} : les scores sont peu fiables. Un jeu de "
            "données plus grand donnerait des résultats plus sûrs.")})
    return out


# ------------------------------------------------------------------ préparation
def preparer(df, types, cible, decoupage, variables):
    """Écarte les lignes sans cible, puis celles où une variable utilisée est manquante
    (DECISIONS T38 : DST ne comble rien tout seul ; le comblage se fait dans la vérification)."""
    brut = df[cible]
    ok = brut.notna()
    vides = int((~ok).sum())
    df = df[ok].reset_index(drop=True)
    valeurs = brut[ok].reset_index(drop=True)
    complet = df[variables].notna().all(axis=1) if variables else ok[ok]
    incompletes = int((~complet).sum())
    df, valeurs = df[complet].reset_index(drop=True), valeurs[complet].reset_index(drop=True)
    classes = sorted(valeurs.unique(), key=lambda v: (not isinstance(v, (int, float, np.number)),
                                                       v if isinstance(v, (int, float, np.number))
                                                       else str(v)))
    libelles = [etiquette(c) for c in classes]
    if len(set(libelles)) != len(libelles):
        raise M.ErreurModele("Des valeurs de la cible s'écrivent de la même façon : "
                             "vérifie la variable.")
    index = {c: i for i, c in enumerate(classes)}
    y = valeurs.map(index).to_numpy().astype(np.int64)
    if len(df) < lim('min_lignes_modele'):
        raise M.ErreurModele(f"Il faut au moins {lim('min_lignes_modele')} lignes complètes "
        f"(cible et "
                             f"variables renseignées) ; il en reste {len(df)} après avoir ignoré "
                             f"celles qui ont une valeur manquante.")
    if not 2 <= len(classes) <= lim('max_classes'):
        raise M.ErreurModele(f"La cible doit avoir entre 2 et {lim('max_classes')} valeurs "
                             f"différentes (elle en a {len(classes)}).")
    comptes = np.bincount(y, minlength=len(classes))
    rares = [libelles[i] for i in range(len(classes)) if comptes[i] < lim('min_par_classe')]
    if rares:
        raise M.ErreurModele(
            f"Chaque classe doit avoir au moins {lim('min_par_classe')} lignes pour être "
            f"découpée en entraînement et test. Trop rares : {', '.join(rares[:5])}. "
            "Si ce sont des écritures différentes d'une même modalité (majuscules, espace en "
            "trop), regroupe-les dans la Vérification, onglet « Remplacer des valeurs ».")
    from sklearn.model_selection import train_test_split
    idx = np.arange(len(y))
    graine = decoupage["graine"]
    tr, reste = train_test_split(idx, test_size=decoupage["val"] + decoupage["test"],
                                 random_state=graine, stratify=y)
    if decoupage["mode"] == "tt":
        te = va = reste              # sans jeu de validation, le test sert aussi aux courbes
    else:
        va, te = train_test_split(reste, test_size=0.5, random_state=graine, stratify=y[reste])
    return df, y, libelles, (np.sort(tr), np.sort(va), np.sort(te)), (vides, incompletes)


def amont(el, n, idx, noms_classes):
    """Colonnes ajoutées par les modèles amont : probabilités hors-plis (train), puis val/test."""
    tr, va, te = idx
    blocs, noms = [], []
    for u in el["ups"]:
        d = M.dossier(u["sig"])
        res = M.lire_resultat(u["sig"])
        if not res or not (d / "oof.npy").exists():
            raise M.ErreurModele(f"Le modèle « {u['id']} » doit être entraîné avant celui-ci.")
        e = np.zeros((n, len(noms_classes)), "float32")
        for lignes, nom in ((tr, "oof"), (va, "val"), (te, "test")):
            e[lignes] = np.load(d / f"{nom}.npy")
        blocs.append(e)
        noms += [f"{res['nom']} : probabilité « {c} »" for c in noms_classes]
    return (np.hstack(blocs) if blocs else np.zeros((n, 0), "float32")), noms


def selection(X, y, k):
    from sklearn.feature_selection import f_classif
    if X.shape[1] <= MAX_AFFICHES:
        return list(range(X.shape[1]))
    f = np.nan_to_num(f_classif(X, y)[0], nan=0.0, posinf=0.0)
    return [int(i) for i in np.argsort(-f)[:MAX_AFFICHES]]


# ------------------------------------------------------------------ un modèle
def reglages(spec, n_train):
    if spec["kind"] != "mlp":
        defs = KINDS[spec["kind"]]["hp"]
        hp = {h[0]: h[2] for h in defs} if spec["auto"] else spec["hp"]
        return {"auto": bool(spec["auto"]), "graine": spec["seed"], "hp": hp,
                "liste": [[h[1], hp[h[0]]] for h in defs]}
    if spec["auto"]:
        r = recommande(n_train)
    else:
        r = {"hidden": spec["hidden"], **spec["hp"]}
    return {**r, "auto": bool(spec["auto"]), "graine": spec["seed"]}


def avec_reglages(spec, rg, params):
    """Copie des réglages `rg` où ceux cherchés par Optuna remplacent les réglages d'origine."""
    if spec["kind"] == "mlp":
        return {**rg, **params}
    hp = {**rg["hp"], **params}
    return {**rg, "hp": hp, "liste": [[h[1], hp[h[0]]] for h in KINDS[spec["kind"]]["hp"]]}


def lisible(spec, params):
    """Réglages d'un essai Optuna, en phrases courtes : [[libellé, valeur], …]."""
    def arrondi(v):
        return float(f"{v:.3g}") if isinstance(v, float) else v
    if spec["kind"] == "mlp":
        return [["Couches cachées", " → ".join(str(c["n"]) for c in params["hidden"])],
                ["Vitesse d'apprentissage", arrondi(params["lr"])],
                ["Dropout", arrondi(params["dropout"])],
                ["Régularisation L2", arrondi(params["l2"])]]
    noms = {h[0]: h[1] for h in KINDS[spec["kind"]]["hp"]}
    return [[noms[k], arrondi(v)] for k, v in params.items()]


def optimiser(spec, rg, Xtr, ytr, k):
    """Mode simple : cherche de meilleurs réglages (Optuna). Sans Optuna, garde les usuels."""
    if importlib.util.find_spec("optuna") is None:
        log("   Optuna n'est pas installé : les réglages usuels sont utilisés.")
        return {**rg, "optuna": {"disponible": False}}
    essais, secondes = recherche.budget(spec)
    log(f"   Recherche des réglages (Optuna) : {essais} essais ou {secondes} s au plus…")
    params, rapport = recherche.chercher(spec, rg, Xtr, ytr, k, ajuster, avec_reglages,
                                         lisible, log)
    if params is None:
        log("   La recherche n'a abouti à rien : les réglages usuels sont utilisés.")
        return {**rg, "optuna": rapport}
    log(f"   Meilleur essai : n° {rapport['meilleur']} (F1 {rapport['score']:.3f} contre "
        f"{rapport['depart']:.3f} pour les réglages usuels).")
    return {**avec_reglages(spec, rg, params), "optuna": rapport}


def estimateur(kind, rg, seed, n):
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import GaussianNB
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.svm import SVC
    from sklearn.tree import DecisionTreeClassifier
    h = rg["hp"]
    prof = h.get("max_depth") or None
    return {
        "logreg": lambda: LogisticRegression(C=h.get("C"), max_iter=h.get("max_iter"),
                                             random_state=seed),
        "cart": lambda: DecisionTreeClassifier(max_depth=prof, min_samples_leaf=h.get("min_leaf"),
                                               random_state=seed),
        "rf": lambda: RandomForestClassifier(n_estimators=h.get("n_arbres"), max_depth=prof,
                                             min_samples_leaf=h.get("min_leaf"),
                                             random_state=seed, n_jobs=-1),
        "boost": lambda: HistGradientBoostingClassifier(
            max_iter=h.get("n_iter"), learning_rate=h.get("lr"), max_depth=prof,
            early_stopping=False, random_state=seed),
        "nb": lambda: GaussianNB(var_smoothing=h.get("lissage")),
        "knn": lambda: KNeighborsClassifier(n_neighbors=min(h.get("k", 5), n)),
        "svm": lambda: SVC(kernel="rbf" if h.get("noyau") else "linear", C=h.get("C"),
                           gamma=h.get("gamma") or "scale", probability=True,
                           random_state=seed),
    }[kind]()


def ajuster(spec, rg, Xtr, ytr, Xva, yva, k, seed, suivi=None):
    """Entraîne le modèle ; renvoie (fonction de prédiction des probabilités, courbes, pertes,
    réseau ou None)."""
    if spec["kind"] == "mlp":
        net, courbes, pertes = entrainer_mlp(Xtr, ytr, Xva, yva, k, rg["hidden"], rg, seed, suivi)
        return (lambda X: probas(net, X)), courbes, pertes, net
    est = estimateur(spec["kind"], rg, seed, len(Xtr)).fit(Xtr, ytr)

    def predire(X):
        P = np.zeros((len(X), k), "float32")
        P[:, est.classes_] = est.predict_proba(X)
        return P
    return predire, [], [], None


def assembler(df, types, spec, E, fit_idx):
    pre = Prepro(spec["vars"], types).fit(df.iloc[fit_idx])
    return np.hstack([pre.transform(df), E]).astype("float32"), pre


def calculer_oof(df, types, spec, E, tr, y, k, rg):
    from sklearn.model_selection import StratifiedKFold
    plis = max(2, min(lim('plis'), int(np.bincount(y[tr]).min())))
    oof = np.zeros((len(tr), k), "float32")
    for f, (a, b) in enumerate(StratifiedKFold(plis, shuffle=True, random_state=spec["seed"])
                               .split(tr, y[tr]), 1):
        log(f"   hors-plis {f}/{plis}")
        X, _ = assembler(df, types, spec, E, tr[a])
        predire = ajuster(spec, rg, X[tr[a]], y[tr[a]], None, None, k, spec["seed"] + f)[0]
        oof[b] = predire(X[tr[b]])
    return oof


def traiter(el, i, total, df, types, y, libelles, idx, vides, partiel, mode):
    spec, sig = el["spec"], el["sig"]
    d = M.dossier(sig)
    tr, va, te = idx
    k = len(libelles)
    ancien = M.lire_resultat(sig)
    if ancien and (not el["besoin_oof"] or (d / "oof.npy").exists()):
        log(f"[{i}/{total}] « {spec['nom']} » : résultat déjà à jour, réutilisé.")
        M.noter_cle(el["cle"], sig)
        return
    E, noms_amont = amont(el, len(df), idx, libelles)
    t0 = time.time()
    if ancien:                                  # seul le hors-plis manque
        log(f"[{i}/{total}] « {spec['nom']} » : calcul des prédictions hors-plis…")
        rg = {**ancien["reglages"]}
        np.save(d / "oof.npy", calculer_oof(df, types, spec, E, tr, y, k, rg))
        M.noter_cle(el["cle"], sig)
        return
    log(f"[{i}/{total}] Entraînement de « {spec['nom']} »…")
    rg = reglages(spec, len(tr))
    X, pre = assembler(df, types, spec, E, tr)
    noms = pre.noms + noms_amont
    if spec["auto"] and spec.get("optuna", True):
        rg = optimiser(spec, rg, X[tr], y[tr], k)
    sel = selection(X[tr], y[tr], k)
    ordre = np.argsort(y[va], kind="stable")
    cycle = [ordre[y[va][ordre] == c] for c in range(k)]
    choix = [c[j] for j in range(max(len(c) for c in cycle)) for c in cycle if j < len(c)]
    ex = va[np.array(choix[:N_EXEMPLES])]
    suivi = None
    if spec["kind"] == "mlp":
        couches = [{"n": h["n"], "act": h["act"]} for h in rg["hidden"]]
        ctx = {"modele": spec["nom"], "i": i, "n_modeles": total, "n_entrees": len(noms),
               "couches": couches, "sorties": k}
        suivi = Suivi(ctx, sel, X[ex], y[ex], [noms[j] for j in sel], libelles)
    predire, courbes, pertes, net = ajuster(spec, rg, X[tr], y[tr], X[va], y[va], k,
                                            spec["seed"], suivi)
    Pva, Pte = predire(X[va]), predire(X[te])
    comptes = np.bincount(y[tr], minlength=k)
    positive = int(np.argmin(comptes)) if k == 2 else None
    maj = int(np.argmax(comptes))
    baseline = {"classe": libelles[maj], "accuracy": float((y[va] == maj).mean())}
    val, test = evaluer(Pva, y[va], k, positive), evaluer(Pte, y[te], k, positive)
    d.mkdir(parents=True, exist_ok=True)
    np.save(d / "val.npy", Pva)
    np.save(d / "test.npy", Pte)
    if el["besoin_oof"]:
        np.save(d / "oof.npy", calculer_oof(df, types, spec, E, tr, y, k, rg))
    if net is not None:
        viz = {**suivi.reseau(net, N_EXEMPLES), "noms": [noms[j] for j in sel],
               "couches": couches, "classes": libelles[:MAX_AFFICHES], "n_entrees": len(noms),
               "n_classes": k}
        json.dump(viz, open(d / "viz.json", "w", encoding="utf-8"), ensure_ascii=False)
        der = courbes[-1]
    else:
        sous = np.random.RandomState(spec["seed"]).choice(len(tr), min(len(tr), 5000),
                                                         replace=False)
        der = {"train_acc": float((predire(X[tr[sous]]).argmax(1) == y[tr[sous]]).mean()),
               "val_acc": val["accuracy"]}
    jeu = "validation" if mode == "tvt" else "test"
    verdict = (f"Sur les données de {jeu} (non vues pendant l'apprentissage), il donne la "
               f"bonne classe dans {pct(val['accuracy'])} des cas. Un modèle qui répondrait "
               f"toujours « {baseline['classe']} » obtiendrait {pct(baseline['accuracy'])}.")
    res = {"sig": sig, "id": spec["id"], "nom": spec["nom"], "cible": spec["cible"],
           "classes": libelles, "positive": positive, "partiel": partiel,
           "n": {"total": len(df), "train": len(tr), "val": len(va), "test": len(te),
                 "cible_vide": vides[0], "incompletes": vides[1],
                 "par_classe_train": comptes.tolist()},
           "reglages": rg,
           "entrees": {"n": len(noms), "variables": pre.infos,
                       "amont": [{"id": u["id"], "nom": M.lire_resultat(u["sig"])["nom"]}
                                 for u in el["ups"]]},
           "baseline": baseline, "val": val, "test": test, "courbes": courbes,
           "perte": pertes, "verdict": verdict,
           "diagnostics": diagnostics(spec["kind"], der, courbes, val, baseline,
                                      comptes.tolist(), len(va), jeu),
           "decoupage": mode,
           "split": {"test": [int(i) + 1 for i in te],
                     **({"val": [int(i) + 1 for i in va]} if mode == "tvt" else {})},
           "kind": spec["kind"],
           "duree": round(time.time() - t0, 1), "oof": bool(el["besoin_oof"])}
    json.dump(res, open(d / "resultat.json", "w", encoding="utf-8"), ensure_ascii=False)
    M.noter_cle(el["cle"], sig, {
        "test_accuracy": test["accuracy"], "f1": test["f1"], "auc": test["auc"],
        "baseline": baseline["accuracy"], "n_test": len(te), "n_train": len(tr),
        "n_vars": len(spec["vars"]), "decoupage": mode, "donnees": donnees.signature(),
        "optuna": bool(rg.get("optuna", {}).get("essais")), "duree": res["duree"]})
    log(f"   terminé en {res['duree']} s : "
        + (f"validation {pct(val['accuracy'])}, " if mode == "tvt" else "")
        + f"test {pct(test['accuracy'])}.")


def main():
    plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        df, types, partiel = donnees.jeu()
        variables = sorted({v for el in plan["modeles"] for v in el["spec"]["vars"]})
        df, y, libelles, idx, vides = preparer(df, types, plan["cible"], plan["decoupage"],
                                               variables)
        parts = f"{len(idx[0])} entraînement, " + (
            f"{len(idx[1])} validation, " if plan["decoupage"]["mode"] == "tvt" else "")
        log(f"Jeu de données : {len(df)} lignes ({parts}{len(idx[2])} test), "
            f"{len(libelles)} classes.")
        if vides[0]:
            log(f"{vides[0]} ligne(s) sans valeur pour la cible ont été écartées.")
        if vides[1]:
            log(f"{vides[1]} ligne(s) avec une valeur manquante dans les variables choisies "
                "ont été ignorées.")
        total = len(plan["modeles"])
        for i, el in enumerate(plan["modeles"], 1):
            el["spec"]["seed"] = plan["decoupage"]["graine"]
            traiter(el, i, total, df, types, y, libelles, idx, vides, partiel,
                    plan["decoupage"]["mode"])
    except (M.ErreurModele, ErreurImport) as e:
        log(f"ERREUR : {e}")
        sys.exit(1)
    except PermissionError as e:
        log(f"ERREUR : Windows a refusé d'écrire le fichier « {Path(str(e.filename)).name} » "
            "(souvent un antivirus ou un dossier synchronisé). Relance l'entraînement ; "
            "si ça se reproduit, place DST dans un dossier hors OneDrive.")
        sys.exit(1)
    except ImportError as e:
        log(f"ERREUR : l'outil « {e.name} » est absent ou son installation est incomplète. "
            "Ouvre l'Accueil, onglet « Mon ordinateur », puis installe-le ou répare-le.")
        sys.exit(1)
    M._ecrire(M.LIVE, {"en_cours": False})
    log("Terminé.")


if __name__ == "__main__":
    main()
