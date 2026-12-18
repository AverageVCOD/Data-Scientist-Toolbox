"""Mesure la vitesse réelle des modèles installés (jetons/s) et leur placement mémoire (GPU / RAM).

Paramètre --modeles : liste de « id=nom_installé ». Pour chaque modèle : un tour d'échauffement (charge le modèle),
puis un tour mesuré de 128 jetons ; la part de GPU vient de `ollama ps` (size_vram / size).
État : state/bench_all.json  {status, items: {id: {status, tps, load_s, size, vram_pct}}}
"""
import argparse
import sys

import llm
from common import Stop, log, write_state

PROMPT = ("Écris un paragraphe de cinq phrases, dans le style d'un message de forum, "
          "sur les avantages et les inconvénients du télétravail.")


def tour(name, n):
    return llm.call("/api/generate", {"model": name, "prompt": PROMPT, "stream": False, "think": False,
                                      "options": {"temperature": 0, "num_predict": n}}, timeout=1800)


def run(pairs):
    items = {i: {"status": "waiting"} for i, _ in pairs}
    write_state("bench", "all", status="running", items=items, pct=0)
    for n, (mid, name) in enumerate(pairs):
        if Stop.flag:
            return write_state("bench", "all", status="stopped")
        items[mid]["status"] = "running"
        write_state("bench", "all", items=items)
        log(f"Mesure de {name}…")
        try:
            w = tour(name, 16)  # échauffement : charge le modèle en mémoire
            r = tour(name, 128)
            ps = [m for m in llm.running() if m.get("name") == name or m.get("model") == name]
            size, vram = (ps[0].get("size", 0), ps[0].get("size_vram", 0)) if ps else (0, 0)
            tps = r["eval_count"] / (r["eval_duration"] / 1e9) if r.get("eval_duration") else 0
            items[mid] = {"status": "done", "tps": round(tps, 2), "load_s": round(w.get("load_duration", 0) / 1e9, 1),
                          "size": size, "vram_pct": round(vram / size * 100) if size else 0}
            log(f"  {tps:.1f} jetons/s · {size / 1e9:.1f} Go en mémoire dont {items[mid]['vram_pct']} % sur le GPU")
            llm.call("/api/generate", {"model": name, "keep_alive": 0}, timeout=60)  # libère la mémoire
        except Exception as e:
            items[mid] = {"status": "error", "error": str(e)[:200]}
            log(f"  échec : {e}")
        write_state("bench", "all", items=items, pct=int((n + 1) / len(pairs) * 100))
    write_state("bench", "all", status="done", pct=100, items=items)
    log("Terminé ✓")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modeles", nargs="+", required=True)
    a = p.parse_args()
    Stop.install()
    try:
        run([x.split("=", 1) for x in a.modeles])
    except Exception as e:
        log(f"ERREUR : {e}")
        write_state("bench", "all", status="error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
