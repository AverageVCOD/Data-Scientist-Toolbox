"""Relecture à la main des annotations (appelé par server.py, sans dépendance externe).

  revue.py liste    --langue fr [--n 12] [--decalage 0]   -> JSON {items, stats}
  revue.py corriger --langue fr --json <base64>           -> applique des corrections, JSON {stats}
Fichiers : data/annot/<l>/annot.jsonl (étiquettes), work/sample.jsonl (textes), work/corrections.json
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rep(langue):
    d = ROOT / "data" / "annot" / langue
    return d, d / "work" / "corrections.json"


def lire_corr(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def stats(corr):
    n = len(corr)
    ok = sum(1 for c in corr.values() if c.get("ok"))
    return {"reviewed": n, "ok": ok, "corrected": n - ok}


def liste(a):
    d, cpath = rep(a.langue)
    corr = lire_corr(cpath)
    fich = d / "annot.jsonl"
    if not fich.exists():
        return {"items": [], "total": 0, "stats": stats(corr)}
    rows = []
    with open(fich, encoding="utf-8") as fh:
        for line in fh:
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    rows.sort(key=lambda r: hashlib.md5(f"rev:{r['id']}".encode()).hexdigest())
    # les textes déjà relus passent en dernier : la série suivante apporte du nouveau
    rows.sort(key=lambda r: str(r["id"]) in corr)
    pick = rows[a.decalage:a.decalage + a.n]
    want = {str(r["id"]): r for r in pick}
    textes = {}
    with open(d / "work" / "sample.jsonl", encoding="utf-8") as fh:
        for line in fh:
            if len(textes) == len(want):
                break
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if str(r["id"]) in want:
                textes[str(r["id"])] = r["text"]
    items = []
    for r in pick:
        i = str(r["id"])
        axes = [k for k in r if k not in ("id", "words", "side") and not k.startswith("conf_")]
        items.append({"id": i, "text": textes.get(i, "")[:2500], "side": bool(r.get("side")),
                      "labels": {k: r[k] for k in axes}, "conf": {k: r.get("conf_" + k) for k in axes},
                      "done": corr.get(i)})
    return {"items": items, "total": len(rows), "stats": stats(corr)}


def corriger(a):
    d, cpath = rep(a.langue)
    new = json.loads(base64.b64decode(a.json).decode("utf-8"))
    corr = lire_corr(cpath)
    for i, c in new.items():
        corr[str(i)] = {"ok": bool(c.get("ok")), "lab": c.get("lab", {}), "text": str(c.get("text", ""))[:600]}
    cpath.parent.mkdir(parents=True, exist_ok=True)
    tmp = cpath.with_suffix(".tmp")
    tmp.write_text(json.dumps(corr, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, cpath)
    fich = d / "annot.jsonl"
    if fich.exists():
        out = d / "annot.tmp"
        with open(fich, encoding="utf-8") as src, open(out, "w", encoding="utf-8") as dst:
            for line in src:
                try:
                    r = json.loads(line)
                except ValueError:
                    dst.write(line)
                    continue
                c = corr.get(str(r.get("id")))
                if c:
                    for k, v in c["lab"].items():
                        r[k] = v
                        r["conf_" + k] = 1.0
                    r["side"] = False
                dst.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(out, fich)
    return {"stats": stats(corr)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["liste", "corriger"])
    p.add_argument("--langue", default="fr")
    p.add_argument("--n", type=int, default=12)
    p.add_argument("--decalage", type=int, default=0)
    p.add_argument("--json", default="")
    a = p.parse_args()
    print(json.dumps(liste(a) if a.action == "liste" else corriger(a), ensure_ascii=False))


if __name__ == "__main__":
    main()
