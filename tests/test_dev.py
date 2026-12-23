"""Page développeur (moteur/dev.py, ignoré par git) : testée sur un dépôt temporaire, avec un
dépôt distant local. Sans ce fichier (clone public), les tests sont simplement sautés."""
import subprocess
from datetime import datetime

import pytest

dev = pytest.importorskip("dev")


def _g(racine, *args):
    subprocess.run(["git", *args], cwd=racine, check=True, capture_output=True, text=True)


@pytest.fixture()
def depot(tmp_path):
    distant = tmp_path / "distant.git"
    distant.mkdir()
    _g(distant, "init", "--bare", "-b", "main")
    racine = tmp_path / "dst"
    racine.mkdir()
    _g(racine, "init", "-b", "main")
    _g(racine, "config", "user.name", "Testeur")
    _g(racine, "config", "user.email", "t@example.org")
    _g(racine, "remote", "add", "origin", str(distant))
    (racine / ".gitignore").write_text("espace/\n", encoding="utf-8")
    (racine / "README.md").write_text(
        "# DST\n\n## Changelog depuis le dernier push\n- **Un** point\n- Un autre\n\n## Fin\nx\n",
        encoding="utf-8")
    _g(racine, "add", "-A")
    _g(racine, "commit", "-m", "Premier commit")
    return racine


def test_pas_un_depot(tmp_path):
    with pytest.raises(dev.ErreurGit, match="pas un dépôt git"):
        dev.etat(tmp_path)


def test_incoherences_et_statut(depot):
    (depot / "espace").mkdir()
    (depot / "espace" / "projet.json").write_text("{}", encoding="utf-8")
    (depot / "oubli.txt").write_text("glissé par erreur", encoding="utf-8")
    (depot / ".env").write_text("CLE=1", encoding="utf-8")
    (depot / "sauvegarde.zip").write_bytes(b"PK")
    e = dev.etat(depot)
    par_fichier = {i["fichier"]: i["niveau"] for i in e["incoherences"] if i["fichier"]}
    assert par_fichier["oubli.txt"] == "attention"
    assert par_fichier[".env"] == "danger"
    assert par_fichier["sauvegarde.zip"] == "attention"
    assert "espace/projet.json" not in par_fichier and "espace/" in e["ignores"]
    assert "oubli.txt" in e["statut_texte"] and e["branche"] == "main"


def test_ajouter_enregistrer_et_arbre(depot):
    with pytest.raises(dev.ErreurGit, match="Rien à enregistrer"):
        dev.enregistrer("Message", depot)
    dev.creer_dev(depot)
    (depot / "a.txt").write_text("a", encoding="utf-8")
    assert "a.txt" in dev.tout_ajouter(depot)
    with pytest.raises(dev.ErreurGit, match="au moins un point"):
        dev.enregistrer("   ", depot)
    dev.enregistrer("Ajout de a\n\n- détail", depot)
    a = dev.arbre(depot, 8)
    assert [c["titre"] for c in a["commits"]] == ["Ajout de a", "Premier commit"]
    assert a["commits"][0]["col"] == a["commits"][1]["col"] == 0
    assert a["commits"][0]["liens"] == [{"vers": 1, "col": 0}] and a["total"] == 2
    assert len(dev.arbre(depot, 1)["commits"]) == 1
    assert dev.arbre(depot, 1)["commits"][0]["liens"][0]["vers"] is None
    d = dev.commit(a["commits"][0]["hash"], depot)
    assert d["message"].startswith("Ajout de a\n\n- détail") and "a.txt" in "".join(d["fichiers"])
    with pytest.raises(dev.ErreurGit, match="invalide"):
        dev.commit("; rm -rf /", depot)


def test_fusion_et_arbre_a_deux_voies(depot):
    with pytest.raises(dev.ErreurGit, match="main.*dev"):
        dev.fusionner(depot)
    dev.creer_dev(depot)
    (depot / "b.txt").write_text("b", encoding="utf-8")
    dev.tout_ajouter(depot)
    dev.enregistrer("Travail sur dev", depot)
    (depot / "c.txt").write_text("c", encoding="utf-8")
    with pytest.raises(dev.ErreurGit, match="ne sont pas enregistrées"):
        (depot / "b.txt").write_text("b2", encoding="utf-8")
        dev.fusionner(depot)
    dev.tout_ajouter(depot)
    dev.enregistrer("Suite", depot)
    assert "fusionnée" in dev.fusionner(depot)
    assert dev.etat(depot)["branche"] == "dev"
    assert "Rien à fusionner" in dev.fusionner(depot)
    commits = dev.arbre(depot, 8)["commits"]
    assert len(commits[0]["parents"]) == 2 and commits[0]["titre"] == "Fusion de dev dans main"
    assert {c["col"] for c in commits} == {0, 1}
    assert (depot / "b.txt").read_text(encoding="utf-8") == "b2"


