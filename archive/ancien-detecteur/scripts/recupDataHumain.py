"""Récupère des textes humains (avant une date) sur FineWeb 2 (anglais : FineWeb). Reprise automatique."""
import argparse
import json
import os
import sys
import time
from datetime import datetime

from common import ROOT, Stop, log, write_state

# code langue -> (dépôt Hugging Face, configuration)
SOURCES = {
    "fr": ("HuggingFaceFW/fineweb-2", "fra_Latn"),
    "es": ("HuggingFaceFW/fineweb-2", "spa_Latn"),
    "de": ("HuggingFaceFW/fineweb-2", "deu_Latn"),
    "it": ("HuggingFaceFW/fineweb-2", "ita_Latn"),
    "en": ("HuggingFaceFW/fineweb", "default"),  # exception : FineWeb, pas FineWeb 2
}
SHARD_BYTES = 256 * 1024 * 1024


def to_date(d):
    if d is None:
        return None
    if isinstance(d, str):
        d = datetime.fromisoformat(d.replace("Z", "+00:00"))
    return d.replace(tzinfo=None)


def signature(a) -> dict:
    """Réglages qui décident quels textes sont gardés : s'ils changent, la reprise n'est plus valable."""
    return {"avant": a.avant, "mots_min": a.mots_min, "mots_max": a.mots_max, "score_langue": a.score_langue}


def load_ck(out):
    try:
        return json.loads((out / "checkpoint.json").read_text())
    except Exception:
        return None


def save_ck(out, data: dict) -> None:
    tmp = out / "checkpoint.tmp"
    tmp.write_text(json.dumps(data))
    os.replace(tmp, out / "checkpoint.json")


def run_lang(code: str, a) -> str:
    from datasets import load_dataset

    repo, cfg = SOURCES[code]
    out = ROOT / a.sortie.format(langue=code)
    out.mkdir(parents=True, exist_ok=True)
    target = int(a.go * 1e9)
    valides = 0

    def atteint() -> bool:
        return kept >= a.max_textes if a.max_textes else written >= target

    def avancement() -> float:
        return min(100, (kept / a.max_textes if a.max_textes else written / target) * 100)

    limit = datetime.fromisoformat(a.avant)
    sig = signature(a)

    # ---------- reprise ----------
    ck = load_ck(out) if a.reprendre else None
    if ck and ck.get("sig") != sig:
        log(f"{code} : les réglages de filtrage ont changé, on repart de zéro.")
        ck = None
    if ck is None:
        for old in list(out.glob("part_*.jsonl")) + [out / "checkpoint.json"]:
            old.unlink(missing_ok=True)

    read = ck["read"] if ck else 0
    kept = ck["kept"] if ck else 0
    written = ck["written"] if ck else 0
    shard_i = ck["shard_i"] if ck else 0
    shard_bytes = ck["shard_bytes"] if ck else 0
    rejected = ck["rejected"] if ck else {"date": 0, "langue": 0, "longueur": 0}

    if ck and atteint():
        log(f"{code} : déjà {written / 1e9:.3f} Go / {kept:,} textes récupérés (cible atteinte), rien à faire.")
        write_state("human", code, status="done", pct=100, bytes=written, speed=0, eta=0,
                    docs_read=read, docs_kept=kept, rejected=rejected)
        return "done"

    log(f"{code} : connexion à {repo} ({cfg})…")
    ds = load_dataset(repo, cfg, split="train", streaming=True)
    if ck:
        restored = False
        if ck.get("ds") is not None and hasattr(ds, "load_state_dict"):
            try:
                ds.load_state_dict(ck["ds"])
                restored = True
            except Exception as e:
                log(f"{code} : position du flux non restaurable ({e}).")
        if not restored:
            log(f"{code} : saut de {read:,} documents (plus lent)…")
            ds = ds.skip(read)
        log(f"{code} : reprise à {written / 1e9:.2f} Go ({kept:,} textes, {read:,} documents lus).")

    path = out / f"part_{shard_i:04d}.jsonl"
    if ck and path.exists():
        f = open(path, "r+b")
        f.truncate(shard_bytes)  # jette ce qui a été écrit après le dernier checkpoint
        f.seek(0, 2)
    else:
        f = open(path, "wb")
        shard_bytes = 0

    def checkpoint():
        f.flush()
        st = ds.state_dict() if hasattr(ds, "state_dict") else None
        save_ck(out, {"sig": sig, "ds": st, "read": read, "kept": kept, "written": written,
                      "shard_i": shard_i, "shard_bytes": shard_bytes, "rejected": rejected})

    t0 = last = time.time()
    w0 = written
    write_state("human", code, status="running", pct=avancement(), bytes=written,
                docs_read=read, docs_kept=kept)

    status = "done"
    try:
        for row in ds:
            read += 1
            text = row.get("text") or ""
            d = to_date(row.get("date"))
            n_words = len(text.split())
            if d is None or d >= limit:
                rejected["date"] += 1
            elif row.get("language_score", 1.0) < a.score_langue:
                rejected["langue"] += 1
            elif not (a.mots_min <= n_words <= a.mots_max):
                rejected["longueur"] += 1
            else:
                valides += 1
                if a.pas > 1 and valides % a.pas:     # debug : un texte valide sur N → variété
                    continue
                line = (json.dumps({"id": row.get("id"), "text": text, "lang": code, "label": "human",
                                    "date": d.isoformat(), "dump": row.get("dump"),
                                    "language_score": row.get("language_score")},
                                   ensure_ascii=False) + "\n").encode("utf-8")
                if shard_bytes + len(line) > SHARD_BYTES:
                    f.close()
                    shard_i += 1
                    shard_bytes = 0
                    f = open(out / f"part_{shard_i:04d}.jsonl", "wb")
                f.write(line)
                shard_bytes += len(line)
                written += len(line)
                kept += 1
                if atteint():
                    break

            now = time.time()
            if now - last >= 2:
                last = now
                speed = (written - w0) / max(1e-9, now - t0)
                eta = (target - written) / speed if speed > 0 else 0
                checkpoint()
                write_state("human", code, status="running", pct=avancement(),
                            bytes=written, speed=speed, eta=eta, docs_read=read, docs_kept=kept,
                            rejected=rejected)
                rej = sum(rejected.values())
                log(f"{code} : {read:,} documents lus, {kept:,} gardés, "
                    f"{rej / max(1, read) * 100:.0f} % rejetés (date, langue ou longueur)")

            # Arrêt demandé : on le vérifie APRÈS avoir traité le document, pour que le
            # checkpoint ne saute aucun texte.
            if Stop.flag:
                status = "stopped"
                break
    finally:
        checkpoint()
        f.close()

    write_state("human", code, status=status, pct=avancement(), bytes=written,
                speed=0, eta=0, docs_read=read, docs_kept=kept, rejected=rejected)
    log(f"{code} : {status} ({written / 1e9:.2f} Go, {kept:,} textes)"
        + (" : relance pour reprendre là où ça s'est arrêté." if status == "stopped" else ""))
    return status


