"""Fait exécuter par R le code R que DST génère, et dit ce qui a planté.

Ce n'est pas un test automatique (R n'existe pas dans l'environnement de développement) : à lancer
sur un ordinateur où R est installé, depuis le dossier de DST :

    .venv\\Scripts\\python.exe tests\\verifier_code_r.py        (Windows)
    python tests/verifier_code_r.py                            (ailleurs)

Il ouvre le projet d'exemple dans une copie temporaire (tes projets ne sont pas touchés), ajoute
une série d'analyses à l'exploitation, extrait le code R de chaque bloc et l'exécute dans R. Les
paquets R manquants sont installés depuis internet (CRAN) : la première fois, cela prend du temps.
À la fin : une ligne par bloc (OK, ou l'erreur de R), et un fichier `rapport_code_r.txt`.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CAS = [
    ("Univariée quantitative", "univarie", {"variable": "poids_kg"}),
    ("Univariée qualitative", "univarie", {"variable": "alimentation"}),
    ("Bivariée quanti × quanti", "bivarie", {"a": "poids_kg", "b": "longueur_m"}),
    ("Bivariée quanti × quali", "bivarie", {"a": "poids_kg", "b": "alimentation"}),
    ("Bivariée quali × quali", "bivarie", {"a": "alimentation", "b": "periode"}),
    ("Corrélations", "correlations", {"variables": ["poids_kg", "longueur_m", "vitesse_kmh"]}),
    ("ACP", "acp", {"variables": ["poids_kg", "longueur_m", "vitesse_kmh"],
                    "colorer": "alimentation"}),
    ("AFCM", "afcm", {"variables": ["alimentation", "periode", "habitat"]}),
    ("t-SNE", "tsne", {"variables": ["poids_kg", "longueur_m", "vitesse_kmh"],
                       "colorer": "alimentation", "perplexite": 20}),
    ("Carte", "carte", {"lat": "latitude", "lon": "longitude", "couleur": "alimentation"}),
    ("Série temporelle", "serie", {"date": "date_decouverte", "valeur": "poids_kg"}),
]


def trouver_rscript():
    chemin = shutil.which("Rscript")
    if chemin:
        return chemin
    modeles = [r"C:\Program Files\R\R-*\bin\Rscript.exe",
               r"C:\Program Files\R\R-*\bin\x64\Rscript.exe",
               "/usr/local/bin/Rscript", "/Library/Frameworks/R.framework/Resources/bin/Rscript"]
    for m in modeles:
        trouves = sorted(glob.glob(m))
        if trouves:
            return trouves[-1]
    return None


def preparer():
    """Copie de DST dans un dossier temporaire, projet d'exemple ouvert, blocs ajoutés."""
    try:
        from fastapi.testclient import TestClient
    except ImportError:
        sys.exit("Il manque `httpx` : lance  pip install -r requirements-dev.txt  puis recommence.")
    if "reglages" in sys.modules or "server" in sys.modules:
        sys.exit("DST est déjà chargé dans ce Python : le script toucherait à ton vrai espace. "
                 "Relance Python (ou le noyau Spyder) puis recommence.")
    copie = Path(tempfile.mkdtemp(prefix="dst_verif_r_"))
    for nom in ("moteur", "exemples", "web"):
        shutil.copytree(RACINE / nom, copie / nom)
    shutil.copy(RACINE / "README.md", copie / "README.md")
    sys.path.insert(0, str(copie / "moteur"))
    import server
    assert Path(server.prefs.ESPACE).is_relative_to(copie), "espace inattendu"
    client = TestClient(server.app, base_url="http://127.0.0.1:8000",
                        raise_server_exceptions=False)
    client.post("/api/projets/exemple")
    client.post("/api/parametres", json={"gigo": False})
    ignores = []
    for nom, type_, params in CAS:
        rep = client.post("/api/exploitation/ajouter",
                          json={"lot": [{"type": type_, "params": params, "elements": None}]})
        if rep.status_code != 200:
            try:
                raison = rep.json().get("detail", rep.text)
            except ValueError:
                raison = ("erreur interne de DST (lance plutôt ce script avec le Python du "
                          "dossier .venv, où DST et ses outils sont installés)")
            ignores.append((nom, raison))
    return client, copie, ignores


