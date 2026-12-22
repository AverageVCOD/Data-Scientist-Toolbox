"""« Arrêter ce calcul » : le calcul s'arrête entre deux étapes et rien n'est enregistré."""


def test_un_calcul_arrete_n_enregistre_rien(client, dinosaures):
    corps = {"variables": ["longueur_m", "poids_kg"]}
    mid = client.post("/api/clustering/modeles", json={"kind": "kmeans", "nom": "arrêt"}).json()
    mid = mid["id"]
    assert client.post("/api/calcul/essai-arret/arreter").status_code == 200
    rep = client.post(f"/api/clustering/{mid}", json=corps, headers={"X-Calcul": "essai-arret"})
    assert rep.status_code == 422 and "arrêté" in rep.json()["detail"]
    assert client.get(f"/api/clustering/{mid}").json() == {"vide": True}
    rep = client.post(f"/api/clustering/{mid}", json=corps, headers={"X-Calcul": "un-autre"})
    assert rep.status_code == 200, rep.text
    client.delete(f"/api/clustering/{mid}")
