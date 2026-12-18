"""Compare les textes humains et IA d'une langue (panneau « Comparer humains et IA » de la page 4) — chiffres RÉELS.

  comparerHumainIA.py --langue fr --source brut|final [--generateur <id>] [--axes id1 id2 ...]
brut  : humains = data/annot/<l>/annot.jsonl (textes annotés non « mis de côté »), IA = data/ia/<l>/*.jsonl
        -> répartition par étiquette (axes) et par longueur. Rien n'est inventé ni échantillonné.
final : jeu préparé data/final/<l>/{train,val,test}.parquet (échantillon ≤ 200 000 textes) -> colonnes type/ton si
        présentes, longueur, et pour chaque variable le rang moyen (percentile, 0-100 %) des humains et des IA.
Sortie : JSON sur la sortie standard.
"""
import argparse
import json
import random

import numpy as np
import pandas as pd

from common import ROOT

EDGES = [50, 100, 200, 400, 800]
BINS = ["< 50 mots", "50–100", "100–200", "200–400", "400–800", "> 800"]


def tranche(w):
    return sum(1 for e in EDGES if w >= e)


def part(valeurs, classes=None):
    s = pd.Series(valeurs).dropna()
    s = s[s != ""]
    if classes:
        s = s[s.isin(classes)]
    if not len(s):
        return {}
    return (s.value_counts(normalize=True)).round(4).to_dict()


def brut(a):
    hum = [json.loads(x) for x in (ROOT / "data" / "annot" / a.langue / "annot.jsonl").read_text(encoding="utf-8").splitlines()
           if x.strip()] if (ROOT / "data" / "annot" / a.langue / "annot.jsonl").exists() else []
    hum = [r for r in hum if not r.get("side")]
    ia, gens = [], set()
    for f in sorted((ROOT / "data" / "ia" / a.langue).glob("*.jsonl")) if (ROOT / "data" / "ia" / a.langue).exists() else []:
        for x in f.read_text(encoding="utf-8").splitlines():
            if x.strip():
                r = json.loads(x)
                gens.add(r.get("generator", ""))
                if r.get("method") == "humanise":
                    continue            # réservé au test (D41)
                if not a.generateur or r.get("generator") == a.generateur:
                    ia.append(r)
    return hum, ia, sorted(g for g in gens if g)


def finale(a):
    import pyarrow.parquet as pq
    meta = json.loads((ROOT / "data" / "final" / a.langue / "meta.json").read_text(encoding="utf-8"))
    cols = meta.get("colonnes", {})
    allc = [c for v in cols.values() for c in v]
    parts = []
    rs = random.Random(1)
    for nom in ("train", "val", "test"):
        f = ROOT / "data" / "final" / a.langue / f"{nom}.parquet"
        if not f.exists():
            continue
        pf = pq.ParquetFile(f)
        names = set(pf.schema.names)
        want = [c for c in ["label", "text", "type", "ton", "generator", "method"] + allc if c in names]
        gr = list(range(pf.num_row_groups))
        rs.shuffle(gr)
        n = 0
        for g in gr:
            d = pf.read_row_group(g, columns=want).to_pandas()
            parts.append(d)
            n += len(d)
            if n >= 70000:
                break
    df = pd.concat(parts, ignore_index=True)
    if a.generateur and "generator" in df:
        df = df[(df.label == "human") | (df.generator == a.generateur)]
    gens = sorted(g for g in df.get("generator", pd.Series(dtype=str)).dropna().unique() if g)
    return df, cols, gens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--langue", default="fr")
    ap.add_argument("--source", default="brut")
    ap.add_argument("--generateur", default="")
    ap.add_argument("--axes", nargs="*", default=[])
    a = ap.parse_args()
    out = {"source": a.source, "axes": {}, "len": None, "fam": {}}
    if a.source == "brut":
        hum, ia, gens = brut(a)
        out.update(n_h=len(hum), n_ia=len(ia), gens=gens)
        for ax in a.axes:
            out["axes"][ax] = {"h": part([r.get(ax) for r in hum]), "ia": part([r.get(ax) for r in ia])}
        out["len"] = {"bins": BINS, "h": [0] * 6, "ia": [0] * 6}
        for k, rows in (("h", hum), ("ia", ia)):
            c = np.bincount([tranche(r.get("words", 0)) for r in rows], minlength=6) if rows else np.zeros(6)
            out["len"][k] = (c / max(1, c.sum())).round(4).tolist()
    else:
        df, cols, gens = finale(a)
        h, i = df[df.label == "human"], df[df.label != "human"]
        out.update(n_h=len(h), n_ia=len(i), gens=gens)
        for ax in a.axes:
            if ax in df:
                out["axes"][ax] = {"h": part(h[ax]), "ia": part(i[ax])}
        if "text" in df:
            w = df["text"].str.split().str.len().fillna(0).map(tranche)
            out["len"] = {"bins": BINS}
            for k, m in (("h", df.label == "human"), ("ia", df.label != "human")):
                c = np.bincount(w[m], minlength=6)
                out["len"][k] = (c / max(1, c.sum())).round(4).tolist()
        y = (df.label != "human").values
        for fam, cs in cols.items():
            lst = []
            for c in cs[:40]:
                if c in df:
                    r = df[c].rank(pct=True).values
                    lst.append({"col": c, "h": round(float(r[~y].mean()), 4), "ia": round(float(r[y].mean()), 4)})
            out["fam"][fam] = lst
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
