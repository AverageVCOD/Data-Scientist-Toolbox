"""Étape 3 : génère les textes IA (5 méthodes), le jeu « humanisé » et vérifie la conformité.

Entrées : data/annot/<langue>/annot.jsonl + work/sample.jsonl (textes humains annotés)
Sorties : data/ia/<langue>/<générateur>_<méthode>.jsonl  (id, text, pair_id, <axes>, generator, family, method)
          data/ia/<langue>/humanise_<générateur>.jsonl   (method = "humanise", + humanizer)
État    : state/ia_<langue>.json

Règles (DECISIONS.md) : D16 (un fichier par générateur/méthode, reprise auto), D36-D39 (même jeu
train/val/test que les sources, via common.split_key), D37 (sources = textes annotés non « side »),
D38 (humanisation par un autre modèle), D20 (annotation de conformité par logprobs).
Plan JSON (--plan) : voir `lire_plan`.
"""
import argparse
import json
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import llm
from annoterTextes import annoter, schema
from common import ROOT, Stop, log, split_key, write_state

POOL_MAX = 100_000          # textes humains sources gardés en mémoire
SPLIT_TRAIN, SPLIT_SEED = 70, 42
LANGUES = {"fr": "français", "en": "anglais", "es": "espagnol", "de": "allemand", "it": "italien"}
MIN_MOTS = 15


