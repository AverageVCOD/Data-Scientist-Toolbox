import base64
import json
import re
import shlex
import threading
import time
from pathlib import Path

import paramiko
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
WEB, REMOTE_SRC, CFG = ROOT / "web", ROOT / "remote", ROOT / "config.json"
q = shlex.quote

# Installation de l'environnement : une commande par ligne, enchaînées par « && ».
# `.env_ok` n'est écrit qu'à la fin : il prouve que tout est installé (pas seulement le venv).
SPACY_MODELS = "fr_core_news_sm en_core_web_sm es_core_news_sm de_core_news_sm it_core_news_sm"
APT = "sudo -n DEBIAN_FRONTEND=noninteractive apt-get"
# PyTorch : version CPU (légère) si aucune carte NVIDIA, sinon version standard (CUDA)
TORCH_INSTALL = (
    "(nvidia-smi >/dev/null 2>&1 && .venv/bin/pip install -q torch || "
    ".venv/bin/pip install -q torch --index-url https://download.pytorch.org/whl/cpu)"
)
# Environnements créés avant l'ajout de PyTorch : on le complète automatiquement au lancement
TORCH_CHECK = (
    ".venv/bin/python -c 'import torch' 2>/dev/null || "
    "{ echo 'PyTorch absent : installation (une seule fois, quelques minutes)…'; "
    + TORCH_INSTALL.replace("-q ", "")
    + "; }; "
)
ENV_CMDS = [
    # Ubuntu n'inclut pas toujours « venv » : on l'installe si besoin (sudo sans mot de passe)
    f"(python3 -c 'import ensurepip, venv' 2>/dev/null || ({APT} update -qq && {APT} install -y "
    "python3-venv python3-pip))",
    "rm -rf .venv",  # efface un environnement à moitié créé par un essai précédent
    "python3 -m venv .venv",
    ".venv/bin/pip install -q --upgrade pip",
    ".venv/bin/pip install -r requirements.txt",
    TORCH_INSTALL,
    f"(for m in {SPACY_MODELS}; do .venv/bin/python -m spacy download $m || exit 1; done)",
    "touch .env_ok",
]

# Installation d'Ollama (moteur des modèles de langage), puis vérification que le service répond.
OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_CMDS = [
    # curl, zstd (extraction) et pciutils/lshw (détection du GPU) manquent sur un Ubuntu WSL neuf
    f"(command -v curl >/dev/null && command -v zstd >/dev/null || ({APT} update -qq && "
    f"{APT} install -y curl zstd pciutils lshw))",
    "(command -v ollama >/dev/null || (curl -fsSL https://ollama.com/install.sh | sudo -n sh))",
    "(systemctl is-active --quiet ollama || sudo -n systemctl enable --now ollama || "
    "(nohup ollama serve >/dev/null 2>&1 &))",
    "sleep 3",
    f"curl -fsS {OLLAMA_URL}/api/version",
]


def _suivi(cmds: list) -> str:
    """Enchaîne les commandes avec « @@PCT n » après chacune (vraie barre côté page)."""
    n = len(cmds)
    return " && ".join(
        f"{c} && echo '@@PCT {round((i + 1) * 100 / n)}'" for i, c in enumerate(cmds)
    )


# step -> ce qui est lancé sur OVH. gpu=True : un seul job GPU à la fois.
# "script" = fichier de ~/dst/scripts (lancé avec le venv) ; "cmd" = commande shell.
STEPS = {
    "human": {"script": "recupDataHumain.py", "gpu": False, "label": "Textes humains"},
    "clean": {"script": "preparerData.py", "gpu": False, "label": "Préparation"},
    "env": {"cmd": _suivi(ENV_CMDS), "gpu": False, "label": "Installation de l'environnement"},
    "ollama": {"cmd": _suivi(OLLAMA_CMDS), "gpu": False, "label": "Installation d'Ollama"},
    "models": {"script": "modeles.py", "gpu": False, "label": "Téléchargement des modèles"},
    "annot": {"script": "annoterTextes.py", "gpu": True, "label": "Annotation des textes humains"},
    "ia": {"script": "generereDataIA.py", "gpu": True, "label": "Génération des textes IA"},
    "train": {
        "script": "creerModeles.py",
        "torch": True,
        "gpu": True,
        "label": "Entraînement d'un modèle",
    },
    "archtest": {
        "script": "testerArchitecture.py",
        "torch": True,
        "gpu": False,
        "label": "Test de fiabilité d'une architecture",
    },
    "archtrain": {
        "torch": True,
        "script": "entrainerArchitecture.py",
        "gpu": True,
        "label": "Entraînement d'une architecture",
    },
    "bench": {"script": "mesurerModeles.py", "gpu": True, "label": "Mesure de vitesse des modèles"},
    # à compléter : annot, ia, models, arch (gpu=True)
}
KEY = re.compile(r"^[a-z][a-z0-9_]*$")
MODEL_ID = re.compile(r"^[a-z][A-Za-z0-9]{1,59}$")  # camelCase sans accent (D50)
JID = re.compile(r"^[a-z]+_\d+$")
JOBS: dict[str, dict] = {}
app = FastAPI()


