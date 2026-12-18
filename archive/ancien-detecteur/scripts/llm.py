"""Petit client pour Ollama (serveur local sur l'instance, port 11434). Sans dépendance externe.

NB : ce fichier ne s'appelle pas « ollama.py » pour ne pas masquer le paquet pip du même nom.
"""
import json
import urllib.error
import urllib.request

URL = "http://127.0.0.1:11434"


class OllamaError(RuntimeError):
    pass


def _open(path, body=None, method="POST", timeout=600):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(URL + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise OllamaError(f"Ollama {e.code} : {detail}") from None
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise OllamaError(f"Ollama injoignable ({e}). Relance « Installer Ollama » à l'accueil.") from None


def call(path, body=None, method="POST", timeout=600) -> dict:
    with _open(path, body, method, timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def installed() -> dict:
    """{nom_installé: taille en octets}"""
    return {m["name"]: m.get("size", 0) for m in call("/api/tags", method="GET", timeout=10).get("models", [])}


def matches(name: str, tag: str) -> bool:
    """Le modèle installé `name` est-il le tag du catalogue (ou une variante de précision de ce tag) ?"""
    return name == tag or name.startswith(tag + "-")


def candidates(tag: str, prefer: str) -> list:
    """Tags à essayer, du plus précis au plus léger : 8 bits si demandé, puis le tag par défaut (4 bits)."""
    if prefer != "q8" or ":" not in tag:
        return [tag]
    base, size = tag.split(":", 1)
    return [f"{tag}-q8_0", f"{base}:{size}-it-q8_0", f"{base}:{size}-instruct-q8_0", tag]


def pull(tag: str, on_progress=None, should_stop=lambda: False) -> None:
    """Télécharge un modèle (flux de progression). Lève OllamaError si le tag n'existe pas."""
    layers = {}
    with _open("/api/pull", {"model": tag, "stream": True}, timeout=3600) as r:
        for line in r:
            if should_stop():
                raise OllamaError("arrêté")
            if not line.strip():
                continue
            d = json.loads(line)
            if d.get("error"):
                raise OllamaError(d["error"])
            if d.get("total"):
                layers[d.get("digest", "")] = (d["total"], d.get("completed", 0))
            if on_progress:
                tot = sum(t for t, _ in layers.values())
                done = sum(c for _, c in layers.values())
                on_progress(d.get("status", ""), int(done / tot * 100) if tot else 0, tot)


def delete(name: str) -> None:
    call("/api/delete", {"model": name}, method="DELETE", timeout=60)


def running() -> list:
    return call("/api/ps", method="GET", timeout=10).get("models", [])
