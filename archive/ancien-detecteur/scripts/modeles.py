"""Télécharge les modèles de langage choisis (Ollama) et supprime ceux qui ne le sont plus.

Paramètre --plan (JSON) : {"keep": [{"id", "tag", "prefer": "q8"|"q4"}], "catalogue": [{"id", "tag"}]}
  * keep      : modèles à avoir (annotateurs de la page 2 + générateurs de la page 3) ;
  * catalogue : tous les modèles connus de DST : seuls ceux-là peuvent être supprimés (jamais un modèle
                que tu aurais installé toi-même).
Précision « automatique avec repli » : si prefer = q8, on essaie les tags 8 bits, puis le tag par défaut (4 bits).
État : state/models_all.json
"""
import argparse
import json
import sys

import llm
from common import Stop, log, write_state


def run(plan):
    keep, cat = plan["keep"], plan["catalogue"]
    have = llm.installed()
    items = [{"id": k["id"], "tag": k["tag"], "status": "waiting", "pct": 0, "used": ""} for k in keep]
    keep_tags = [k["tag"] for k in keep]
    extra = [n for n in have if any(llm.matches(n, c["tag"]) for c in cat)
             and not any(llm.matches(n, t) for t in keep_tags)]
    write_state("models", "all", status="running", pct=0, items=items, deleted=[], error="")
    log(f"{len(keep)} modèle(s) voulu(s), {len(extra)} à supprimer.")

    for i, (k, it) in enumerate(zip(keep, items)):
        if Stop.flag:
            return write_state("models", "all", status="stopped")
        present = [n for n in have if llm.matches(n, k["tag"])]
        if present:
            it.update(status="done", pct=100, used=present[0])
            log(f"{k['tag']} : déjà présent ({present[0]}).")
        else:
            it["status"] = "pulling"
            write_state("models", "all", items=items)
            last = [None]
            def prog(status, pct, total, it=it):
                it["pct"] = pct
                if pct != last[0] and pct % 5 == 0:
                    last[0] = pct
                    log(f"  {it['used']} {pct} %")
                    write_state("models", "all", items=items)
            err = ""
            for cand in llm.candidates(k["tag"], k.get("prefer", "q4")):
                it["used"] = cand
                log(f"Téléchargement de {cand}…")
                try:
                    llm.pull(cand, prog, lambda: Stop.flag)
                    it.update(status="done", pct=100)
                    break
                except llm.OllamaError as e:
                    err = str(e)
                    if Stop.flag:
                        return write_state("models", "all", status="stopped", items=items)
                    log(f"  indisponible ({err[:90]})" + (" → essai suivant" if cand != k["tag"] else ""))
            else:
                it.update(status="error", error=err)
        write_state("models", "all", items=items, pct=int((i + 1) / max(1, len(keep) + len(extra)) * 100))

    deleted = []
    for j, n in enumerate(extra):
        log(f"Suppression de {n}…")
        try:
            llm.delete(n)
            deleted.append(n)
        except llm.OllamaError as e:
            log(f"  échec : {e}")
        write_state("models", "all", deleted=deleted, pct=int((len(keep) + j + 1) / (len(keep) + len(extra)) * 100))
    bad = [i for i in items if i["status"] == "error"]
    write_state("models", "all", status="error" if bad else "done", pct=100, items=items, deleted=deleted,
                error=("; ".join(f"{i['tag']} : {i.get('error', '')[:120]}" for i in bad)))
    log("Terminé ✓" if not bad else f"{len(bad)} échec(s).")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--plan", required=True)
    a = p.parse_args()
    Stop.install()
    try:
        run(json.loads(a.plan))
    except Exception as e:
        log(f"ERREUR : {e}")
        write_state("models", "all", status="error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
