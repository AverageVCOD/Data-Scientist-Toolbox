"""Étape 2 : étiquette les textes humains avec un ou deux LLM (Ollama).

Entrée  : data/humain/<langue>/*.jsonl  (id, text)
Sorties : data/annot/<langue>/annot.jsonl   une ligne par texte retenu :
              id, <axe>: classe (une clé par axe), conf_<axe>: confiance 0-1, words, side (mis de côté)
          data/annot/<langue>/work/        fichiers de travail (échantillon, passes de chaque modèle)
État    : state/annot_<langue>.json  (progression, dernier texte annoté, rapport final)

Principes (voir DECISIONS.md) :
  - échantillon tiré par hachage de l'id + graine : reproductible, sans tout charger en mémoire (D28) ;
  - sortie JSON contrainte par un schéma (une classe parmi les classes de l'axe + « autre ») ;
  - confiance = probabilité du mot choisi, lue dans les logprobs d'Ollama (D20) ;
  - 2 modèles = double annotation : une classe n'est gardée que si les deux sont d'accord ;
  - aucune correction automatique des « étiquettes incohérentes » (D27) ;
  - reprise automatique : chaque passe écrit ligne par ligne, on repart après le dernier texte fait.
"""
import argparse
import glob
import hashlib
import json
import math
import re
import statistics
import sys
import time
from pathlib import Path

import llm
from common import ROOT, Stop, log, write_state

MAX_CHARS = 3000                       # le texte est tronqué avant d'être envoyé au modèle
BINS = [(0, 50), (50, 100), (100, 200), (200, 400), (400, 800), (800, 10 ** 9)]
BIN_LAB = ["< 50", "50-100", "100-200", "200-400", "400-800", "> 800"]
TAG = re.compile(r"<[^>]+>")
URLS = re.compile(r"https?://\S+|www\.\S+|\S+@\S+\.\S+")


def h01(s):
    """Nombre pseudo-aléatoire stable dans [0, 1[ à partir d'une chaîne."""
    return int(hashlib.md5(s.encode()).hexdigest()[:12], 16) / 16 ** 12


def lire_humains(langue):
    for f in sorted(glob.glob(str(ROOT / "data" / "humain" / langue / "*.jsonl"))):
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue


def prefiltre_ok(text, opts, vus):
    if "dup" in opts:
        k = hashlib.md5(text.strip().lower().encode()).digest()
        if k in vus:
            return False
        vus.add(k)
    if "len" in opts and len(text.split()) < 10:
        return False
    if "html" in opts and (len(TAG.sub(" ", URLS.sub(" ", text)).split()) < 10 or len(TAG.findall(text)) > 20):
        return False
    return True


def constituer_echantillon(a, work):
    """Écrit work/sample.jsonl (id, text, words). Réutilise le fichier si les paramètres n'ont pas changé."""
    sig = json.dumps([a.fraction, a.max, a.graine, sorted(a.prefiltre)])
    sample, meta = work / "sample.jsonl", work / "sample.sig"
    if sample.exists() and meta.exists() and meta.read_text() == sig:
        return
    log("Constitution de l'échantillon…")
    vus, lus, gardes = set(), 0, 0
    tmp = work / "sample.tmp"
    with open(tmp, "w", encoding="utf-8") as out:
        for row in lire_humains(a.langue):
            if Stop.flag:
                raise KeyboardInterrupt
            lus += 1
            text = row.get("text") or ""
            if a.fraction < 1 and h01(f"{a.graine}:{row.get('id')}") >= a.fraction:
                continue
            if not prefiltre_ok(text, a.prefiltre, vus):
                continue
            out.write(json.dumps({"id": row.get("id"), "text": text, "words": len(text.split())},
                                 ensure_ascii=False) + "\n")
            gardes += 1
            if a.max and gardes >= a.max:
                break
            if lus % 50000 == 0:
                write_state("annot", a.langue, status="running", phase="echantillon", read=lus, kept=gardes)
    tmp.replace(sample)
    meta.write_text(sig)
    for old in work.glob("pass_*.jsonl"):   # un nouvel échantillon rend les anciennes passes invalides
        old.unlink()
    log(f"Échantillon : {gardes:,} textes retenus sur {lus:,} lus.")


