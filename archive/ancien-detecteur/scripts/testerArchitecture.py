"""Étape 4c : test de fiabilité d'une architecture sur des textes JAMAIS VUS (D63 : tous les textes, ≤ 20 000/situation).

  testerArchitecture.py --plan <JSON> [--langue fr]
Plan : {id, name, lang, sig, models:[fiches amont d'abord, la dernière = modèle final], scenarios:[std, short, long, unseen, para]}
Situations (CONTEXTE §5) : std = part de test ; short < 100 mots ; long > 800 mots ; unseen = générateur mis de côté
(test_heldout, method ≠ humanise) ; para = « IA humanisée » (test_heldout, method = humanise). Les humains de
« unseen » et « para » sont ceux du test standard. Sorties : tests/<id>_<langue>.json = probabilités « IA » par texte
(seuil réglé ensuite dans l'interface) + précision/AUC de chaque modèle seul ; état : state/archtest_<id>_<langue>.json.
"""
import argparse
import json
import sys
import time

import numpy as np
import pandas as pd

import modelutil as mu
from common import ROOT, Stop, log, write_state

CAP = 20000
LABELS = {"std": "Test standard", "short": "Textes courts", "long": "Textes longs", "unseen": "Générateur jamais vu",
          "para": "IA reformulée"}
IA = {"ia", "IA"}   # valeurs de la colonne `label` côté IA


def auc_rang(h, ai):
    from sklearn.metrics import roc_auc_score
    if not len(h) or not len(ai):
        return None
    return float(roc_auc_score([0] * len(h) + [1] * len(ai), list(h) + list(ai)))


def predire_tout(specs, df):
    """Probabilités de chaque modèle de l'architecture (amont d'abord, en réutilisant les sorties déjà calculées)."""
    cache = {}
    for s in specs:
        cache[s["id"]] = mu.charger(mu.chemin(s["id"], s.get("version", "base")))[1].proba(
            mu.entrees(s, df, surcharges=cache))
    return cache


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--langue", default="fr")
    a = ap.parse_args()
    plan = json.loads(a.plan)
    L, step = a.langue, f"archtest_{plan['id']}"
    Stop.install()
    write_state(step, L, status="running", phase="chargement", pct=0, error=None, name=plan.get("name"), sig=plan.get("sig"))
    try:
        specs = plan["models"]
        final = specs[-1]
        k_ia = [i for i, o in enumerate(final["outputs"]) if o in IA]
        if final["target"] != "label" or not k_ia:
            raise RuntimeError("Le modèle final doit prédire « humain / IA ».")
        k_ia = k_ia[0]
        cols = list(dict.fromkeys(c for s in specs for c in mu.colonnes_requises(s)))
        base = ROOT / "data" / "final" / L
        need = ["id", "text", "label", "method", "generator"] + cols

        def lire(nom):
            f = base / f"{nom}.parquet"
            if not f.exists():
                return None
            import pyarrow.parquet as pq
            have = set(pq.ParquetFile(f).schema.names)
            df = pd.read_parquet(f, columns=[c for c in need if c in have])
            for c in ("method", "generator"):
                if c not in df:
                    df[c] = ""
            df[cols] = df[cols].astype("float32").replace([np.inf, -np.inf], np.nan).fillna(0)
            return df
        test, held = lire("test"), lire("test_heldout")
        if test is None or not len(test):
            raise RuntimeError("Pas de jeu de test : lance d'abord la préparation des données (page 4).")
        test["_ia"] = test["label"].isin(IA).astype(int)
        test["_mots"] = test["text"].str.split().str.len()
        rs = np.random.RandomState(42)

        def cap(d):
            return d if len(d) <= CAP else d.iloc[rs.permutation(len(d))[:CAP]]
        hum = test[test._ia == 0]
        scen_def = {
            "std": (test, ""),
            "short": (test[test._mots < 100], "Aucun texte de moins de 100 mots dans le jeu de test."),
            "long": (test[test._mots > 800], "Aucun texte de plus de 800 mots dans le jeu de test."),
        }
        if held is not None and len(held):
            hia = held[held["label"].isin(IA)].assign(_ia=1)
            scen_def["unseen"] = (pd.concat([hum, hia[hia.method != "humanise"]]), "")
            scen_def["para"] = (pd.concat([hum, hia[hia.method == "humanise"]]), "")
        res, tot = [], max(1, len(plan["scenarios"]))
        for k, sid in enumerate(plan["scenarios"]):
            write_state(step, L, phase=LABELS[sid], pct=round(5 + 85 * k / tot))
            if Stop.flag:
                return write_state(step, L, status="stopped")
            d, why = scen_def.get(sid, (None, "Aucun générateur mis de côté (page 4) ou pas de texte « IA humanisée » (page 3)."))
            if d is not None:
                d = pd.concat([cap(d[d._ia == 0]), cap(d[d._ia == 1])]).reset_index(drop=True)
            n_h = int((d._ia == 0).sum()) if d is not None else 0
            n_a = int((d._ia == 1).sum()) if d is not None else 0
            if n_h < 20 or n_a < 20:
                res.append({"id": sid, "label": LABELS[sid], "skipped": why or "Moins de 20 textes d'une classe."})
                log(f"{LABELS[sid]} : ignoré ({why})")
                continue
            P = predire_tout(specs, d)[final["id"]][:, k_ia]
            h, ai = P[d._ia.values == 0], P[d._ia.values == 1]
            res.append({"id": sid, "label": LABELS[sid], "n_h": n_h, "n_ai": n_a, "auc": auc_rang(h, ai),
                        "h": [round(float(x), 4) for x in h], "ai": [round(float(x), 4) for x in ai]})
            log(f"{LABELS[sid]} : {n_h:,} humains, {n_a:,} IA.")
        # chaque modèle seul, sur le test standard
        write_state(step, L, phase="modèles seuls", pct=92)
        solo = []
        d = pd.concat([cap(test[test._ia == 0]), cap(test[test._ia == 1])]).reset_index(drop=True)
        cache = predire_tout(specs, d)
        for s in specs:
            if s["target"] != "label":
                continue
            ki = [i for i, o in enumerate(s["outputs"]) if o in IA][0]
            p = cache[s["id"]][:, ki]
            y = d._ia.values
            solo.append({"id": s["id"], "name": s.get("name", s["id"]), "acc": float(((p >= .5) == (y == 1)).mean()),
                         "auc": auc_rang(p[y == 0], p[y == 1])})
        out = {"id": plan["id"], "name": plan.get("name"), "sig": plan.get("sig"), "at": time.time(), "scen": res,
               "models": solo, "final": final["id"]}
        (ROOT / "tests").mkdir(exist_ok=True)
        (ROOT / "tests" / f"{plan['id']}_{L}.json").write_text(json.dumps(out, ensure_ascii=False))
        write_state(step, L, status="done", phase="terminé", pct=100, at=out["at"])
        log("Test terminé.")
    except Exception as e:  # noqa: BLE001
        log(f"ERREUR : {e}")
        write_state(step, L, status="error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
