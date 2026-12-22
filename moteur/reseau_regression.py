"""MLP de régression (PyTorch), utilisé par regression.py.

Même principe que le MLP de classification : une boucle d'entraînement écrite à la main, pour que
les courbes affichées soient les vraies. Une part de l'entraînement (15 %) sert à arrêter le
réseau quand il ne progresse plus ; le jeu de test n'est jamais touché ici.
"""
import math

import numpy as np

import arret
import reglages as prefs

lim = prefs.limite

ACTIVATION = "relu"


def recommande(n_train):
    """Réglages du mode simple, toujours affichés dans le résultat."""
    batch = 32 if n_train < 1000 else 64 if n_train < 20000 else 256
    pas = math.ceil(n_train / batch)
    return {"couches": [16, 8] if n_train >= 300 else [8],
            "epochs": int(min(300, max(30, math.ceil(4000 / pas)))), "lr": 0.003,
            "batch": batch, "l2": 0.0001}


class Reseau:
    """Réseau entraîné : `predict` rend des valeurs dans l'unité de la cible."""

    def __init__(self, net, mu, sd):
        self.net, self.mu, self.sd = net, mu, sd

    def predict(self, X):
        import torch
        self.net.eval()
        with torch.no_grad():
            z = self.net(torch.as_tensor(X, dtype=torch.float32)).numpy().ravel()
        return z.astype("float64") * self.sd + self.mu


def ajuster(Xtr, ytr, rg, graine):
    """Entraîne le réseau. Renvoie (réseau, courbes, infos)."""
    import torch
    import entrainer
    torch.manual_seed(graine)
    mu, sd = float(ytr.mean()), float(ytr.std()) or 1.0
    z = ((ytr - mu) / sd).astype("float32")
    X = Xtr.astype("float32")
    ordre = np.random.RandomState(graine).permutation(len(X))
    nv = max(10, int((lim('part_validation_pct') / 100) * len(X)))
    va, tr = ordre[:nv], ordre[nv:]
    tailles = [X.shape[1]] + list(rg["couches"]) + [1]
    net = entrainer._reseau(tailles, [ACTIVATION] * len(rg["couches"]), 0.0)
    opt = torch.optim.Adam(net.parameters(), lr=rg["lr"], weight_decay=rg["l2"])
    Xt, zt = torch.as_tensor(X), torch.as_tensor(z)
    courbes = {"epoch": [], "train": [], "val": []}
    meilleur, etat, depuis = math.inf, None, 0
    gen = torch.Generator().manual_seed(graine)
    for epoch in range(1, rg["epochs"] + 1):
        arret.point()
        net.train()
        perm = torch.as_tensor(tr)[torch.randperm(len(tr), generator=gen)]
        for i in range(0, len(perm), rg["batch"]):
            b = perm[i:i + rg["batch"]]
            opt.zero_grad()
            torch.mean((net(Xt[b]).squeeze(1) - zt[b]) ** 2).backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            e_tr = float(torch.mean((net(Xt[tr]).squeeze(1) - zt[tr]) ** 2))
            e_va = float(torch.mean((net(Xt[va]).squeeze(1) - zt[va]) ** 2))
        courbes["epoch"].append(epoch)
        courbes["train"].append(round(math.sqrt(e_tr) * sd, 6))
        courbes["val"].append(round(math.sqrt(e_va) * sd, 6))
        if e_va < meilleur - 1e-6:
            meilleur, depuis = e_va, 0
            etat = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            depuis += 1
            if depuis >= lim('patience_reseau'):
                break
    net.load_state_dict(etat)
    meilleure = int(np.argmin(courbes["val"])) + 1
    infos = {"epochs_faits": len(courbes["epoch"]), "meilleure": meilleure,
             "arret_precoce": bool(len(courbes["epoch"]) < rg["epochs"]),
             "n_validation": int(nv), "n_apprentissage": int(len(tr))}
    return Reseau(net, mu, sd), courbes, infos


EPOCHS_ESSAI = 120


def optimiser(Xtr, ytr, rec, graine):
    """Optuna cherche la taille du réseau, la vitesse et la pénalité qui donnent la plus petite
    erreur sur les données mises de côté dans l'entraînement. Renvoie (réglages, essais)."""
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    essais = []

    def objectif(t):
        n = t.suggest_int("couches", 1, 3)
        rg = dict(rec, couches=[t.suggest_categorical(f"n{i}", [4, 8, 16, 32, 64])
                                for i in range(n)],
                  lr=t.suggest_float("lr", 1e-3, 3e-2, log=True),
                  l2=t.suggest_float("l2", 1e-6, 1e-2, log=True),
                  epochs=min(rec["epochs"], EPOCHS_ESSAI))
        _, courbes, _ = ajuster(Xtr, ytr, rg, graine)
        erreur = min(courbes["val"])
        essais.append({"couches": rg["couches"], "lr": round(rg["lr"], 6),
                       "l2": round(rg["l2"], 8), "erreur": round(erreur, 6)})
        return erreur

    echantillonneur = optuna.samplers.TPESampler(seed=graine)
    etude = optuna.create_study(direction="minimize", sampler=echantillonneur)
    etude.optimize(objectif, n_trials=lim('optuna_essais'),
                   timeout=lim('optuna_secondes'))
    meilleur = min(essais, key=lambda e: e["erreur"])
    rg = dict(rec, couches=meilleur["couches"], lr=meilleur["lr"], l2=meilleur["l2"])
    return rg, essais