def exemples_corriges(work, axes):
    """D34 : jusqu'à 6 textes corrigés à la main, ajoutés à la consigne comme exemples."""
    try:
        corr = json.loads((work / "corrections.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    ids = [x["id"] for x in axes]
    ex = [c for c in corr.values() if not c.get("ok") and c.get("text") and all(i in c["lab"] for i in ids)]
    if not ex:
        return ""
    lignes = ["Exemples corrigés par un humain :"]
    for c in ex[:6]:
        lignes.append(f'Texte : "{c["text"][:400]}"\n=> ' + json.dumps({i: c["lab"][i] for i in ids}, ensure_ascii=False))
    return "\n".join(lignes)


def schema(axes):
    props = {x["id"]: {"type": "string", "enum": list(x["classes"]) + (["autre"] if x.get("other", True) else [])}
             for x in axes}
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def consigne(axes, text, extra):
    champs = "\n".join(
        f"- {x['id']} ({x['label']}) : {' | '.join(list(x['classes']) + (['autre'] if x.get('other', True) else []))}"
        for x in axes)
    return ("Tu es un annotateur de textes. Lis le texte, puis réponds uniquement par un objet JSON "
            f"avec un champ par critère :\n{champs}\n"
            + ("Si aucune classe ne convient, réponds \"autre\" (uniquement pour les critères qui l'autorisent)."
               if any(x.get("other", True) for x in axes) else "Choisis toujours la classe la plus proche.")
            + f"{extra}\n\nTexte :\n\"\"\"\n{text[:MAX_CHARS]}\n\"\"\"")


def confiances(rep, axes):
    """Confiance par axe = produit des probabilités des jetons de la valeur choisie. {} si pas de logprobs."""
    lp = rep.get("logprobs")
    if not lp:
        return {}
    toks, pos, texte = [], 0, ""
    for t in lp:
        tok = t.get("token", "")
        toks.append((pos, pos + len(tok), t.get("logprob", 0.0)))
        texte += tok
        pos += len(tok)
    out = {}
    for x in axes:
        m = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % re.escape(x["id"]), texte)
        if not m:
            continue
        s, e = m.span(1)
        out[x["id"]] = round(math.exp(sum(w for a, b, w in toks if a < e and b > s)), 4)
    return out


def annoter(name, axes, text, extra, fmt):
    body = {"model": name, "prompt": consigne(axes, text, extra), "stream": False, "think": False,
            "format": fmt, "logprobs": True, "options": {"temperature": 0, "num_predict": 160}}
    rep = llm.call("/api/generate", body, timeout=900)
    try:
        lab = json.loads(rep.get("response", "{}"))
    except ValueError:
        lab = {}
    return lab, confiances(rep, axes)


def passe(a, work, name, k, axes, total, etat):
    """Une passe d'annotation avec un modèle. Reprend là où le fichier s'arrête. Retourne {id: (lab, conf)}."""
    fich = work / f"pass_{k}.jsonl"
    faits = {}
    if fich.exists():
        with open(fich, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    faits[r["id"]] = r
                except (ValueError, KeyError):
                    break
    fmt, extra = schema(axes), (f"\n\n{a.exemples}" if a.exemples else "")
    t0, n0 = time.time(), len(faits)
    with open(fich, "a", encoding="utf-8") as out, open(work / "sample.jsonl", encoding="utf-8") as src:
        for i, line in enumerate(src):
            if Stop.flag:
                raise KeyboardInterrupt
            row = json.loads(line)
            if row["id"] in faits:
                continue
            lab, conf = annoter(name, axes, row["text"], extra, fmt)
            rec = {"id": row["id"], "lab": lab, "conf": conf}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            faits[row["id"]] = rec
            etat["done"] = len(faits) + k * total
            fait = len(faits) - n0
            write_state("annot", a.langue, status="running", phase="annotation", model=name,
                        pass_index=k, done=etat["done"], total=total * etat["passes"],
                        pct=round(etat["done"] / (total * etat["passes"]) * 100, 1),
                        speed=round(fait / max(1e-6, time.time() - t0), 3),
                        last={"text": row["text"][:600], "model": name, "lab": lab, "conf": conf})
            if fait % 25 == 0:
                log(f"{name} : {len(faits):,} / {total:,} textes")
    return faits


def fusion(a, work, axes, passes, total):
    """Écrit annot.jsonl + rapport. Double annotation : accord obligatoire pour garder la classe."""
    out_dir = work.parent
    try:
        corr = json.loads((work / "corrections.json").read_text(encoding="utf-8"))
    except Exception:
        corr = {}
    stats = {x["id"]: {} for x in axes}
    lens, alens, side, accord, nconf, sconf, autre = [], [], 0, [0, 0], 0, 0.0, 0
    seuil = a.confiance
    with open(work / "sample.jsonl", encoding="utf-8") as src, \
            open(out_dir / "annot.tmp", "w", encoding="utf-8") as out:
        for line in src:
            row = json.loads(line)
            recs = [p.get(row["id"]) for p in passes]
            if any(r is None for r in recs):
                continue
            rec = {"id": row["id"], "words": row["words"], "side": False}
            for x in axes:
                vals = [r["lab"].get(x["id"]) for r in recs]
                confs = [r["conf"].get(x["id"]) for r in recs if r["conf"].get(x["id"]) is not None]
                v = vals[0]
                if len(passes) > 1:
                    accord[1] += 1
                    accord[0] += vals[0] == vals[1]
                    if vals[0] != vals[1]:
                        v = None
                c = min(confs) if confs else None
                if c is not None:
                    nconf += 1
                    sconf += c
                if v is None or v == "autre" or (c is not None and c < seuil and a.hesitation == "drop"):
                    rec["side"] = True
                if str(row["id"]) in corr and x["id"] in corr[str(row["id"])]["lab"]:   # D33 : la main prime
                    v, c = corr[str(row["id"])]["lab"][x["id"]], 1.0
                    rec["side"] = False
                rec[x["id"]] = v
                rec["conf_" + x["id"]] = c
            autre += any(rec[x["id"]] == "autre" for x in axes)
            side += rec["side"]
            alens.append(row["words"])      # longueur : TOUS les textes analysés (pas de biais)
            if not rec["side"]:
                for x in axes:
                    stats[x["id"]][rec[x["id"]]] = stats[x["id"]].get(rec[x["id"]], 0) + 1
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (out_dir / "annot.tmp").replace(out_dir / "annot.jsonl")
    lens = alens
    n = len(alens)
    hist = [sum(1 for w in lens if lo <= w < hi) for lo, hi in BINS]
    rapport = {
        "n": n, "kept": n - side, "side": side, "autre": autre,
        "dist": {k: {c: v / max(1, sum(d.values())) for c, v in d.items()} for k, d in stats.items()},
        "len": {"bins": BIN_LAB, "share": [h / max(1, len(lens)) for h in hist],
                "mean": round(statistics.mean(lens)) if lens else 0,
                "median": round(statistics.median(lens)) if lens else 0},
        "agree": round(accord[0] / accord[1], 4) if accord[1] else None,
        "conf_mean": round(sconf / nconf, 4) if nconf else None,
        "logprobs": nconf > 0, "models": a.names, "axes": [x["id"] for x in axes],
        "axes_def": [[x["id"], x["classes"]] for x in axes], "seuil": seuil, "hesitation": a.hesitation,
    }
    return rapport


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--langue", default="fr")
    p.add_argument("--modeles", nargs="+", required=True, help="id=nom_installé (1 ou 2)")
    p.add_argument("--axes", required=True, help='JSON [{"id","label","classes":[…]}]')
    p.add_argument("--fraction", type=float, default=1.0, help="proportion des textes tirés (0-1)")
    p.add_argument("--max", type=int, default=0, help="nombre maximal de textes (0 = pas de limite)")
    p.add_argument("--graine", type=int, default=42)
    p.add_argument("--prefiltre", nargs="*", default=["dup", "len", "html"])
    p.add_argument("--confiance", type=float, default=0.7)
    p.add_argument("--hesitation", choices=["drop", "best"], default="drop")
    p.add_argument("--fusion-seule", action="store_true", help="recalcule annot.jsonl et le rapport sans annoter")
    p.add_argument("--exemples", default="", help="exemples corrigés à la main, ajoutés à la consigne")
    a = p.parse_args()
    a.names = [m.split("=", 1)[1] for m in a.modeles]
    axes = json.loads(a.axes)
    Stop.install()
    work = ROOT / "data" / "annot" / a.langue / "work"
    work.mkdir(parents=True, exist_ok=True)
    if not a.fusion_seule:
        write_state("annot", a.langue, status="running", phase="echantillon", error=None, last=None,
                    done=0, pct=0, report=None)
    try:
        if a.fusion_seule:
            passes = []
            for k in range(len(a.names)):
                faits = {}
                with open(work / f"pass_{k}.jsonl", encoding="utf-8") as fh:
                    for line in fh:
                        r = json.loads(line)
                        faits[r["id"]] = r
                passes.append(faits)
            total = len(passes[0])
            rapport = fusion(a, work, axes, passes, total)
            write_state("annot", a.langue, report=rapport)
            return
        constituer_echantillon(a, work)
        total = sum(1 for _ in open(work / "sample.jsonl", encoding="utf-8"))
        if not total:
            raise RuntimeError("Aucun texte à annoter (pas de textes humains, ou filtres trop stricts).")
        a.exemples = a.exemples or exemples_corriges(work, axes)
        if a.exemples:
            log("Des exemples corrigés à la main sont ajoutés à la consigne.")
        sig = hashlib.md5(json.dumps([axes, a.names, a.exemples], sort_keys=True).encode()).hexdigest()
        sigf = work / "pass.sig"
        if not sigf.exists() or sigf.read_text() != sig:   # consigne, étiquettes ou modèles changés : on repart
            for old in work.glob("pass_*.jsonl"):
                old.unlink()
            sigf.write_text(sig)
        etat = {"passes": len(a.names), "done": 0}
        passes = []
        for k, name in enumerate(a.names):
            log(f"Passe {k + 1}/{len(a.names)} avec {name}")
            passes.append(passe(a, work, name, k, axes, total, etat))
        rapport = fusion(a, work, axes, passes, total)
        if not rapport["logprobs"] and a.hesitation == "drop":
            log("⚠ Cette version d'Ollama ne fournit pas les probabilités : seuil de confiance ignoré.")
        write_state("annot", a.langue, status="done", phase="fini", pct=100, report=rapport, total=total,
                    done=total * len(a.names))
        log(f"Terminé ✓ ({rapport['kept']:,} textes gardés, {rapport['side']:,} mis de côté)")
    except KeyboardInterrupt:
        write_state("annot", a.langue, status="stopped")
        log("Arrêté : la reprise continuera où il s'est arrêté.")
    except Exception as e:
        log(f"ERREUR : {e}")
        write_state("annot", a.langue, status="error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
