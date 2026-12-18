"""Étape 4a : entraîne les modèles d'une architecture, étage par étage (D62).

  entrainerArchitecture.py --plan <JSON> [--langue fr]
Plan : {id, name, lang, models:[fiche de modèle, comme pour creerModeles.py, amont d'abord]}.
Un modèle déjà entraîné (même identifiant ET même version) est réutilisé sans rien refaire.
Chaque modèle est entraîné par un appel à creerModeles.py (mêmes courbes, mêmes fichiers) ; l'avancement global est
écrit dans state/archtrain_<id>_<langue>.json. L'arrêt (SIGTERM) arrête proprement le modèle en cours.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import modelutil as mu
from common import STATE, Stop, log, write_state


def etat_modele(spec, lang):
    try:
        return json.loads((STATE / f"train_{spec['id']}_{lang}.json").read_text())
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--langue", default="fr")
    a = ap.parse_args()
    plan = json.loads(a.plan)
    lang, step = a.langue, f"archtrain_{plan['id']}"
    Stop.install()
    ms = plan["models"]
    liste = [{"id": s["id"], "name": s.get("name", s["id"]), "status": "todo", "acc": None} for s in ms]
    write_state(step, lang, status="running", phase="préparation", pct=0, error=None, models=liste, name=plan.get("name"),
                version=plan.get("sig"))
    try:
        for k, s in enumerate(ms):
            d = mu.chemin(s["id"], s.get("version", "base"))
            if (d / "metrics.json").exists():
                liste[k].update(status="reuse", acc=json.loads((d / "metrics.json").read_text()).get("acc"))
                log(f"« {s['name']} » déjà entraîné : réutilisé.")
                write_state(step, lang, models=liste, pct=round((k + 1) / len(ms) * 100))
                continue
            liste[k]["status"] = "running"
            write_state(step, lang, models=liste, phase=f"{s['name']} ({k + 1}/{len(ms)})")
            log(f"Entraînement de « {s['name']} » ({k + 1}/{len(ms)})")
            p = subprocess.Popen([sys.executable, str(Path(__file__).parent / "creerModeles.py"), "--spec",
                                  json.dumps(s, ensure_ascii=False), "--langue", lang])
            while p.poll() is None:
                if Stop.flag:
                    p.terminate()
                    p.wait(60)
                    liste[k]["status"] = "todo"
                    write_state(step, lang, status="stopped", phase="arrêté", models=liste)
                    return
                sub = etat_modele(s, lang)
                write_state(step, lang, pct=round((k + (sub.get("pct", 0) or 0) / 100) / len(ms) * 100))
                time.sleep(1.5)
            sub = etat_modele(s, lang)
            if p.returncode != 0 or sub.get("status") == "error":
                liste[k]["status"] = "error"
                raise RuntimeError(f"« {s['name']} » a échoué : {sub.get('error') or 'code ' + str(p.returncode)}")
            liste[k].update(status="done", acc=(sub.get("metrics") or {}).get("acc"))
            write_state(step, lang, models=liste, pct=round((k + 1) / len(ms) * 100))
        write_state(step, lang, status="done", phase="terminé", pct=100, models=liste)
        log("Architecture entraînée.")
    except Exception as e:  # noqa: BLE001
        log(f"ERREUR : {e}")
        write_state(step, lang, status="error", error=str(e), models=liste)
        sys.exit(1)


if __name__ == "__main__":
    main()
