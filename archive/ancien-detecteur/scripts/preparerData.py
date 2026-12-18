"""Prépare le corpus : nettoie, équilibre, découpe (train/val/test) et calcule les caractéristiques.

Version « par lots » : le script ne charge JAMAIS tout le corpus en mémoire (10 Go de texte par langue
sur une machine de 28 Go de RAM). Trois passes :
  1. nettoyage lot par lot (un lot = un fichier .jsonl) ; les textes gardés sont écrits dans un
     dossier temporaire, et seules les « métadonnées » (sans le texte) restent en mémoire ;
  2. équilibrage et découpage, calculés sur les seules métadonnées (léger) ;
  3. relecture des lots gardés : calcul des caractéristiques (spaCy, plusieurs processus) puis
     écriture directe des fichiers finaux.

Entrées (jsonl, une ligne = un texte) :
  data/humain/<langue>/*.jsonl : id, text                         (étape 1)
  data/annot/<langue>/*.jsonl  : id, type, ton                    (étape 2, optionnel, jointure sur id)
  data/ia/<langue>/*.jsonl     : id, text, pair_id (id du texte humain réécrit), type, ton, generator,
                                 family, method, source_text (optionnel)         (étape 3)
Sorties : data/final/<langue>/{train,val,test,test_heldout}.parquet + meta.json
Remarque : les textes humains non annotés ont type = ton = « inconnu » ; l'équilibrage par type et ton
écarte alors les groupes sans partenaire IA (un avertissement le signale).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import unicodedata

import numpy as np
import pandas as pd

from common import ROOT, Stop, log, split_key, write_state

ALL_OPS = ["dup", "near", "len", "lang", "copy", "html", "char", "balType", "balTot"]
ROW_OPS = ["dup", "near", "len", "lang", "copy", "html", "char"]   # opérations appliquées lot par lot
HUMANISE = "humanise"        # valeur de `method` du jeu « IA humanisée » (étape 3)
FIXES = ["generator", "family", "method"]
AXES = ["type", "ton"]          # étiquettes d'annotation conservées dans le jeu final (--axes, D69)
META = AXES + FIXES             # recalculée au démarrage (main) : étiquettes puis colonnes fixes
BAL = ["type", "ton"]           # étiquettes utilisées pour l'équilibrage par groupe (--bal-axes)
CHUNK = 20_000               # lignes lues à la fois dans un fichier
BATCH_FEAT = 2_000           # textes par lot pour les caractéristiques


# ------------------------------------------------------------------ lecture
def files_of(pattern):
    return sorted(glob.glob(str(ROOT / pattern)))


def load_annot(lang) -> dict:
    """id du texte humain -> (valeur de chaque étiquette de AXES). Petit (échantillon annoté), donc gardé en mémoire."""
    ann = {}
    for f in files_of(f"data/annot/{lang}/*.jsonl"):
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("side"):   # étiquette incertaine : le texte reste, mais sans étiquette
                    continue
                ann[str(r.get("id"))] = tuple(r.get(ax) for ax in AXES)
    return ann


def chunks(lang, ann):
    """Génère (DataFrame normalisé, taille approximative en octets) pour chaque lot de 20 000 lignes."""
    for label, pat in (("human", f"data/humain/{lang}/*.jsonl"), ("ia", f"data/ia/{lang}/*.jsonl")):
        for f in files_of(pat):
            for df in pd.read_json(f, lines=True, chunksize=CHUNK, dtype=False, convert_dates=False):
                df = norm(df, label, ann)
                yield df, int(df.text.str.len().sum() * 1.1) + 1


def norm(df, label, ann) -> pd.DataFrame:
    df = df.copy()
    for c in ["id", "text", "pair_id", "source_text"] + META:
        if c not in df:
            df[c] = None
    df["text"] = df["text"].fillna("").astype(str)
    df["id"] = df["id"].map(lambda x: None if x is None or (isinstance(x, float) and x != x) else str(x))
    df["label"] = label
    if label == "human":
        t = df["id"].map(lambda i: ann.get(i, (None,) * len(AXES)))
        for k, ax in enumerate(AXES):
            df[ax] = [a[k] if a[k] else None for a in t]
    df["pair_id"] = df["pair_id"].where(df["pair_id"].notna(), df["id"]).map(lambda x: None if x is None else str(x))
    for ax in AXES:
        df[ax] = df[ax].fillna("inconnu")
    return df[["id", "text", "label", "pair_id", "source_text"] + META]


# ------------------------------------------------------------------ opérations par lot
class Dedup:
    def __init__(self):
        self.seen = set()

    def __call__(self, df):
        h = df.text.map(lambda t: hashlib.md5(" ".join(t.lower().split()).encode()).digest())
        keep = []
        for x in h:
            keep.append(x not in self.seen)
            self.seen.add(x)
        return df[np.array(keep, dtype=bool)]


class NearDup:
    """Quasi-doublons (MinHash + LSH). Index gardé en mémoire pendant tout le corpus : lourd, à n'activer
    que si nécessaire (compter ~1 Go par million de textes)."""
    def __init__(self):
        from datasketch import MinHash, MinHashLSH
        self.MinHash, self.lsh, self.n = MinHash, MinHashLSH(threshold=0.85, num_perm=64), 0

    def __call__(self, df):
        keep = []
        for t in df.text:
            w = t.lower().split()
            m = self.MinHash(num_perm=64)
            for j in range(max(1, len(w) - 4)):
                m.update(" ".join(w[j:j + 5]).encode())
            if self.lsh.query(m):
                keep.append(False)
            else:
                self.lsh.insert(str(self.n), m)
                keep.append(True)
            self.n += 1
        return df[np.array(keep, dtype=bool)]


def op_len(df, a):
    n = df.text.str.split().str.len()
    return df[(n >= a.mots_min) & (n <= a.mots_max)]


def op_lang(df, lang):
    import py3langid as langid
    return df[df.text.map(lambda t: langid.classify(t[:1000])[0] == lang).astype(bool)]


def grams(t):
    w = t.lower().split()
    return {tuple(w[i:i + 3]) for i in range(len(w) - 2)}


def op_copy(df, seuil):
    if df.empty:
        return df
    def bad(t, src):
        if not isinstance(src, str) or not src:
            return False
        g = grams(t)
        return bool(g) and len(g & grams(src)) / len(g) >= seuil
    mask = [lab == "ia" and bad(t, s) for lab, t, s in zip(df.label, df.text, df.source_text)]
    return df[~np.array(mask, dtype=bool)]


URL = re.compile(r"https?://\S+|www\.\S+")
MAIL = re.compile(r"\S+@\S+\.\S+")
TAG = re.compile(r"<[^>]+>")


def op_html(df):
    df = df.assign(text=df.text.map(lambda t: re.sub(r"[ \t]+", " ", MAIL.sub("", URL.sub("", TAG.sub(" ", t)))).strip()))
    return df[df.text.str.len() > 0]


ZW = re.compile("[​-‏⁠﻿­]")
SP = re.compile("[    ]")
CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def op_char(df):
    return df.assign(text=df.text.map(lambda t: CTRL.sub("", ZW.sub("", SP.sub(" ", unicodedata.normalize("NFC", t))))))


# ------------------------------------------------------------------ équilibrage (sur les métadonnées)
def balance(m: pd.DataFrame, by_group: bool, seed: int):
    """Garde autant d'humains que d'IA (par combinaison des étiquettes BAL si by_group)."""
    key = m[BAL].astype(str).agg("|".join, axis=1) if by_group and BAL else pd.Series("tout", index=m.index)
    rng = np.random.default_rng(seed)
    rnd = pd.Series(rng.random(len(m)), index=m.index)
    grp = [key, m["label"]]
    rank = rnd.groupby(grp).rank(method="first")
    both = pd.crosstab(key, m["label"])
    for c in ("human", "ia"):
        if c not in both:
            both[c] = 0
    mn = both[["human", "ia"]].min(axis=1)
    return m[rank.values <= key.map(mn).values]


def balance_str(m):
    if not len(m):
        return "—"
    h = round((m.label == "human").mean() * 100)
    return f"{h} / {100 - h}"


# ------------------------------------------------------------------ découpage
def split_of(m, tr, seed, pairs):
    key = m.pair_id if pairs else m.id
    return np.array([split_key(k, tr, seed) for k in key.astype(str)])


# ------------------------------------------------------------------ programme
def run(a):
    L = a.langue
    ops = [o for o in ALL_OPS if o in a.ops]
    if "balType" in ops:  # l'équilibrage par type et ton inclut l'équilibrage total
        ops = [o for o in ops if o != "balTot"]
    warnings = []
    tmp = ROOT / f"data/tmp/{L}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    final = ROOT / f"data/final/{L}"
    part = ROOT / f"data/final/{L}.partial"
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True, exist_ok=True)
    try:
        _run(a, L, ops, warnings, tmp, part, final)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(part, ignore_errors=True)


def _run(a, L, ops, warnings, tmp, part, final):
    ann = load_annot(L)
    total_bytes = sum(os.path.getsize(f) for p in (f"data/humain/{L}/*.jsonl", f"data/ia/{L}/*.jsonl")
                      for f in files_of(p)) or 1
    if total_bytes == 1:
        raise RuntimeError(f"Aucun texte trouvé pour « {L} » (data/humain, data/ia).")
    log(f"Langue {L} · opérations : {', '.join(ops) or 'aucune'} · {len(ann):,} textes humains annotés")

    dedup = Dedup() if "dup" in ops else None
    near = NearDup() if "near" in ops else None
    F = {"dup": dedup, "near": near, "len": lambda d: op_len(d, a), "lang": lambda d: op_lang(d, L),
         "copy": lambda d: op_copy(d, a.copie_seuil), "html": op_html, "char": op_char}
    removed = {o: 0 for o in ROW_OPS if o in ops}
    before, done_bytes, metas, k = 0, 0, [], 0
    uid0 = 0

    # ---------- passe 1 : nettoyage par lots ----------
    write_state("clean", L, status="running", pct=0, before=0, after=0, funnel=[], balance="—", warnings=[])
    for df, nbytes in chunks(L, ann):
        if Stop.flag:
            return write_state("clean", L, status="stopped")
        before += len(df)
        for o in ROW_OPS:
            if o not in removed:
                continue
            n0 = len(df)
            df = F[o](df)
            removed[o] += n0 - len(df)
        df = df.reset_index(drop=True)
        df["_u"] = np.arange(uid0, uid0 + len(df))
        uid0 += len(df)
        if len(df):
            df.drop(columns=["source_text"]).to_parquet(tmp / f"c{k:05d}.parquet", index=False)
            metas.append(df.drop(columns=["text", "source_text"]))
        k += 1
        done_bytes += nbytes
        run_total, funnel = before, []
        for o in ROW_OPS:
            if o in removed:
                run_total -= removed[o]
                funnel.append({"id": o, "removed": removed[o], "remaining": run_total})
        write_state("clean", L, pct=min(55, int(done_bytes / total_bytes * 55)), before=before,
                    after=run_total, funnel=funnel)
        log(f"Lot {k} : {before:,} textes lus · {run_total:,} gardés")
    if not metas:
        raise RuntimeError("Plus aucun texte après nettoyage (vérifie les réglages de longueur et de langue).")
    meta = pd.concat(metas, ignore_index=True)
    del metas
    funnel = [{"id": o, "removed": removed[o], "remaining": 0} for o in ROW_OPS if o in removed]
    left = before
    for f in funnel:
        left -= f["removed"]
        f["remaining"] = left

    # ---------- passe 2 : équilibrage, mise de côté, découpage (métadonnées seulement) ----------
    classes = set(meta.label.unique())
    if ("balType" in ops or "balTot" in ops) and classes != {"human", "ia"}:
        raise RuntimeError("L'équilibrage demande des textes humains ET IA (il manque : "
                           + ("l'IA" if "human" in classes else "l'humain") + ").")
    for o in ("balType", "balTot"):
        if o not in ops:
            continue
        if o == "balType":
            unk = (meta[BAL] == "inconnu").any(axis=1)[meta.label == "human"].mean()
            if unk > 0.05:
                warnings.append(f"{unk * 100:.0f} % des textes humains n'ont pas toutes les étiquettes d'équilibrage (étape 2 non faite sur tout "
                                "le corpus) : les groupes sans partenaire IA sont écartés.")
        n0 = len(meta)
        meta = balance(meta, o == "balType", a.seed)
        funnel.append({"id": o, "removed": n0 - len(meta), "remaining": len(meta)})
        log(f"{o} : −{n0 - len(meta):,} · reste {len(meta):,}")
        if meta.empty:
            raise RuntimeError("Plus aucun texte après l'équilibrage : les textes humains et IA n'ont aucune combinaison "
                               "d'étiquettes en commun (annote d'abord les textes humains, étape 2).")
    held = (meta.method == HUMANISE)
    if a.heldout.startswith("fam:"):
        held |= (meta.family == a.heldout[4:])
    elif a.heldout.startswith("mod:"):
        held |= (meta.generator == a.heldout[4:])
    if held.any():
        funnel.append({"id": "heldout", "removed": int(held.sum()), "remaining": int((~held).sum())})
        log(f"Mis de côté pour le test final : {int(held.sum()):,}")
    meta["split"] = "test_heldout"
    meta.loc[~held, "split"] = split_of(meta[~held], a.train, a.seed, a.pairs)
    after = len(meta)
    if held.any():
        tr = meta[meta.split == "train"]
        if len(tr) and abs((tr.label == "human").mean() - .5) > .1:
            warnings.append(f"Après la mise de côté (test final), l'entraînement est déséquilibré ({balance_str(tr)} humain / IA) : "
                            "l'équilibrage a eu lieu avant. Pense à pondérer les classes ou à rééquilibrer.")
    write_state("clean", L, pct=58, funnel=funnel, after=after, balance=balance_str(meta), warnings=warnings)

    # ---------- passe 3 : caractéristiques + écriture ----------
    ext, cols, med = None, {}, None
    if a.familles != ["none"]:
        from caracteristiques import Extracteur
        ncpu = a.n_process or os.cpu_count() or 1
        ext = Extracteur(L, a.familles, n_process=ncpu)
        warnings += ext.avertissements
        if "burst" in ext.fam:
            sample = []
            for f in sorted(tmp.glob("c*.parquet"))[:3]:
                sample += pd.read_parquet(f, columns=["text"]).text.tolist()[:1000]
            ext.mediane_ref = med = ext.mediane_phrases(sample[:3000])
            log(f"Médiane de référence des phrases : {med:g} mots")
        cols = ext.colonnes()
        log("Caractéristiques : " + ", ".join(f"{k} ({len(v)})" for k, v in cols.items()))
    feat_cols = [c for v in cols.values() for c in v]
    import pyarrow as pa
    import pyarrow.parquet as pq
    schema = pa.schema([("_u", pa.int64())] + [(c, pa.string()) for c in ["id", "text", "label", "pair_id"] + META]
                       + [(c, pa.float64()) for c in feat_cols])
    writers, counts, split_by_u = {}, {}, pd.Series(meta.split.values, index=meta._u.values)
    done = 0
    try:
        for f in sorted(tmp.glob("c*.parquet")):
            df = pd.read_parquet(f)
            df = df[df._u.isin(split_by_u.index)]
            df = df.assign(split=split_by_u.reindex(df._u).values)
            for i in range(0, len(df), BATCH_FEAT):
                if Stop.flag:
                    return write_state("clean", L, status="stopped")
                b = df.iloc[i:i + BATCH_FEAT].reset_index(drop=True)
                if ext is not None:
                    b = pd.concat([b, pd.DataFrame(ext.calculer(b.text.tolist()), columns=feat_cols)], axis=1)
                for name, g in b.groupby("split"):
                    t = pa.Table.from_pandas(g.drop(columns=["split"]), schema=schema, preserve_index=False)
                    if name not in writers:
                        writers[name] = pq.ParquetWriter(part / f"{name}.parquet", schema)
                    writers[name].write_table(t)
                    counts[name] = counts.get(name, 0) + len(g)
                done += len(b)
                write_state("clean", L, pct=58 + int(done / max(1, after) * 41))
                log(f"Caractéristiques : {done:,} / {after:,}")
    finally:
        for w in writers.values():
            w.close()
    meta_out = {"langue": L, "ops": ops, "train_pct": a.train, "seed": a.seed, "pairs": a.pairs,
                "heldout": a.heldout, "mediane_phrases": med, "colonnes": cols, "textes": counts,
                "avant": before, "apres": after, "avertissements": warnings}
    (part / "meta.json").write_text(json.dumps(meta_out, ensure_ascii=False, indent=1))
    if final.exists():
        shutil.rmtree(final)
    part.rename(final)  # publication « atomique » : l'ancien jeu n'est remplacé que si tout a réussi
    for name, n in sorted(counts.items()):
        log(f"{name}.parquet : {n:,} textes")
    write_state("clean", L, status="done", pct=100, after=after, funnel=funnel, balance=balance_str(meta),
                warnings=warnings)
    log("Terminé ✓")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--langue", default="fr")
    p.add_argument("--ops", nargs="+", default=ALL_OPS)  # "none" = aucune opération
    p.add_argument("--train", type=int, default=70)
    p.add_argument("--heldout", default="")  # "fam:<id>" ou "mod:<id>"
    p.add_argument("--pairs", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--axes", nargs="+", default=["type", "ton"])  # étiquettes à garder | "none"
    p.add_argument("--bal-axes", nargs="+", default=None)          # étiquettes pour l'équilibrage (défaut : --axes)
    p.add_argument("--familles", nargs="+", default=["all"])  # stats ponct ppl burst ton ngram | "none"
    p.add_argument("--mots-min", type=int, default=80)
    p.add_argument("--mots-max", type=int, default=2000)
    p.add_argument("--copie-seuil", type=float, default=0.5)
    p.add_argument("--n-process", type=int, default=0, help="processus pour spaCy (0 = tous les cœurs)")
    a = p.parse_args()
    reserve = {"id", "text", "label", "pair_id", "source_text", "generator", "family", "method", "split", "_u"}
    AXES[:] = [x for x in dict.fromkeys(a.axes) if x != "none" and x not in reserve]
    BAL[:] = [x for x in (a.bal_axes or AXES) if x in AXES]
    META[:] = AXES + FIXES
    Stop.install()
    try:
        run(a)
    except Exception as e:
        log(f"ERREUR : {e}")
        write_state("clean", a.langue, status="error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
