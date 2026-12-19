"""Modèles nommés : création, nom, suppression ; modèle jamais calculé retiré."""


def test_regression_modele_vide_retire_a_la_page_suivante(client, dinosaures):
    m = client.post("/api/regression/modeles", json={"kind": "ridge"}).json()
    liste = client.get("/api/regression/resumes").json()
    assert any(x["id"] == m["id"] for x in liste)          # sans « garder » : rien n'est retiré
    liste = client.get("/api/regression/resumes", params={"garder": ""}).json()
    assert not any(x["id"] == m["id"] for x in liste)


def test_modele_ouvert_est_garde(client, dinosaures):
    m = client.post("/api/regression/modeles", json={"kind": "lasso"}).json()
    liste = client.get("/api/regression/resumes", params={"garder": m["id"]}).json()
    assert any(x["id"] == m["id"] for x in liste)
    client.delete(f"/api/regression/{m['id']}")


def test_modele_renomme_n_est_pas_retire(client, dinosaures):
    m = client.post("/api/regression/modeles", json={"kind": "ridge"}).json()
    client.put(f"/api/regression/modeles/{m['id']}", json={"nom": "Mon ridge"})
    liste = client.get("/api/regression/resumes", params={"garder": ""}).json()
    assert any(x["id"] == m["id"] for x in liste)
    client.delete(f"/api/regression/{m['id']}")


def test_clustering_vide_retire(client, dinosaures):
    m = client.post("/api/clustering/modeles", json={"kind": "kmeans"}).json()
    liste = client.get("/api/clustering/resumes", params={"garder": ""}).json()
    assert not any(x["id"] == m["id"] for x in liste)
