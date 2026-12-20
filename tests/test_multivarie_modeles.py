"""Corrélations, régression linéaire et K-means comparés à des calculs indépendants."""
import numpy as np
import pandas as pd


def test_correlations_comme_pandas(client, dinosaures):
    v = ["longueur_m", "poids_kg", "vitesse_kmh"]
    rep = client.post("/api/multivarie/correlations", json={"variables": v})
    assert rep.status_code == 200, rep.text
    res = rep.json()
    nombres = dinosaures[v].apply(
        lambda c: c if c.dtype.kind in "fi"
        else pd.to_numeric(c.astype(str).str.replace(",", "."), errors="coerce"))
    attendu = nombres.corr(method="pearson")
    for i, a in enumerate(res["variables"]):
        for j, b in enumerate(res["variables"]):
            r = res["r"][i][j]
            if r is not None:
                assert np.isclose(r, attendu.loc[a, b], atol=5e-5)


def test_regression_lineaire_comme_les_moindres_carres(client, dinosaures):
    m = client.post("/api/regression/modeles", json={"kind": "lineaire"}).json()
    rep = client.post(f"/api/regression/{m['id']}", json={
        "cible": "poids_kg", "variables": ["longueur_m", "hauteur_hanche_m"], "alpha": None,
        "reglages": None, "optuna": False})
    assert rep.status_code == 200, rep.text
    res = rep.json()
    assert res["metriques"]["test"]["r2"] is not None
    assert res["split"], "le découpage doit être gardé pour que le code R retrouve les mêmes lignes"
    code = client.post("/api/exploitation/ajouter", json={"lot": [
        {"type": "regression", "params": {"id": m["id"]},
         "elements": ["modele", "metriques"]}]})
    assert code.status_code == 200, code.text
    apercu = client.get("/api/exploitation/apercu").text
    assert "decoupe_dst" in apercu and "decouper <- function" not in apercu
    client.delete(f"/api/regression/{m['id']}")


def test_kmeans_reproductible(client, dinosaures):
    m = client.post("/api/clustering/modeles", json={"kind": "kmeans"}).json()
    corps = {"variables": ["longueur_m", "vitesse_kmh"], "k": 3}
    a = client.post(f"/api/clustering/{m['id']}", json=corps)
    b = client.post(f"/api/clustering/{m['id']}", json=corps)
    assert a.status_code == 200 and b.status_code == 200, a.text
    assert a.json()["silhouette"] == b.json()["silhouette"]
    client.delete(f"/api/clustering/{m['id']}")


def test_acp_afcm_colorer_autrement_ne_recalcule_pas(client, dinosaures, monkeypatch):
    import multivarie
    monkeypatch.setattr(multivarie, "_MEMO", {})
    appels = []
    vrai_acp, vrai_afcm = multivarie._acp, multivarie._afcm
    monkeypatch.setattr(multivarie, "_acp", lambda *a: appels.append("acp") or vrai_acp(*a))
    monkeypatch.setattr(multivarie, "_afcm", lambda *a: appels.append("afcm") or vrai_afcm(*a))
    cand = client.get("/api/multivarie/candidats").json()
    quanti = [v["nom"] for v in cand["quanti"] if v["ok"]][:4]
    quali = [v["nom"] for v in cand["quali"] if v["ok"] and v["uniques"] <= 6][:3]
    for route, variables in (("acp", quanti), ("afcm", quali)):
        a = client.post(f"/api/multivarie/{route}", json={"variables": variables}).json()
        b = client.post(f"/api/multivarie/{route}",
                        json={"variables": variables, "colorer": quali[0]}).json()
        assert a["individus"]["coord"] == b["individus"]["coord"] and "groupe" in b["individus"]
    assert appels == ["acp", "afcm"]