# ---------------------------------------------------------------- SSH
class Remote:
    def __init__(self):
        self.cli = None
        self.host = self.user = ""
        self.cache = (0.0, {})
        self.local = None  # mode local : préfixe de commande (WSL / bash)
        self.keep = None  # garde WSL éveillé (sinon les calculs de fond s'arrêtent)

    @property
    def on(self) -> bool:
        if self.local:
            return True
        t = self.cli.get_transport() if self.cli else None
        return bool(t and t.is_active())

    @property
    def mode(self) -> str:
        return "local" if self.local else "ssh"

    def connect_local(self):
        """Mode local : bash (Linux/macOS) ou WSL2 (Windows), comme une instance OVH."""
        import getpass
        import subprocess
        import sys

        self.close()
        self.distro = ""
        if sys.platform == "win32":
            distro = ""
            try:  # `wsl -l -q` répond en UTF-16 ; on préfère Ubuntu (pas docker-desktop)
                lst = subprocess.run(["wsl", "-l", "-q"], capture_output=True, timeout=30).stdout
                noms = [x.strip() for x in lst.decode("utf-16-le", "ignore").split("\n")]
                noms = [x.replace("\x00", "") for x in noms if x.strip()]
                distro = next((x for x in noms if x.lower().startswith("ubuntu")), "")
            except Exception:
                pass
            pre = ["wsl"] + (["-d", distro] if distro else []) + ["-e", "bash", "-lc"]
            self.distro = distro
            try:
                r = subprocess.run(pre + ["echo ok"], capture_output=True, timeout=60)
            except (FileNotFoundError, subprocess.TimeoutExpired):
                r = None
            if not r or b"ok" not in r.stdout:
                raise HTTPException(
                    400,
                    "Le mode local sous Windows utilise WSL2 (Ubuntu), introuvable ici. Ouvre un "
                    "terminal Windows en administrateur, tape « wsl --install », "
                    "redémarre, puis "
                    "réessaie.",
                )
            self.keep = subprocess.Popen(
                pre + ["sleep infinity"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        else:
            pre = ["bash", "-lc"]
        self.local, self.user = pre, getpass.getuser()
        self.host = "cet ordinateur" + (
            f" (WSL : {self.distro})" if getattr(self, "distro", "") else ""
        )
        self.cache = (0.0, {})

    def put(self, src: Path, rel: str):
        """Copie un fichier local vers ~/<rel> sur la machine de calcul."""
        if self.local:
            rc, _, err = self.sh(
                f'mkdir -p "$(dirname ~/{rel})" && cat > ~/{rel}', stdin=src.read_bytes()
            )
            if rc:
                raise HTTPException(500, f"Copie impossible ({rel}) : {err}")
            return
        sftp = self.cli.open_sftp()
        try:
            sftp.put(str(src), f"{rel}")
        finally:
            sftp.close()

    def need(self):
        if not self.on:
            raise HTTPException(503, "Non connecté à OVH.")

    def connect(self, host, user, key, passphrase):
        self.close()
        key = str(Path(key.strip().strip('"')).expanduser())
        try:
            pw = passphrase.encode("utf-8") if passphrase else None
            pkey = paramiko.PKey.from_path(key, pw)
        except FileNotFoundError:
            raise HTTPException(400, f"Clé introuvable : {key}")
        except paramiko.PasswordRequiredException:
            raise HTTPException(400, "Cette clé est protégée : entre sa phrase secrète.")
        except paramiko.SSHException as e:
            raise HTTPException(400, f"Clé illisible ou phrase secrète incorrecte ({e}).")
        cli = paramiko.SSHClient()
        cli.load_system_host_keys()
        cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            cli.connect(
                host,
                username=user,
                pkey=pkey,
                timeout=15,
                banner_timeout=15,
                auth_timeout=15,
                look_for_keys=False,
                allow_agent=False,
            )
        except paramiko.AuthenticationException:
            raise HTTPException(401, "Connexion refusée : mauvais utilisateur ou mauvaise clé.")
        except Exception as e:
            raise HTTPException(502, f"Connexion impossible à {host} : {e}")
        cli.get_transport().set_keepalive(30)
        self.cli, self.host, self.user, self.cache = cli, host, user, (0.0, {})

    def close(self):
        if self.keep:
            try:
                self.keep.terminate()
            except Exception:
                pass
            self.keep = None
        self.local = None
        if self.cli:
            try:
                self.cli.close()
            except Exception:
                pass
        self.cli = None

    def sh(self, cmd: str, timeout=60, stdin: bytes | None = None):
        """Exécute une commande sur OVH -> (code retour, sortie en octets, erreurs)."""
        self.need()
        if self.local:
            import base64 as b64
            import subprocess

            enc = b64.b64encode(
                cmd.encode("utf-8")
            ).decode()  # évite tout souci de guillemets Windows
            try:
                r = subprocess.run(
                    self.local + [f'eval "$(echo {enc} | base64 -d)"'],
                    input=stdin if stdin is not None else b"",
                    capture_output=True,
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired:
                raise HTTPException(504, "Commande locale trop longue.")
            return r.returncode, r.stdout, r.stderr.decode("utf-8", "replace")
        try:
            i, o, e = self.cli.exec_command(cmd, timeout=timeout)
            if stdin is not None:
                i.write(stdin)
                i.flush()
                i.channel.shutdown_write()
            out, err = o.read(), e.read().decode("utf-8", "replace")
            return o.channel.recv_exit_status(), out, err
        except Exception as ex:
            raise HTTPException(503, f"Liaison SSH perdue : {ex}")


R = Remote()
_TTL: dict = {}


def cached(key: str, secs: float, fn):
    """Petit cache : évite de ré-interroger l'instance plusieurs fois par seconde."""
    t, v = _TTL.get(key, (0.0, None))
    if time.time() - t < secs:
        return v
    v = fn()
    _TTL[key] = (time.time(), v)
    return v


def uncache():
    _TTL.clear()


_DEPLOYED: dict = {}  # fichier -> empreinte déjà présente sur l'instance (par connexion)


def deploy():
    """Envoie remote/scripts/*.py et requirements.txt sur OVH : seulement ce qui a changé."""
    import hashlib

    files = {f"scripts/{f.name}": f for f in (REMOTE_SRC / "scripts").glob("*.py")}
    req = REMOTE_SRC / "requirements.txt"
    if req.exists():
        files["requirements.txt"] = req
    digest = {k: hashlib.md5(v.read_bytes()).hexdigest() for k, v in files.items()}
    key = (id(R.cli), R.host, R.mode)
    if _DEPLOYED.get("conn") != key:  # nouvelle connexion : on relit l'état réel de l'instance
        _DEPLOYED.clear()
        _, out, _ = R.sh(
            "mkdir -p ~/dst/scripts ~/dst/state ~/dst/logs ~/dst/data; cd ~/dst && "
            "md5sum scripts/*.py requirements.txt 2>/dev/null; true"
        )
        for line in out.decode("utf-8", "replace").splitlines():
            h, _, name = line.partition("  ")
            _DEPLOYED[name.strip()] = h
        _DEPLOYED["conn"] = key
    todo = [k for k in files if _DEPLOYED.get(k) != digest[k]]
    if not todo:
        return
    for k in todo:
        R.put(files[k], f"dst/{k}")
        _DEPLOYED[k] = digest[k]


def info(fresh=False) -> dict:
    last = {}
    try:
        last = json.loads(CFG.read_text())
    except Exception:
        pass
    base = {
        "on": R.on,
        "mode": R.mode,
        "host": R.host or last.get("host", ""),
        "user": R.user or last.get("user", ""),
        "last": last,
        "gpu": "",
        "setup": {"env": False, "gpu": False},
    }
    if not R.on:
        return base
    t, c = R.cache
    if fresh or time.time() - t > 20:
        _, out, _ = R.sh(
            "test -f ~/dst/.env_ok && test -x ~/dst/.venv/bin/python && echo ENV; "
            "test -s ~/.cache/huggingface/token && echo HF; "
            f"curl -fsS -m 2 {OLLAMA_URL}/api/version >/dev/null 2>&1 && echo OLLAMA; "
            "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits "
            "2>/dev/null | head -1"
        )
        c = {"env": False, "gpu": "", "hf": False, "ollama": False}
        for line in out.decode("utf-8", "replace").splitlines():
            if line.strip() == "ENV":
                c["env"] = True
            elif line.strip() == "HF":
                c["hf"] = True
            elif line.strip() == "OLLAMA":
                c["ollama"] = True
            elif "," in line:
                name, mem = line.rsplit(",", 1)
                c["gpu"] = f"{name.strip()} · {round(float(mem) / 1024)} Go"
        R.cache = (time.time(), c)
    base["gpu"] = c["gpu"]
    base["setup"] = {
        "env": c["env"],
        "gpu": bool(c["gpu"]),
        "hf": c.get("hf", False),
        "ollama": c.get("ollama", False),
    }
    base["cpu_only"] = not c["gpu"]
    return base


# ---------------------------------------------------------------- jobs
def to_args(params: dict) -> list[str]:
    out: list[str] = []
    for k, v in params.items():
        if not KEY.match(k):
            raise HTTPException(400, f"Paramètre invalide : {k}")
        flag = "--" + k.replace("_", "-")
        if isinstance(v, bool):
            out.append(flag if v else "--no-" + k.replace("_", "-"))
        elif isinstance(v, list):
            if v:
                out += [flag] + [str(x) for x in v]
        elif v is not None and v != "":
            out += [flag, str(v)]
    return out


def status(j: dict) -> str:
    if j.get("final"):
        return j["final"]
    jid = j["id"]
    _, out, _ = R.sh(
        f"cd ~/dst/logs; if [ -f {jid}.rc ]; then echo rc $(cat {jid}.rc); "
        f"elif kill -0 $(cat {jid}.pid) 2>/dev/null; then echo run; else echo lost; fi; "
        f"[ -f {jid}.stop ] && echo stop; true"
    )
    lines = out.decode().split("\n")
    stopped = "stop" in lines
    first = lines[0].split()
    if first[:1] == ["run"] or (first[:1] == ["rc"] and len(first) < 2):
        return "running"
    if first[:1] == ["rc"]:
        j["final"] = "stopped" if stopped else ("done" if first[1] == "0" else "error")
    else:
        j["final"] = "error"  # processus disparu sans code retour (instance redémarrée ?)
    return j["final"]


def view(j: dict) -> dict:
    return {
        "id": j["id"],
        "step": j["step"],
        "label": j["label"],
        "gpu": j["gpu"],
        "status": status(j),
        "started": j["started"],
    }


def adopt():
    """Retrouve les jobs lancés sur OVH par une session précédente de l'appli."""
    _, out, _ = R.sh(
        "cd ~/dst/logs 2>/dev/null && ls -t *.meta 2>/dev/null | head -30 | "
        'while read f; do echo "$f $(cat "$f")"; done'
    )
    for line in out.decode("utf-8", "replace").splitlines():
        name, _, raw = line.partition(" ")
        jid = name[:-5]
        if not JID.match(jid) or jid in JOBS:
            continue
        try:
            m = json.loads(raw)
        except Exception:
            continue
        if m.get("step") in STEPS:
            JOBS[jid] = {**m, "id": jid}


# ---------------------------------------------------------------- API : connexion
@app.get("/api/conn")
def conn(fresh: int = 0):
    try:
        return info(bool(fresh))
    except HTTPException:
        return info()


@app.post("/api/connect")
def connect(body: dict = Body(...)):
    if body.get("local"):
        R.connect_local()
        deploy()
        adopt()
        return info(True)
    host, user, key = (str(body.get(k, "")).strip() for k in ("host", "user", "key"))
    if not (host and user and key):
        raise HTTPException(400, "Adresse, utilisateur et clé sont obligatoires.")
    R.connect(host, user, key, body.get("passphrase") or None)
    CFG.write_text(json.dumps({"host": host, "user": user, "key": key}))  # jamais la phrase secrète
    deploy()
    adopt()
    return info(True)


@app.post("/api/disconnect")
def disconnect():
    R.close()  # les jobs continuent sur OVH, on les retrouvera à la reconnexion
    JOBS.clear()
    return {"on": False}


@app.post("/api/test")
def test():
    R.need()
    res = [
        {
            "ok": True,
            "label": (
                f"Mode local : {R.host}"
                if R.local
                else f"Connexion SSH établie ({R.user}@{R.host})"
            ),
        }
    ]
    i = info(True)
    if i["gpu"]:
        res.append({"ok": True, "label": "GPU détecté : " + i["gpu"]})
    else:  # pas bloquant : l'appli fonctionne sur CPU (modèles plus petits, plus lent)
        res.append({"ok": True, "warn": True, "label": "Aucun GPU détecté"})
    if R.local:
        _, o, e = R.sh(
            'echo "utilisateur=$(whoami) dossier=$HOME"; '
            "(sudo -n true 2>/dev/null && echo 'sudo sans mot de passe : OK' || "
            "echo 'sudo sans mot de passe : NON (voir la commande sudoers)'); "
            "(curl -sI -m 8 https://ollama.com >/dev/null 2>&1 && "
            "echo 'Internet depuis Ubuntu : OK' || "
            "echo 'Internet depuis Ubuntu : ECHEC (ou curl absent)'); "
            "ls -ld ~/dst ~/dst/logs 2>&1 | head -3"
        )
        for line in (o.decode("utf-8", "replace") + e).strip().splitlines():
            res.append({"ok": "NON" not in line and "ECHEC" not in line, "label": line})
    _, out, _ = R.sh("df -h --output=avail ~ | tail -1")
    res.append({"ok": True, "label": f"Espace disque libre : {out.decode().strip()}"})
    rc, _, _ = R.sh("python3 -c 'import venv, ensurepip'")
    res.append(
        {
            "ok": rc == 0,
            "label": (
                "Python 3 + venv disponibles"
                if rc == 0
                else "python3-venv manquant : sudo apt install python3-venv"
            ),
        }
    )
    res.append(
        {
            "ok": i["setup"]["env"],
            "label": (
                "Environnement Python installé"
                if i["setup"]["env"]
                else "Environnement pas encore installé (Accueil → Installation)"
            ),
        }
    )
    return res


# ---------------------------------------------------------------- API : jobs
@app.post("/api/run/{step}")
def run(step: str, params: dict = Body(default={})):
    cfg = STEPS.get(step)
    if not cfg:
        raise HTTPException(404, "Étape inconnue")
    R.need()
    args = to_args(params)
    for j in list(JOBS.values()):
        if status(j) != "running":
            continue
        if j["step"] == step:
            raise HTTPException(409, f"« {j['label']} » est déjà en cours.")
        if cfg["gpu"] and j["gpu"]:
            raise HTTPException(409, f"GPU occupé : {j['label']}.")
    if "script" in cfg and not info(True)["setup"]["env"]:
        raise HTTPException(409, "Environnement non installé sur OVH (Accueil → Installation).")
    deploy()
    uncache()
    jid = f"{step}_{int(time.time())}"
    inner = (TORCH_CHECK if cfg.get("torch") else "") + (
        f".venv/bin/python -u scripts/{cfg['script']} " + " ".join(q(a) for a in args)
        if "script" in cfg
        else cfg["cmd"]
    )
    meta = {"step": step, "label": cfg["label"], "gpu": cfg["gpu"], "started": time.time()}
    wrapper = f"cd ~/dst && {{ {inner}; }} > logs/{jid}.log 2>&1; echo $? > logs/{jid}.rc"
    langs = params.get("langues") or ([params["langue"]] if params.get("langue") else [])
    langs = [l for l in langs if re.fullmatch(r"[a-z]{2}", str(l))]
    rm = " ".join(f"state/{step}_{l}.json" for l in langs)  # on n'efface que les langues relancées
    rc, out, err = R.sh(
        f"mkdir -p ~/dst/logs ~/dst/state && cd ~/dst && rm -f {rm} && "
        f"printf %s {q(json.dumps(meta))} > logs/{jid}.meta; "
        f"setsid nohup bash -c {q(wrapper)} > /dev/null 2>&1 < /dev/null & "
        f"echo $! > ~/dst/logs/{jid}.pid; sleep 0.3; "
        f'test -s ~/dst/logs/{jid}.pid && echo LANCE; echo "HOME=$HOME USER=$(whoami)"'
    )
    if b"LANCE" not in out:
        raise HTTPException(
            500,
            "Lancement impossible. Réponse de la machine : "
            + (out.decode("utf-8", "replace") + " " + err).strip()[:600],
        )
    JOBS[jid] = {**meta, "id": jid}
    return view(JOBS[jid])


@app.post("/api/stop/{jid}")
def stop(jid: str):
    uncache()
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "Job inconnu")
    if status(j) == "running":
        # SIGTERM sur le processus Python (enfant du wrapper) : il termine et écrit son .rc
        R.sh(f"cd ~/dst/logs && touch {jid}.stop && pkill -TERM -P $(cat {jid}.pid); true")
    return view(j)


@app.get("/api/jobs")
def jobs():
    if not R.on:
        return []
    try:
        return cached("jobs", 1.0, lambda: [view(j) for j in list(JOBS.values())])
    except HTTPException:
        return []


@app.get("/api/job/{jid}")
def job(jid: str):
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "Job inconnu")
    return view(j)


@app.get("/api/log/{jid}")
def log(jid: str, offset: int = 0):
    if jid not in JOBS:
        raise HTTPException(404, "Job inconnu")
    _, out, _ = R.sh(
        f"tail -c +{int(offset) + 1} ~/dst/logs/{jid}.log 2>/dev/null | head -c 200000"
    )
    out = out[: out.rfind(b"\n") + 1]  # uniquement des lignes complètes
    return {"text": out.decode("utf-8", "replace"), "offset": offset + len(out)}


def _revue(args: str):
    R.need()
    deploy()
    rc, out, err = R.sh(f"cd ~/dst && python3 scripts/revue.py {args}")
    if rc != 0:
        raise HTTPException(
            500, "Relecture impossible : " + (err or out.decode("utf-8", "replace"))[-200:]
        )
    return json.loads(out.decode("utf-8", "replace"))


@app.get("/api/humains/apercu")
def humains_apercu(langue: str = "fr", n: int = 4):
    """Quelques textes réellement récupérés (pris à des endroits différents du corpus)."""
    if not re.fullmatch(r"[a-z]{2}", langue):
        raise HTTPException(400, "Langue invalide")
    n = max(1, min(int(n), 8))
    R.need()
    cmd = (
        f"cd ~/dst/data/humain/{langue} 2>/dev/null && for f in $(ls part_*.jsonl | head -4); do "
        f"awk 'NR%53==7' $f | head -{n}; done | head -c 400000"
    )
    _, out, _ = R.sh(cmd, timeout=60)
    items = []
    for line in out.decode("utf-8", "replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        t = d.get("text") or ""
        items.append(
            {
                "lang": d.get("lang", langue),
                "date": (d.get("date") or "")[:4],
                "words": len(t.split()),
                "text": t[:600],
            }
        )
    step = max(1, len(items) // n)
    return {"items": items[::step][:n]}


@app.get("/api/annot/revue")
def annot_revue(langue: str = "fr", n: int = 12, decalage: int = 0):
    """Textes annotés à relire à la main (étiquettes proposées + corrections déjà faites)."""
    if not re.fullmatch(r"[a-z]{2}", langue):
        raise HTTPException(400, "Langue invalide")
    return _revue(f"liste --langue {langue} --n {int(n)} --decalage {int(decalage)}")


@app.get("/api/tests/{aid}")
def test_result(aid: str, langue: str = "fr"):
    """Probabilités « IA » par situation (écrites par testerArchitecture.py)."""
    if not re.fullmatch(r"\w{1,40}", aid) or not re.fullmatch(r"[a-z]{2}", langue):
        raise HTTPException(400, "Identifiant invalide")
    _, out, _ = R.sh(f"cat ~/dst/tests/{aid}_{langue}.json 2>/dev/null", timeout=120)
    try:
        return json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return {"scen": None}


@app.get("/api/comparaison")
def comparaison(langue: str = "fr", source: str = "brut", generateur: str = "", axes: str = ""):
    """Répartitions humains / IA réelles (comparerHumainIA.py)."""
    ids = [x for x in axes.split(",") if x]
    if (
        not re.fullmatch(r"[a-z]{2}", langue)
        or source not in ("brut", "final")
        or (generateur and not MODEL_ID.fullmatch(generateur))
        or not all(re.fullmatch(r"\w{1,40}", x) for x in ids)
    ):
        raise HTTPException(400, "Paramètres invalides")
    cmd = (
        f"cd ~/dst && .venv/bin/python scripts/comparerHumainIA.py --langue {langue} "
        f"--source {source} --generateur {q(generateur)} --axes {' '.join(q(x) for x in ids)}"
    )
    rc, out, err = R.sh(cmd, timeout=300)
    if rc:
        msg = err.strip().splitlines()[-1] if err.strip() else "échec"
        raise HTTPException(
            409 if "meta.json" in msg or "No such file" in msg else 500,
            (
                "Pas encore de jeu préparé pour cette langue (lance la préparation)."
                if "meta.json" in msg or "No such file" in msg
                else msg
            ),
        )
    return json.loads(out.decode("utf-8", "replace"))


PROJ = "~/dst/project/project.json"


def _proj_read() -> dict:
    _, out, _ = R.sh(f"cat {PROJ} 2>/dev/null")
    try:
        return json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return {"rev": 0, "data": None}


@app.get("/api/project")
def project_get(rev_only: int = 0):
    """Projet partagé (D61) : modèles, architectures, historiques, tests, étiquettes."""
    p = _proj_read()
    return {"rev": p.get("rev", 0), "t": p.get("t")} if rev_only else p


@app.put("/api/project")
def project_put(body: dict = Body(...)):
    """Écrit le projet si personne ne l'a modifié depuis `base_rev` (sinon 409)."""
    cur = _proj_read()
    if int(body.get("base_rev", -1)) != cur.get("rev", 0):
        return JSONResponse(cur, status_code=409)
    new = {
        "rev": cur.get("rev", 0) + 1,
        "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "by": str(body.get("by", ""))[:40],
        "data": body.get("data"),
    }
    rc, _, err = R.sh(
        f"mkdir -p ~/dst/project && cat > {PROJ}.tmp && mv {PROJ}.tmp {PROJ}",
        timeout=60,
        stdin=json.dumps(new, ensure_ascii=False).encode(),
    )
    if rc:
        raise HTTPException(500, f"Écriture impossible : {err[:200]}")
    return {"rev": new["rev"], "t": new["t"]}


@app.post("/api/annot/corriger")
def annot_corriger(body: dict = Body(...)):
    """Enregistre des corrections {id: {ok, lab, text}} et les applique à annot.jsonl."""
    uncache()
    langue = str(body.get("langue", "fr"))
    if not re.fullmatch(r"[a-z]{2}", langue):
        raise HTTPException(400, "Langue invalide")
    if _busy({"annot"}):
        raise HTTPException(409, "Une annotation est en cours : attends sa fin pour corriger.")
    raw = base64.b64encode(json.dumps(body.get("items", {}), ensure_ascii=False).encode()).decode()
    res = _revue(f"corriger --langue {langue} --json {raw}")
    _, out, _ = R.sh(f"cat ~/dst/state/annot_{langue}.json 2>/dev/null")
    try:
        st = json.loads(out.decode("utf-8", "replace"))
        rap = st["report"]
        axes = json.dumps([{"id": i, "classes": c} for i, c in rap["axes_def"]])
        modeles = " ".join(q(f"{i}={n}") for i, n in enumerate(rap["models"]))
        R.sh(
            f"cd ~/dst && .venv/bin/python scripts/annoterTextes.py --langue {langue} "
            f"--fusion-seule --modeles {modeles} --axes {q(axes)} "
            f"--confiance {rap.get('seuil', 0.7)} "
            f"--hesitation {rap.get('hesitation', 'drop')}",
            timeout=300,
        )
    except (ValueError, KeyError):
        pass  # pas de rapport : rien à recalculer
    return res


@app.get("/api/columns")
def columns(langue: str = "fr"):
    """Variables réelles pour les modèles : meta.json de la préparation, par famille (D45)."""
    if not re.fullmatch(r"[a-z]{2}", langue):
        raise HTTPException(400, "Langue invalide")
    R.need()
    _, out, _ = R.sh(f"cat ~/dst/data/final/{langue}/meta.json 2>/dev/null")
    try:
        meta = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return {"ready": False, "families": {}}
    return {"ready": True, "families": meta.get("colonnes", {}), "texts": meta.get("textes")}


@app.get("/api/models/viz")
def model_viz(id: str, version: str = "base"):
    """Poids réels, arbre réel ou importances d'un modèle entraîné (viz.json)."""
    if not MODEL_ID.match(id) or not re.fullmatch(r"[A-Za-z0-9]{1,20}", version):
        raise HTTPException(400, "Identifiant invalide")
    R.need()
    _, out, _ = R.sh(f"cat ~/dst/models/{id}/{version}/viz.json 2>/dev/null")
    try:
        return json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        raise HTTPException(404, "Pas encore entraîné")


@app.get("/api/models/exemple")
def model_exemple(id: str, version: str = "base", langue: str = "fr", graine: int = 0):
    """Vraie passe avant sur un texte de validation tiré au hasard."""
    if not MODEL_ID.match(id) or not re.fullmatch(r"[A-Za-z0-9]{1,20}", version):
        raise HTTPException(400, "Identifiant invalide")
    if not re.fullmatch(r"[a-z]{2}", langue):
        raise HTTPException(400, "Langue invalide")
    R.need()
    deploy()
    rc, out, err = R.sh(
        f"cd ~/dst && .venv/bin/python scripts/exemple.py --id {id} --version {version} "
        f"--langue {langue} --graine {int(graine)}",
        timeout=300,
    )
    if rc != 0:
        raise HTTPException(
            500, "Exemple impossible : " + (err or out.decode("utf-8", "replace"))[-200:]
        )
    return json.loads(out.decode("utf-8", "replace"))


@app.get("/api/trained")
def trained():
    """Modèles entraînés présents sur l'instance : [{id, version, kind, acc, ...}]."""
    if not R.on:
        return {"models": []}
    _, out, _ = R.sh(
        'cd ~/dst/models 2>/dev/null && for f in */*/metrics.json; do [ -f "$f" ] && '
        'echo "@@$f" && head -c 400000 "$f" | tr -d \'\\n\' && echo; done; true'
    )
    res = []
    for chunk in out.decode("utf-8", "replace").split("@@")[1:]:
        name, _, body = chunk.partition("\n")
        try:
            m = json.loads(body)
            mid, ver = name.strip().split("/")[:2]
            res.append(
                {
                    "id": mid,
                    "version": ver,
                    "acc": m.get("acc"),
                    "f1": m.get("f1"),
                    "auc": m.get("auc"),
                    "seconds": m.get("seconds"),
                    "n_in": m.get("n_in"),
                    "n_train": m.get("n_train"),
                    "stack": m.get("stack"),
                    "outputs": m.get("outputs"),
                }
            )
        except (ValueError, IndexError):
            pass
    return {"models": res}


@app.post("/api/trained/delete")
def trained_delete(body: dict = Body(...)):
    uncache()
    mid = str(body.get("id", ""))
    if not MODEL_ID.match(mid):
        raise HTTPException(400, "Identifiant invalide")
    if _busy({"train", "archtrain"}):
        raise HTTPException(409, "Un entraînement est en cours.")
    R.need()
    R.sh(f"cd ~/dst && rm -rf models/{mid} state/train_{mid}_*.json")
    return {"ok": True}


@app.get("/api/state/{step}")
def state(step: str):
    if step not in STEPS:
        raise HTTPException(404, "Étape inconnue")
    if not R.on:
        return {}
    return cached(f"state:{step}", 1.0, lambda: _state(step))


def _state(step: str):
    _, out, _ = R.sh(
        f"cd ~/dst/state 2>/dev/null && for f in {step}_*.json; do "
        f'[ -f "$f" ] && echo "@@$f" && cat "$f" && echo; done; true'
    )
    res = {}
    for chunk in out.decode("utf-8", "replace").split("@@")[1:]:
        name, _, body = chunk.partition("\n")
        try:
            res[name.strip()[:-5].split("_", 1)[1]] = json.loads(body)
        except Exception:
            pass
    return res


# ---------------------------------------------------------------- API : données sur l'instance
DATA_CATS = {
    "humain": "Textes humains",
    "annot": "Annotations",
    "ia": "Textes IA",
    "final": "Données préparées",
    "tmp": "Fichiers temporaires",
}
# étape dont l'état est lié à chaque catégorie de données
CAT_STEP = {"humain": "human", "annot": "annot", "ia": "ia", "final": "clean", "tmp": "clean"}
SAFE = re.compile(r"^data/[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)?(/[A-Za-z0-9_.-]+)?$")


def _du(cmd: str) -> dict:
    """Exécute un `du -sb` et renvoie {chemin: octets}."""
    _, out, _ = R.sh(cmd)
    res = {}
    for line in out.decode("utf-8", "replace").splitlines():
        size, _, path = line.partition("\t")
        if size.isdigit():
            res[path] = int(size)
    return res


@app.get("/api/models")
def models():
    """Modèles de langage réellement installés dans Ollama : [{name, size}]."""
    if not R.on:
        return {"models": []}
    rc, out, _ = R.sh(f"curl -fsS -m 5 {OLLAMA_URL}/api/tags")
    if rc != 0:
        return {"models": [], "ollama": False}
    try:
        tags = json.loads(out.decode("utf-8", "replace")).get("models", [])
    except ValueError:
        tags = []
    return {"ollama": True, "models": [{"name": m["name"], "size": m.get("size", 0)} for m in tags]}


@app.get("/api/data")
def data():
    return cached("data", 8, _data)


def _data():
    """Ce qui existe VRAIMENT sur l'instance (et non ce que le navigateur croit)."""
    if not R.on:
        return {"disk": {}, "items": []}
    sizes = _du(
        "cd ~/dst 2>/dev/null && du -b --max-depth=2 data logs state 2>/dev/null; "
        "du -sb .venv ~/.cache/huggingface 2>/dev/null; true"
    )
    _, out, _ = R.sh("df -B1 --output=size,used,avail ~ | tail -1")
    t = (out.decode().split() + ["0", "0", "0"])[:3]
    disk = {"size": int(t[0]), "used": int(t[1]), "avail": int(t[2])}
    items = []
    for path, b in sorted(sizes.items()):
        parts = path.split("/")
        if parts[0] == "data" and len(parts) == 3:
            cat, name = parts[1], parts[2]
            lang = name if re.fullmatch(r"[a-z]{2}", name) else ""
            label = DATA_CATS.get(cat, "Autre (" + cat + ")")
            items.append(
                {
                    "id": path,
                    "kind": "path",
                    "cat": cat,
                    "lang": lang,
                    "bytes": b,
                    "label": label + (f" · {name}" if name else ""),
                }
            )
        elif path == "data" or path in ("logs", "state"):
            continue
        elif path == "data/tmp" or (
            parts[0] == "data" and len(parts) == 2 and parts[1] not in DATA_CATS
        ):
            items.append(
                {
                    "id": path,
                    "kind": "path",
                    "cat": parts[1],
                    "lang": "",
                    "bytes": b,
                    "label": DATA_CATS.get(parts[1], "Autre (" + parts[1] + ")"),
                }
            )
    for path, b in sizes.items():
        if path == ".venv":
            items.append(
                {
                    "id": "env",
                    "kind": "env",
                    "cat": "env",
                    "lang": "",
                    "bytes": b,
                    "label": "Environnement Python",
                }
            )
        elif path.endswith(".cache/huggingface"):
            items.append(
                {
                    "id": "models",
                    "kind": "models",
                    "cat": "models",
                    "lang": "",
                    "bytes": b,
                    "label": "Modèles téléchargés",
                }
            )
    logs = sizes.get("logs", 0) + sizes.get("state", 0)
    if logs:
        items.append(
            {
                "id": "logs",
                "kind": "logs",
                "cat": "logs",
                "lang": "",
                "bytes": logs,
                "label": "Journaux et états des travaux",
            }
        )
    # métadonnées des jeux préparés (nombre de textes), et état de la collecte (textes gardés)
    _, out, _ = R.sh(
        "cd ~/dst && for f in data/final/*/meta.json state/human_*.json "
        'state/annot_*.json state/ia_*.json; do [ -f "$f" ] && '
        'echo "$f $(head -c 16000 "$f" | tr -d \'\\n\')"; done; true'
    )
    info_ = {}
    for line in out.decode("utf-8", "replace").splitlines():
        f, _, raw = line.partition(" ")
        try:
            info_[f] = json.loads(raw)
        except ValueError:
            continue
    for it in items:
        if it["cat"] == "final" and it["lang"]:
            m = info_.get(f"data/final/{it['lang']}/meta.json", {})
            it["texts"] = m.get("apres")
        if it["cat"] == "ia" and it["lang"]:
            st = info_.get(f"state/ia_{it['lang']}.json", {})
            it["texts"] = st.get("done")
        if it["cat"] == "annot" and it["lang"]:
            st = info_.get(f"state/annot_{it['lang']}.json", {})
            it["texts"] = (st.get("report") or {}).get("n")
        if it["cat"] == "humain" and it["lang"]:
            st = info_.get(f"state/human_{it['lang']}.json", {})
            it["texts"] = st.get("docs_kept")
    return {"disk": disk, "items": items}


def _busy(steps) -> str:
    for j in JOBS.values():
        if (j["step"] in steps or "all" in steps) and status(j) == "running":
            return j["label"]
    return ""


@app.post("/api/data/delete")
def data_delete(body: dict = Body(...)):
    """Supprime une catégorie de données (refusé si un travail concerné tourne)."""
    uncache()
    R.need()
    kind, ident = body.get("kind"), str(body.get("id", ""))
    if kind == "path":
        if not SAFE.match(ident) or ".." in ident:
            raise HTTPException(400, "Chemin refusé.")
        cat = ident.split("/")[1].split(".")[0]
        busy = _busy({CAT_STEP.get(cat, "all")})
        if busy:
            raise HTTPException(409, f"Travail en cours : {busy}. Arrête-le d'abord.")
        cmd = f"cd ~/dst && rm -rf -- '{ident}'"
        lang = ident.split("/")[2] if ident.count("/") == 2 else ""
        if CAT_STEP.get(cat) and re.fullmatch(r"[a-z]{2}", lang):
            cmd += f" && rm -f state/{CAT_STEP[cat]}_{lang}.json"
        elif ident == "data/tmp":
            cmd += " && mkdir -p data/tmp"
    elif kind in ("env", "models", "logs"):
        busy = _busy({"all"})
        if busy:
            raise HTTPException(409, f"Travail en cours : {busy}. Arrête-le d'abord.")
        cmd = {
            "env": "cd ~/dst && rm -rf .venv .env_ok",
            "models": "rm -rf ~/.cache/huggingface",
            "logs": "cd ~/dst && rm -rf logs/* state/*",
        }[kind]
        if kind == "logs":
            JOBS.clear()
    else:
        raise HTTPException(400, "Type inconnu.")
    rc, _, err = R.sh(cmd, timeout=600)
    if rc != 0:
        raise HTTPException(500, f"Suppression impossible : {err.strip()}")
    R.cache = (0.0, {})  # l'état « environnement installé » doit être relu
    return {"ok": True}


HF_TOKEN = re.compile(r"^hf_[A-Za-z0-9]{20,}$")


@app.post("/api/hf")
def hf_token(body: dict = Body(...)):
    """Enregistre le jeton Hugging Face sur l'instance (~/.cache/huggingface/token)."""
    R.need()
    token = str(body.get("token", "")).strip()
    if not HF_TOKEN.match(token):
        raise HTTPException(400, "Ce n'est pas un jeton Hugging Face (il commence par « hf_ »).")
    rc, _, err = R.sh(
        "umask 077 && mkdir -p ~/.cache/huggingface && "
        f"printf %s {q(token)} > ~/.cache/huggingface/token"
    )
    if rc != 0:
        raise HTTPException(500, f"Enregistrement impossible : {err.strip()}")
    name = ""
    if info(True)["setup"][
        "env"
    ]:  # vérification auprès de Hugging Face (si l'environnement existe déjà)
        rc, out, _ = R.sh(
            '~/dst/.venv/bin/python -c "from huggingface_hub import HfApi;'
            "print(HfApi().whoami()['name'])\"",
            timeout=60,
        )
        if rc != 0:
            R.sh("rm -f ~/.cache/huggingface/token")
            R.cache = (0.0, {})
            raise HTTPException(
                400, "Jeton refusé par Hugging Face : vérifie-le (droits « read »)."
            )
        name = out.decode().strip()
    R.cache = (0.0, {})
    return {"ok": True, "user": name}


@app.exception_handler(Exception)
async def internal_error(request, exc):
    """Erreur imprévue : on renvoie son vrai message au lieu de « Erreur 500 »."""
    return JSONResponse(
        {"detail": f"Erreur interne : {type(exc).__name__} : {exc}"}, status_code=500
    )


@app.middleware("http")
async def no_cache(request, call_next):
    """Les pages sont relues à chaque visite (pas d'ancienne version gardée)."""
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
    return resp


# (en dernier : sinon il masque les routes /api/ définies après lui)
app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
