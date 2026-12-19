"""Outils communs des tests : DST est copié dans un dossier temporaire, pour que les tests ne
touchent jamais au dossier « espace » de l'utilisateur (les projets, les modèles)."""
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
COPIE = Path(tempfile.mkdtemp(prefix="dst_tests_"))
shutil.copytree(RACINE / "moteur", COPIE / "moteur")
shutil.copytree(RACINE / "exemples", COPIE / "exemples")
shutil.copytree(RACINE / "web", COPIE / "web")
shutil.copy(RACINE / "README.md", COPIE / "README.md")
sys.path.insert(0, str(COPIE / "moteur"))


@pytest.fixture(scope="session")
def client():
    """Un client HTTP branché directement sur l'application, sans serveur ni réseau."""
    from fastapi.testclient import TestClient
    import server
    return TestClient(server.app, base_url="http://127.0.0.1:8000")


@pytest.fixture(scope="module")
def dinosaures(client):
    """Le projet d'exemple « Dinosaures » ouvert (rouvert pour chaque fichier de tests), et son tableau lu par pandas."""
    import pandas as pd
    rep = client.post("/api/projets/exemple")
    assert rep.status_code == 200, rep.text
    client.post("/api/parametres", json={"gigo": False})   # les tests posent leurs propres cas
    brut = pd.read_csv(RACINE / "exemples" / "dinosaures.csv", sep=";", decimal=",",
                       encoding="utf-8-sig")
    return brut


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(COPIE, ignore_errors=True)
