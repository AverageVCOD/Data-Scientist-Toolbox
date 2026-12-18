import hashlib
import json
import os
import signal
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
STATE.mkdir(exist_ok=True)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def write_state(step: str, lang: str, **kw) -> None:
    """Écriture atomique de state/<step>_<lang>.json (lu par l'interface)."""
    path = STATE / f"{step}_{lang}.json"
    try:
        cur = json.loads(path.read_text())
    except Exception:
        cur = {}
    cur.update(kw, updated=time.time())
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, ensure_ascii=False))
    os.replace(tmp, path)


class Stop:
    """Le bouton « Arrêter » envoie SIGTERM : on termine proprement au lieu de mourir."""
    flag = False

    @classmethod
    def install(cls):
        signal.signal(signal.SIGTERM, cls._h)
        signal.signal(signal.SIGINT, cls._h)

    @staticmethod
    def _h(*_):
        Stop.flag = True


def split_key(key, train=70, seed=42):
    """Jeu (train / val / test) d'un identifiant : règle FIXE par hachage (D36), partagée par les étapes 3 et 4."""
    r = int(hashlib.md5(f"{seed}|{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    t = train / 100
    return "train" if r < t else "val" if r < t + (1 - t) / 2 else "test"