def ecrire_projet(client, dossier):
    fichiers = client.get("/api/exploitation/apercu").json()["fichiers"]
    for f in fichiers:
        chemin = dossier / f["chemin"]
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(f["contenu"], encoding="utf-8")
    donnees = client.get("/api/exploitation/donnees")
    nom = re.search(r'filename="?([^";]+)', donnees.headers.get("content-disposition", ""))
    (dossier / "data").mkdir(exist_ok=True)
    (dossier / "data" / (nom.group(1) if nom else "donnees.csv")).write_bytes(donnees.content)
    return [dossier / f["chemin"] for f in fichiers]


def blocs_r(chemin):
    texte = chemin.read_text(encoding="utf-8")
    if chemin.suffix.lower() == ".rmd":
        return [(m.group(1).strip() or "bloc", m.group(2))
                for m in re.finditer(r"```\{r([^}]*)\}\n(.*?)```", texte, re.S)
                if "include=FALSE" not in m.group(1).replace(" ", "")]
    return [(chemin.name, texte)]


def main():
    rscript = trouver_rscript()
    if not rscript:
        sys.exit("R (Rscript) est introuvable. Installe R depuis https://cran.r-project.org puis "
                 "recommence.")
    client, copie, ignores = preparer()
    travail = Path(tempfile.mkdtemp(prefix="dst_verif_r_exec_"))
    fichiers = ecrire_projet(client, travail)
    blocs = []
    for f in fichiers:
        if f.suffix.lower() in (".rmd", ".r"):
            blocs += blocs_r(f)
    # Rscript n'a pas de fenêtre pour choisir un miroir : on le fixe ici (pas dans le code DST).
    pilote = ["pdf(NULL)", "options(warn = 1)",
              'options(repos = c(CRAN = "https://cloud.r-project.org"))']
    for i, (nom, code) in enumerate(blocs):
        (travail / f"bloc_{i}.R").write_text(code, encoding="utf-8")
        pilote.append(f'r <- try(source("bloc_{i}.R", echo = FALSE), silent = TRUE)')
        pilote.append(f'cat(if (inherits(r, "try-error")) paste0("ERREUR\\t{i}\\t", '
                      'gsub("\\n", " ", as.character(r))) else "OK\\t' + str(i) + '", '
                      '"\\n", sep = "")')
    (travail / "pilote.R").write_text("\n".join(pilote), encoding="utf-8")
    print(f"R : {rscript}\nDossier de travail : {travail}\nExécution de {len(blocs)} bloc(s)…\n")
    r = subprocess.run([rscript, "--vanilla", "pilote.R"], cwd=travail, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    lignes = []
    for ligne in r.stdout.splitlines():
        m = re.match(r"(OK|ERREUR)\t(\d+)(?:\t(.*))?", ligne)
        if m:
            nom = blocs[int(m.group(2))][0]
            detail = f" : {m.group(3)[:300]}" if m.group(3) else ""
            lignes.append(f"[{m.group(1)}] {nom}{detail}")
    for nom, raison in ignores:
        lignes.append(f"[NON GÉNÉRÉ] {nom} : {raison}")
    rapport = "\n".join(lignes + (["", "Avertissements de R :", r.stderr[-3000:].strip()]
                                  if "arning" in r.stderr or "vis" in r.stderr else []))
    print(rapport)
    (RACINE / "rapport_code_r.txt").write_text(rapport + "\n", encoding="utf-8")
    shutil.rmtree(copie, ignore_errors=True)
    bons = sum(1 for x in lignes if x.startswith("[OK]"))
    print(f"\n{bons} bloc(s) sur {len(blocs)} sans erreur. Rapport : rapport_code_r.txt")
    return 0 if bons == len(blocs) and not ignores else 1


if __name__ == "__main__":
    os.chdir(RACINE)
    code = main()
    if "IPython" not in sys.modules:   # dans Spyder, pas de « SystemExit » affiché pour rien
        sys.exit(code)