def reduce_lang(code: str, a) -> None:
    """Tronque le corpus déjà récupéré à la taille cible (on garde les premiers textes).
    Une relance ultérieure avec une cible plus grande reprend après l'ancienne position du flux :
    pas de doublon (il peut y avoir un trou dans le flux, sans conséquence)."""
    out = ROOT / a.sortie.format(langue=code)
    ck = load_ck(out)
    if not ck:
        log(f"{code} : rien à réduire.")
        return
    target = int(a.go * 1e9)
    total = kept = 0
    parts = sorted(out.glob("part_*.jsonl"))
    last = 0
    for i, path in enumerate(parts):
        if total >= target:
            path.unlink()
            continue
        keep_b = 0
        with open(path, "rb") as f:
            for line in f:
                if total >= target:
                    break
                total += len(line)
                keep_b += len(line)
                kept += 1
        if keep_b < path.stat().st_size:
            with open(path, "r+b") as f:
                f.truncate(keep_b)
        last = i
        ck["shard_i"], ck["shard_bytes"] = i, keep_b
    ck.update({"written": total, "kept": kept, "ds": None})
    save_ck(out, ck)
    write_state("human", code, status="done", pct=100, bytes=total, speed=0, eta=0,
                docs_read=ck["read"], docs_kept=kept, rejected=ck.get("rejected", {}))
    log(f"{code} : réduit à {total / 1e9:.3f} Go ({kept:,} textes).")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--langues", nargs="+", default=["fr"], choices=list(SOURCES))
    p.add_argument("--go", type=float, default=10, help="taille cible par langue (Go)")
    p.add_argument("--avant", default="2021-01-01", help="garder les textes antérieurs à cette date")
    p.add_argument("--mots-min", type=int, default=80)
    p.add_argument("--mots-max", type=int, default=2000)
    p.add_argument("--score-langue", type=float, default=0.5,
                   help="score minimal de reconnaissance de la langue (language_score, 0 à 1)")
    p.add_argument("--sortie", default="data/humain/{langue}/")
    p.add_argument("--reprendre", action=argparse.BooleanOptionalAction, default=True,
                   help="reprendre là où le dernier lancement s'est arrêté")
    p.add_argument("--max-textes", type=int, default=0, help="debug : s'arrêter après N textes")
    p.add_argument("--pas", type=int, default=1, help="debug : ne garder qu'un texte valide sur N")
    p.add_argument("--reduire", action="store_true", help="tronquer le corpus existant à la cible")
    a = p.parse_args()

    Stop.install()
    for code in a.langues:
        write_state("human", code, status="queued", pct=0, bytes=0)
    try:
        for code in a.langues:
            if a.reduire:
                reduce_lang(code, a)
                continue
            if run_lang(code, a) == "stopped":
                break
        log("Terminé ✓" if not Stop.flag else "Arrêté par l'utilisateur")
    except Exception as e:
        log(f"ERREUR : {e}")
        for code in a.langues:
            write_state("human", code, status="error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()