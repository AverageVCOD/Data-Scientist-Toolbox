"""Passe avant RÉELLE d'un modèle entraîné sur un texte de validation (bouton « Exemple » de la page Modèles).

  exemple.py --id <modèle> [--version base] [--langue fr] [--graine N]   -> JSON sur la sortie standard
Contributions = « occlusion » par groupe d'entrées : on remplace un groupe (famille de variables, ou sorties d'un
modèle amont) par sa moyenne et on mesure la baisse de probabilité de la classe prédite. C'est une explication
du calcul du modèle, pas une preuve de cause.
"""
import argparse
import json

import numpy as np
import pandas as pd

import modelutil as mu
from common import ROOT

SYN = {"human": "humain", "ia": "IA"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--version", default="base")
    ap.add_argument("--langue", default="fr")
    ap.add_argument("--graine", type=int, default=0)
    a = ap.parse_args()
    spec, pred = mu.charger(mu.chemin(a.id, a.version))
    cols = mu.colonnes_requises(spec)
    f = ROOT / "data" / "final" / a.langue / "val.parquet"
    df = pd.read_parquet(f, columns=list(dict.fromkeys(["id", "text", "label"] + mu.cibles_requises(spec) + cols)))
    df[cols] = df[cols].astype("float32").replace([np.inf, -np.inf], np.nan).fillna(0)
    vrai = df["label"].map(lambda v: SYN.get(v, v)) if spec["target"] == "label" else df[spec["target"]]
    df = df[vrai.isin(spec["outputs"])].reset_index(drop=True)
    vrai = df["label"].map(lambda v: SYN.get(v, v)) if spec["target"] == "label" else df[spec["target"]]
    i = int(np.random.RandomState(a.graine).randint(len(df)))
    row = df.iloc[[i]]
    X = mu.entrees(spec, row)
    P = pred.proba(X)[0]
    k = int(P.argmax())
    # groupes d'entrées : familles de variables (préfixe du nom) puis un bloc par modèle amont
    fam = {}
    for j, c in enumerate(spec["vars"]):
        fam.setdefault(c.split("_")[0], []).append(j)
    groupes = [{"k": "fam", "id": n, "label": n, "idx": idx} for n, idx in fam.items()]
    pos = len(spec["vars"])
    for u in spec.get("ups", []):
        us = mu.lire_spec(mu.chemin(u["id"], u.get("version", "base")))
        groupes.append({"k": "mod", "id": u["id"], "label": us.get("name", u["id"]),
                        "idx": list(range(pos, pos + len(us["outputs"])))})
        pos += len(us["outputs"])
    moy = mu.entrees(spec, df.sample(min(len(df), 2000), random_state=1)).mean(0)
    contrib = []
    for g in groupes:
        Xo = X.copy()
        Xo[:, g["idx"]] = moy[g["idx"]]
        contrib.append({"k": g["k"], "id": g["id"], "label": g["label"],
                        "w": float(max(0.0, P[k] - pred.proba(Xo)[0][k])) + 1e-4})
    tot = sum(c["w"] for c in contrib)
    for c in contrib:
        c["p"] = c["w"] / tot
        del c["w"]
    contrib.sort(key=lambda c: -c["p"])
    path = None
    if spec["kind"] == "cart":
        t, node, path = pred.obj.tree_, 0, []
        for _ in range(3):
            if t.children_left[node] == -1:
                break
            go = 0 if X[0, t.feature[node]] <= t.threshold[node] else 1
            path.append(go)
            node = t.children_left[node] if go == 0 else t.children_right[node]
    print(json.dumps({"id": str(row["id"].iloc[0]), "text": str(row["text"].iloc[0])[:700],
                      "true": str(vrai.iloc[i]), "probs": [round(float(p), 4) for p in P], "pred": k,
                      "outputs": spec["outputs"], "contrib": contrib, "path": path}, ensure_ascii=False))


if __name__ == "__main__":
    main()