# ------------------------------------------------------------------ sources humaines
def charger_pool(langue, axes, types=None):
    d = ROOT / "data" / "annot" / langue
    labs = {}
    with open(d / "annot.jsonl", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("side") or any(r.get(x["id"]) in (None, "autre") for x in axes):
                continue
            labs[str(r["id"])] = {"words": r.get("words", 0), **{x["id"]: r[x["id"]] for x in axes}}
    if types and axes:   # types choisis à la main (page 3) : on ne garde que ces classes du 1er axe
        labs = {i: v for i, v in labs.items() if v[axes[0]["id"]] in types}
    ids = sorted(labs)
    if len(ids) > POOL_MAX:
        random.Random(1).shuffle(ids)
        ids = set(ids[:POOL_MAX])
    else:
        ids = set(ids)
    pool = {}
    with open(d / "work" / "sample.jsonl", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            i = str(r["id"])
            if i in ids:
                pool[i] = {"id": i, "text": r["text"], **labs[i]}
    if not pool:
        raise RuntimeError("Aucun texte humain annoté exploitable : lance d'abord l'annotation (page 2).")
    return pool


class Sources:
    """Tire des textes humains par jeu (train/val/test) et par classe d'axe."""

    def __init__(self, pool, axes):
        self.axes, self.pool = axes, pool
        self.by_split = defaultdict(list)
        self.by_split_cls = defaultdict(list)
        for i, r in sorted(pool.items()):
            sp = split_key(i, SPLIT_TRAIN, SPLIT_SEED)
            self.by_split[sp].append(i)
            if axes:
                self.by_split_cls[(sp, r[axes[0]["id"]])].append(i)
        self.splits = [s for s in ("train", "val", "test") if self.by_split[s]]
        self.dist = defaultdict(int)
        for r in pool.values():
            self.dist[tuple(r[x["id"]] for x in axes)] += 1

    def combo(self, rng):
        """Combinaison de classes tirée selon la répartition des textes humains."""
        ks = sorted(self.dist)
        return dict(zip([x["id"] for x in self.axes], rng.choices(ks, [self.dist[k] for k in ks])[0]))

    def un(self, rng, split=None):
        sp = split or rng.choice(self.splits)
        return self.pool[rng.choice(self.by_split[sp])]

    def trois(self, rng, meme_type):
        sp = rng.choice(self.splits)
        base = self.un(rng, sp)
        out = [base]
        a0 = self.axes[0]["id"] if self.axes else None
        liste = self.by_split_cls[(sp, base[a0])] if (meme_type and a0 and self.by_split_cls[(sp, base[a0])]) \
            else self.by_split[sp]
        while len(out) < 3:
            out.append(self.pool[rng.choice(liste)])
        return sp, out


def nom_id(base, k, split):
    """Identifiant unique dont le hachage tombe dans `split` (D39)."""
    s = 0
    while True:
        i = f"{base}_{k:07d}" + (f"s{s}" if s else "")
        if split_key(i, SPLIT_TRAIN, SPLIT_SEED) == split:
            return i
        s += 1


# ------------------------------------------------------------------ consignes
def decrire(lab, axes):
    return ", ".join(f"{x['label'].lower()} « {lab[x['id']]} »" for x in axes if lab.get(x["id"]))


def debut_m1(text):
    """Début humain donné au modèle : au plus 1/5 du texte (60 mots max). Le texte final = début + suite,
    et la suite IA doit faire au moins 3/4 du total (D39) pour ne pas trop biaiser l'exemple."""
    mots = text.split()
    return " ".join(mots[:max(8, min(60, len(mots) // 5))])


def consigne(methode, a, rng, srcs, lab, nb, langue):
    L = LANGUES.get(langue, langue)
    trois = "".join(f"<texte_{k + 1}>{s['text'][:1500]}</texte_{k + 1}>\n" for k, s in enumerate(srcs))
    regles = ("Règles : ne recopie aucune phrase des trois textes, ne les cite pas, pas de titre ni de "
              f"commentaire. Réponds uniquement par le texte, en {L}.")
    intro = ("Tu es un rédacteur. Voici trois textes écrits par des personnes réelles ; ils servent "
             "uniquement d'inspiration pour le style et les idées.\n" + trois)
    if methode == "m1":
        debut = debut_m1(srcs[0]["text"])
        return (f"Voici le début d'un texte écrit en {L} :\n\"\"\"{debut}\"\"\"\n"
                f"Écris la SUITE de ce texte (environ {max(MIN_MOTS, nb - len(debut.split()))} mots), dans le "
                f"même style. Ne répète pas le début, pas de commentaire. Réponds uniquement par la suite.")
    if methode == "m2":
        return (f"Écris un texte en {L} d'environ {nb} mots avec les caractéristiques suivantes : "
                f"{decrire(lab, a)}. Choisis librement le thème. Pas de titre ni de commentaire. "
                f"Réponds uniquement par le texte.")
    if methode == "m3":
        return (f"Réécris ce texte avec tes propres mots, en {L} : même fond, style différent, longueur "
                f"proche (environ {nb} mots). Pas de commentaire.\n\"\"\"{srcs[0]['text'][:3000]}\"\"\"")
    if methode == "m4":
        return (intro + f"Écris un NOUVEAU texte d'environ {nb} mots avec les caractéristiques suivantes : "
                f"{decrire(lab, a)}. Choisis librement le thème.\n" + regles)
    return (intro + f"Écris un NOUVEAU texte d'environ {nb} mots qui pourrait appartenir au même genre "
            "d'écrits. Choisis librement le type, le thème et le ton.\n" + regles)


def generer(model, methode, prompt, nb):
    s = model["samp"]["free" if methode in ("m5",) else "guided"]
    opts = {"temperature": s.get("temperature", 0.8), "top_p": s.get("top_p", 0.95),
            "top_k": s.get("top_k", 40), "num_predict": int(min(2000, max(80, nb * 2.4)))}
    rep = llm.call("/api/generate", {"model": model["name"], "prompt": prompt, "stream": False,
                                     "think": False, "options": opts}, timeout=1800)
    txt = re.sub(r"<think>.*?</think>", "", rep.get("response", ""), flags=re.S).strip().strip('"').strip()
    ev, dur = rep.get("eval_count", 0), rep.get("eval_duration", 0)
    return txt, ev, dur / 1e9


# ------------------------------------------------------------------ programme
def lire_plan(a):
    p = json.loads(a.plan)
    global SPLIT_TRAIN, SPLIT_SEED
    SPLIT_TRAIN = int((p.get("split") or {}).get("train", 70))
    SPLIT_SEED = int((p.get("split") or {}).get("seed", 42))
    p.setdefault("seed", 42)
    p.setdefault("mix_type", False)
    p.setdefault("length", True)
    p.setdefault("conformite", 300)
    return p


def compter(fich):
    try:
        with open(fich, encoding="utf-8") as fh:
            return sum(1 for _ in fh)
    except FileNotFoundError:
        return 0


def annoter_ia(annotateurs, model, axes, text):
    """Annote un texte IA : Qwen annote tout sauf ses propres textes (Gemma s'en charge) — D16."""
    fam = model["family"]
    ann = next((x for x in annotateurs if x["family"] != fam), annotateurs[0])
    return ann, annoter(ann["name"], axes, text, "", schema(axes))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--langue", default="fr")
    a = ap.parse_args()
    P = lire_plan(a)
    axes = P["axes"]
    Stop.install()
    out_dir = ROOT / "data" / "ia" / a.langue
    out_dir.mkdir(parents=True, exist_ok=True)
    cibles = []
    for m in P["models"]:
        for meth, part in P["methods"].items():
            n = round(P["total"] * m["share"] * part / 100)
            if n > 0:
                cibles.append((m, meth, n))
    grand = sum(n for _, _, n in cibles) + (P.get("humanise") or {}).get("n", 0)
    etat = {"status": "running", "phase": "generation", "error": None, "last": None, "report": None,
            "done": 0, "total": grand, "pct": 0, "per": {}, "tokens": 0, "secs": 0.0}
    write_state("ia", a.langue, **etat)
    try:
        pool = charger_pool(a.langue, axes, P.get("types"))
        src = Sources(pool, axes)
        log(f"{len(pool):,} textes humains sources ; {len(cibles)} combinaisons modèle × méthode.")
        mots_h = sorted(r["words"] for r in pool.values())
        for m, meth, n in cibles:
            fich = out_dir / f"{m['id']}_{meth}.jsonl"
            deja = compter(fich)
            key = f"{m['id']}|{meth}"
            etat["per"][key] = {"done": deja, "target": n}
            etat["done"] += deja
            with open(fich, "a", encoding="utf-8") as out:
                k = deja
                while k < n:
                    if Stop.flag:
                        raise KeyboardInterrupt
                    rng = random.Random(f"{P['seed']}|{m['id']}|{meth}|{k}")
                    if meth in ("m4", "m5"):
                        sp, srcs = src.trois(rng, not P["mix_type"])
                    else:
                        s1 = src.un(rng)
                        sp, srcs = split_key(s1["id"], SPLIT_TRAIN, SPLIT_SEED), [s1]
                    lab = src.combo(rng) if meth == "m2" else \
                        {x["id"]: srcs[0][x["id"]] for x in axes} if meth in ("m1", "m3", "m4") else {}
                    nb = srcs[0]["words"] if meth in ("m1", "m3") else (
                        rng.choice(mots_h) if P["length"] else 150)
                    if meth == "m2":     # m2 : l'IA invente, aucune source
                        srcs, sp = [], rng.choice(src.splits)
                    t0 = time.time()
                    txt, ev, dsec = "", 0, 0.0
                    for _ in range(3):   # jusqu'à 3 essais si la réponse est vide ou trop courte
                        txt, ev, dsec = generer(m, meth, consigne(meth, axes, rng, srcs, lab, nb, a.langue), nb)
                        if len(txt.split()) >= MIN_MOTS:
                            break
                    else:
                        k_skip = f"{key}|{k}"
                        log(f"⚠ réponse vide ou trop courte ({k_skip}), texte ignoré.")
                        etat["per"][key].setdefault("skipped", 0)
                        etat["per"][key]["skipped"] += 1
                        k += 1
                        continue
                    part_h = 0
                    if meth == "m1":    # texte final = début humain + suite IA (au moins 3/4 d'IA)
                        debut = debut_m1(srcs[0]["text"])
                        part_h = len(debut.split())
                        if len(txt.split()) < 3 * part_h:
                            log(f"⚠ suite trop courte ({key}|{k}) : texte ignoré (moins de 3/4 d'IA).")
                            etat["per"][key]["skipped"] = etat["per"][key].get("skipped", 0) + 1
                            k += 1
                            continue
                        txt = debut + " " + txt
                    rec = {"id": nom_id(f"ia_{m['id']}_{meth}", k, sp), "text": txt,
                           "pair_id": srcs[0]["id"] if meth in ("m1", "m3") else None,
                           "sources": [s["id"] for s in srcs], "generator": m["id"], "family": m["family"],
                           "method": meth, "words": len(txt.split()),
                           "human_words": part_h}
                    if meth == "m5":
                        ann, (lb, cf) = annoter_ia(P["annotators"], m, axes, txt)
                        rec["annotator"] = ann["name"]
                        rec.update({x["id"]: lb.get(x["id"]) for x in axes})
                        rec["side"] = any(rec[x["id"]] in (None, "autre") for x in axes)
                    else:
                        rec.update(lab)
                    out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    out.flush()
                    k += 1
                    etat["done"] += 1
                    etat["tokens"] += ev
                    etat["secs"] += dsec or (time.time() - t0)
                    etat["per"][key]["done"] = k
                    etat.update(pct=round(etat["done"] / max(1, grand) * 100, 1), last={
                        "text": txt[:700], "generator": m["id"], "method": meth, "lab": lab},
                        speed=round(etat["tokens"] / max(1e-6, etat["secs"]), 2))
                    write_state("ia", a.langue, **etat)
                    if k % 20 == 0:
                        log(f"{m['id']} · {meth} : {k:,} / {n:,}")
        # --- jeu humanisé : un AUTRE modèle réécrit des textes IA déjà produits (D38)
        H = P.get("humanise")
        if H and H.get("n"):
            humaniser(a, P, axes, out_dir, etat, H)
        # --- conformité : ré-annotation d'un échantillon
        etat["phase"] = "conformite"
        write_state("ia", a.langue, phase="conformite")
        rapport = conformite(a, P, axes, out_dir, cibles, etat)
        write_state("ia", a.langue, status="done", phase="fini", pct=100, report=rapport)
        log("Terminé ✓")
    except KeyboardInterrupt:
        write_state("ia", a.langue, status="stopped")
        log("Arrêté : la reprise continuera où il s'est arrêté.")
    except Exception as e:
        log(f"ERREUR : {e}")
        write_state("ia", a.langue, status="error", error=str(e))
        sys.exit(1)


PROMPT_HUM = ("Réécris ce texte comme l'écrirait une personne ordinaire : tournures simples, légères "
              "irrégularités naturelles, sans changer le sens ni la longueur. Pas de commentaire, "
              "réponds uniquement par le texte.\n\"\"\"{texte}\"\"\"")


def humaniser(a, P, axes, out_dir, etat, H):
    etat["phase"] = "humanisation"
    write_state("ia", a.langue, phase="humanisation")
    fich = out_dir / f"humanise_{H['model_id']}.jsonl"
    deja, faits = compter(fich), set()
    if deja:
        with open(fich, encoding="utf-8") as fh:
            faits = {json.loads(line)["pair_id"] for line in fh}
    candidats = []
    for f in sorted(out_dir.glob("*.jsonl")):
        if f.name.startswith("humanise_") or f.stem.endswith(("_m3",)):
            continue
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if r["generator"] != H["model_id"] and not r.get("side"):
                    candidats.append(r)
    random.Random(P["seed"]).shuffle(candidats)
    cand = candidats[:H["n"]]
    if not cand:
        log("⚠ Aucun texte IA à humaniser (le modèle humaniseur doit différer du générateur).")
        return
    with open(fich, "a", encoding="utf-8") as out:
        for r in cand:
            if Stop.flag:
                raise KeyboardInterrupt
            if r["id"] in faits:
                continue
            rep = llm.call("/api/generate", {"model": H["model"], "prompt": PROMPT_HUM.format(texte=r["text"]),
                                             "stream": False, "think": False,
                                             "options": {"temperature": 0.7, "top_p": 0.9,
                                                         "num_predict": int(max(80, r["words"] * 2.4))}},
                           timeout=1800)
            txt = re.sub(r"<think>.*?</think>", "", rep.get("response", ""), flags=re.S).strip().strip('"')
            if len(txt.split()) < MIN_MOTS:
                continue
            h = dict(r, text=txt, method="humanise", humanizer=H["model_id"], pair_id=r["id"],
                     id=nom_id(f"ia_hum_{H['model_id']}", len(faits), split_key(r["id"], SPLIT_TRAIN, SPLIT_SEED)),
                     words=len(txt.split()))
            out.write(json.dumps(h, ensure_ascii=False) + "\n")
            out.flush()
            faits.add(r["id"])
            etat["done"] += 1
            etat["pct"] = round(etat["done"] / max(1, etat["total"]) * 100, 1)
            etat["last"] = {"text": txt[:700], "generator": H["model_id"], "method": "humanise", "lab": {}}
            write_state("ia", a.langue, **{k: etat[k] for k in ("done", "pct", "last")})


def conformite(a, P, axes, out_dir, cibles, etat):
    """Ré-annote un échantillon des textes IA et compare « demandé » (consigne) et « détecté » (annotateur)."""
    rng = random.Random(P["seed"] + 7)
    modeles = {m["id"]: m for m in P["models"]}
    mat = {x["id"]: defaultdict(lambda: defaultdict(int)) for x in axes}
    n_ok, n_tot, gap, mots = 0, 0, [0, 0], defaultdict(list)
    ann_names = set()
    for f in sorted(out_dir.glob("*.jsonl")):
        if f.name.startswith("humanise_"):
            continue
        with open(f, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh]
        if not rows:
            continue
        mots[rows[0]["method"]] += [r["words"] for r in rows]
        if rows[0]["method"] == "m5":      # déjà annotés à la génération : rien à comparer
            continue
        part = rng.sample(rows, min(len(rows), max(1, P["conformite"] // max(1, len(cibles)))))
        for r in part:
            if Stop.flag:
                raise KeyboardInterrupt
            ann, (lb, cf) = annoter_ia(P["annotators"], modeles[r["generator"]], axes, r["text"])
            ann_names.add(ann["name"])
            for x in axes:
                d = lb.get(x["id"])
                mat[x["id"]][r[x["id"]]][d] += 1
                n_tot += 1
                n_ok += d == r[x["id"]]
    return {
        "n": n_tot, "agree": round(n_ok / n_tot, 4) if n_tot else None, "annotators": sorted(ann_names),
        "matrix": {k: {r: dict(d) for r, d in v.items()} for k, v in mat.items()},
        "words": {k: round(sum(v) / len(v)) for k, v in mots.items() if v},
        "per": etat["per"], "tokens_per_s": etat.get("speed"), "axes": [x["id"] for x in axes],
    }


if __name__ == "__main__":
    main()
