"""Ressources facultatives de la carte : préparation des fichiers téléchargés (serveur local de test)."""
import functools
import http.server
import io
import json
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest

MOTEUR = Path(__file__).resolve().parent.parent / "moteur"


@pytest.fixture
def serveur(tmp_path):
    """Un petit serveur local qui joue le rôle d'internet (les vrais téléchargements ne sont pas testables ici)."""
    gestionnaire = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    gestionnaire.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestionnaire)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _lancer(ident, url, monkeypatch, tmp_path):
    import ressources
    monkeypatch.setattr(ressources, "DOSSIER", tmp_path / "res")
    ressources.telecharger(ident, url)
    return ressources


def test_contours_arrondis_et_noms():
    import ressources
    brut = {"features": [
        {"properties": {"name": "Rhône", "admin": "France"},
         "geometry": {"type": "Polygon", "coordinates": [[[0.123456, 1.987654], [0.1234, 1.9877],
                                                           [2.5, 3.5], [0.123456, 1.987654]]]}},
        {"properties": {"name": "Point"}, "geometry": {"type": "Point", "coordinates": [0, 0]}}]}
    sortie = ressources.contours(brut, 2)
    assert len(sortie) == 1 and sortie[0]["n"] == "Rhône"
    anneau = sortie[0]["g"]["c"][0]
    assert anneau[0] == [0.12, 1.99] and anneau[1] == [2.5, 3.5]      # points confondus fusionnés


def test_telechargement_contours(serveur, monkeypatch, tmp_path):
    dossier, url = serveur
    (dossier / "d.geojson").write_text(json.dumps({"features": [
        {"properties": {"nom": "Ain"}, "geometry": {"type": "Polygon", "coordinates": [
            [[5.0, 46.0], [6.0, 46.0], [6.0, 47.0], [5.0, 46.0]]]}}]}), encoding="utf-8")
    res = _lancer("departements", url + "/d.geojson", monkeypatch, tmp_path)
    assert res.installee("departements") and res.taille("departements") > 0
    assert json.loads(res.chemin("departements").read_text(encoding="utf-8"))[0]["n"] == "Ain"
    res.supprimer("departements")
    assert not res.installee("departements")


def test_telechargement_relief(serveur, monkeypatch, tmp_path):
    PIL = pytest.importorskip("PIL.Image")
    dossier, url = serveur
    tif = io.BytesIO()
    PIL.new("RGB", (360, 180), (120, 160, 90)).save(tif, "TIFF")
    with zipfile.ZipFile(dossier / "r.zip", "w") as z:
        z.writestr("NE1_50M_SR_W.tif", tif.getvalue())
    res = _lancer("relief", url + "/r.zip", monkeypatch, tmp_path)
    image = PIL.open(res.chemin("relief"))
    assert image.size == (3200, 1600) and image.format == "JPEG"


def test_telechargement_echec_lisible(tmp_path):
    """Sans connexion, le programme s'arrête avec un message français (et sans trace Python)."""
    r = subprocess.run([sys.executable, str(MOTEUR / "ressources.py"), "departements",
                        "http://127.0.0.1:9/inexistant"], capture_output=True, text=True)
    assert r.returncode != 0 and "Le téléchargement a échoué" in r.stderr
    assert "Traceback" not in r.stderr


def test_api_ressources(client):
    liste = client.get("/api/ressources").json()
    assert {r["id"] for r in liste} == {"relief", "regions", "departements"}
    assert client.get("/api/ressources/fichier/regions").status_code == 404
    assert client.post("/api/ressources/telecharger", json={"id": "x"}).status_code == 400
    env = client.get("/api/env").json()
    assert {c["id"] for c in env["categories"]} >= {"necessaire", "modeles", "texte", "carte"}
    assert all(o["cat"] for o in env["outils"])
    disque = client.get("/api/disque").json()
    assert disque["total"] > 0 and all(s["octets"] > 0 for s in disque["segments"])


def test_desinstallation_sans_orphelins():
    """On retire l'outil et ce que lui seul réclamait, jamais ce dont un autre outil a besoin."""
    import desinstallation as d
    installes = d._installes()
    if "optuna" not in installes or "sqlalchemy" not in installes:
        pytest.skip("optuna absent")
    garde = ["pandas", "numpy", "scikit-learn", "scipy", "optuna", "fastapi", "starlette",
             "uvicorn", "psutil"]
    liste = d.a_retirer("optuna", garde)
    assert "optuna" in liste and "sqlalchemy" in liste
    assert "numpy" not in liste and "pandas" not in liste and "pip" not in liste
    assert "pydantic" not in liste and "starlette" not in liste     # réclamés par le serveur
    # une bibliothèque commune à deux outils reste tant que l'autre est installé
    assert "numpy" not in d.a_retirer("scipy", garde)
    assert d.a_retirer("paquet-inexistant", garde) == []
