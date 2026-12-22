"""Un classeur « réaliste » : feuille de notes en premier, titre au-dessus du tableau, ligne
TOTAL (relecture du 22/12, X03)."""
import io


def _classeur():
    import openpyxl
    classeur = openpyxl.Workbook()
    notes = classeur.active
    notes.title = "Notes"
    notes["A1"] = "Factures de l'année, voir la feuille Ventes"
    ventes = classeur.create_sheet("Ventes")
    ventes.append(["Chiffre d'affaires 2026"])
    ventes.append([])
    ventes.append(["Client", "Montant", "Mois"])
    for i in range(12):
        ventes.append([f"C{i % 3}", 100 + i, i + 1])
    ventes.append(["TOTAL", 1266, None])
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()


def test_classeur_realiste(client):
    client.post("/api/projets/nouveau", json={"nom": "classeur"})
    rep = client.post("/api/projet/fichier?nom=ventes.xlsx", content=_classeur())
    assert rep.status_code == 200, rep.text
    e = rep.json()
    assert e["reglages"]["feuille"] == "Ventes" and e["reglages"]["ligne_entete"] == 3
    assert [c["nom"] for c in e["colonnes"]] == ["Client", "Montant", "Mois"]
    assert e["lignes"] == 13 and e["totaux"] == [13]
    e = client.post("/api/projet/reglages", json={"sans_total": True}).json()
    assert e["lignes"] == 12 and e["totaux"] == []
    assert next(c for c in e["colonnes"] if c["nom"] == "Montant")["type"].startswith("quantit")
    import donnees
    import exportr
    from reglages import DOSSIER
    proj = donnees._lire_json(DOSSIER / "projet.json")
    code = exportr._lecture(proj, ["Client", "Montant", "Mois"])
    assert "skip = 2" in code and "sous[- ]?total" in code
    e = client.post("/api/projet/reglages", json={"feuille": "Notes"}).json()
    assert e["reglages"]["ligne_entete"] == 1


def test_l_exemple_articles_est_pret_a_analyser(client):
    client.post("/api/projets/exemple", json={"jeu": "articles"})
    assert client.get("/api/projet").json()["a_verifier"] == 0
    client.post("/api/projets/exemple")


def test_l_import_dit_combien_de_lignes_sont_gardees(client):
    client.post("/api/projets/nouveau", json={"nom": "gardees"})
    client.post("/api/projet/fichier?nom=a.csv", content=b"v;n\na;1\na;1\nb;2\n")
    assert client.get("/api/projet").json()["lignes_gardees"] is None
    client.post("/api/verification/operation", json={"op": "doublons", "col": "*"})
    e = client.get("/api/projet").json()
    assert e["lignes"] == 3 and e["lignes_gardees"] == 2