def test_conflit_annule(depot):
    dev.creer_dev(depot)
    (depot / "x.txt").write_text("dev\n", encoding="utf-8")
    dev.tout_ajouter(depot)
    dev.enregistrer("x sur dev", depot)
    _g(depot, "checkout", "main")
    (depot / "x.txt").write_text("main\n", encoding="utf-8")
    _g(depot, "add", "-A")
    _g(depot, "commit", "-m", "x sur main")
    _g(depot, "checkout", "dev")
    with pytest.raises(dev.ErreurGit, match="Conflit"):
        dev.fusionner(depot)
    e = dev.etat(depot)
    assert e["branche"] == "dev" and "MERGE_HEAD" not in e["statut_texte"]


def test_pousser(depot):
    dev.creer_dev(depot)
    (depot / "d.txt").write_text("d", encoding="utf-8")
    dev.tout_ajouter(depot)
    dev.enregistrer("Pour le distant", depot)
    assert dev.etat(depot)["non_pousses"]
    dev.pousser(depot)
    assert not dev.etat(depot)["non_pousses"]
    (depot / ".env").write_text("CLE=1", encoding="utf-8")
    dev.tout_ajouter(depot)
    with pytest.raises(dev.ErreurGit, match="secret"):
        dev.pousser(depot)


def test_changelog(depot):
    assert dev.lire_changelog(depot).startswith("- **Un** point")
    dev.vider_changelog(depot)
    texte = (depot / "README.md").read_text(encoding="utf-8")
    assert "Rien de nouveau" in texte and "## Fin\nx" in texte and "Un autre" not in texte


def test_modele_de_commit(depot):
    modele = dev.message_propose(datetime(2026, 12, 22, 15, 10))
    assert modele == "Mise à jour DST (22/12/2026 15:10) :\n\nfix : \nfeat : \ndoc : "
    (depot / "a.txt").write_text("a", encoding="utf-8")
    dev.tout_ajouter(depot)
    with pytest.raises(dev.ErreurGit, match="au moins un point"):
        dev.enregistrer(modele, depot)
    dev.enregistrer(modele.replace("fix : ", "fix : un bug").replace("doc : ", "doc :\n- a"),
                    depot, datetime(2026, 12, 23, 8, 0))
    message = dev.commit(dev.arbre(depot, 1)["commits"][0]["hash"], depot)["message"]
    assert message.strip() == "Mise à jour DST (23/12/2026 08:00) :\n\nfix : un bug\ndoc :\n- a"


def test_routes(client):
    assert client.get("/api/dev/present").json() == {"present": True}
    rep = client.get("/api/dev/arbre?n=abc")
    assert rep.status_code == 422 and "nombre" in rep.json()["detail"]
    assert client.get("/api/dev/etat").status_code == 422


def test_pensebete_lecture_et_coches(tmp_path):
    import dev
    assert dev.lire_pensebete(tmp_path)["present"] is False
    (tmp_path / dev.PENSE_BETE).write_text("Intro\n[ ] Premier point\n[ ] Second point\nfin\n",
                                           encoding="utf-8")
    p = dev.lire_pensebete(tmp_path)
    assert p["present"] and [i["texte"] for i in p["items"]] == ["Premier point", "Second point"]
    assert not any(i["fait"] for i in p["items"])
    assert dev.cocher("Second point", True, tmp_path)["items"][1]["fait"]
    # une retouche du fichier garde la coche de la case qui subsiste
    (tmp_path / dev.PENSE_BETE).write_text("[ ] Second point\n", encoding="utf-8")
    assert dev.lire_pensebete(tmp_path)["items"][0]["fait"]
    assert not dev.cocher("Second point", False, tmp_path)["items"][0]["fait"]
    with pytest.raises(dev.ErreurGit):
        dev.cocher("Inconnu", True, tmp_path)
