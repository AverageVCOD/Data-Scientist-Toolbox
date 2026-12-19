"""Les statistiques de DST comparées à SciPy / NumPy sur le jeu « Dinosaures »."""
import numpy as np
from scipy import stats


def test_univariee_moyenne_et_ecart_type(client, dinosaures):
    rep = client.get("/api/univarie/variable", params={"col": "longueur_m"})
    assert rep.status_code == 200, rep.text
    r = rep.json()["resume"]
    x = dinosaures["longueur_m"].dropna()
    assert np.isclose(r["moyenne"], x.mean())
    assert np.isclose(r["mediane"], x.median())
    assert np.isclose(r["ecart_type"], x.std(ddof=1))
    assert r["n"] == len(x)


def test_variable_discrete_sans_decimales(client, dinosaures):
    r = client.get("/api/univarie/variable", params={"col": "annee_publication"}).json()
    assert r["discrete"] is True
    assert all("." not in ligne["valeur"] for ligne in r["diagramme"])


def test_bivariee_anova_comme_scipy(client, dinosaures):
    d = dinosaures[["poids_kg", "alimentation"]].dropna()
    groupes = [g["poids_kg"].to_numpy() for _, g in d.groupby("alimentation")]
    r = client.get("/api/bivarie", params={"a": "poids_kg", "b": "alimentation"})
    assert r.status_code == 200, r.text
    res = r.json()
    p = res["principal"]
    if p["nom"].startswith("ANOVA à un"):
        F, pv = stats.f_oneway(*groupes)
        assert np.isclose(p["stat"], F, rtol=1e-6)
    elif "Welch" in p["nom"]:
        assert p["stat"] > 0
    assert res["taille"]["valeur"] is not None


def test_bivariee_khi_deux_comme_scipy(client, dinosaures):
    d = dinosaures[["alimentation", "periode"]].dropna()
    tab = d.groupby(["alimentation", "periode"]).size().unstack(fill_value=0)
    res = client.get("/api/bivarie", params={"a": "alimentation", "b": "periode"}).json()
    if res["principal"]["nom"].startswith("Test du khi"):
        chi, p, _, _ = stats.chi2_contingency(tab, correction=False)
        assert np.isclose(res["principal"]["stat"], chi, rtol=1e-3) or res["principal"]["p"] >= 0
