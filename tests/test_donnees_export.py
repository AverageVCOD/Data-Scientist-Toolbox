"""Export CSV et opérations de nettoyage."""
import csv
import io



def test_export_csv_sans_decimales_sur_les_entiers_avec_vides(client, tmp_path):
    """Une colonne d'entiers avec des cases vides s'écrit 2013, jamais 2013,0."""
    lignes = [["id", "annee", "x"]] + [[str(i), "" if i % 5 == 0 else str(2000 + i), str(i * 1.5)]
                                       for i in range(1, 60)]
    flux = io.StringIO()
    csv.writer(flux, delimiter=";").writerows(lignes)
    fichier = tmp_path / "essai.csv"
    fichier.write_text(flux.getvalue(), encoding="utf-8")
    assert client.post("/api/projets/nouveau", json={"nom": "essai export"}).status_code == 200
    rep = client.post("/api/projet/fichier", params={"nom": "essai.csv"},
                      content=fichier.read_bytes())
    assert rep.status_code == 200, rep.text
    exp = client.get("/api/projet/export", params={"nom": "essai"})
    assert exp.status_code == 200, exp.text
    texte = exp.content.decode("utf-8-sig")
    assert "2001" in texte and "2001,0" not in texte and "2001.0" not in texte
    ex = [c["exemples"] for c in client.get("/api/projet").json()["colonnes"]
          if c["orig"] == "annee"][0]
    assert all("." not in v for v in ex)


def test_forcer_en_nombre_sans_reglage_global(client, dinosaures):
    """Le bouton « Forcer en nombre » marche sans activer « Forcer les types »."""
    client.post("/api/parametres", json={"forcer_types": False})
    diag = client.get("/api/verification").json()
    assert diag["forcer_actif"] is False
    if diag["forcables"]:
        col = diag["forcables"][0]["nom"]
        rep = client.post("/api/verification/operation",
                          json={"op": "nombre", "col": col, "force": True})
        assert rep.status_code == 200, rep.text
