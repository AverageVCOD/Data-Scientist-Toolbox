"""t-SNE : carte des lignes, limite de lignes, reproductibilité, erreurs lisibles, code R."""


import pytest


@pytest.fixture(autouse=True)
def peu_de_lignes(client):
    """Le t-SNE est lent : les tests travaillent sur 500 lignes (le défaut est testé à part)."""
    client.post("/api/parametres", json={"tsne_max": 500})
    yield
    client.post("/api/parametres", json={"tsne_max": 4000})


def _variables(client, n=5):
    cand = client.get("/api/multivarie/candidats").json()
    return [v["nom"] for v in cand["quanti"] if v["ok"]][:n]


def test_tsne_calcule_et_se_reproduit(client, dinosaures):
    corps = {"variables": _variables(client), "colorer": "alimentation"}
    a = client.post("/api/multivarie/tsne", json=corps)
    assert a.status_code == 200, a.text
    r = a.json()
    assert r["utilises"] == len(r["individus"]["coord"]) <= 500
    assert len(r["individus"]["groupe"]) == r["utilises"]
    assert r["perplexite"] <= 30 and r["divergence"] > 0
    assert client.post("/api/multivarie/tsne", json=corps).json()["individus"] == r["individus"]


def test_tsne_limite_par_defaut(client):
    import reglages
    assert reglages.LIMITES_DEFAUT["tsne_max"] == 4000


def test_tsne_limite_de_lignes_reglable(client, dinosaures):
    client.post("/api/parametres", json={"tsne_max": 300})
    try:
        r = client.post("/api/multivarie/tsne", json={"variables": _variables(client)}).json()
    finally:
        client.post("/api/parametres", json={"tsne_max": 500})
    assert r["utilises"] == 300 and r["echantillon"] and r["n"] > 300


def test_tsne_erreurs_lisibles(client, dinosaures):
    v = _variables(client)
    un = client.post("/api/multivarie/tsne", json={"variables": v[:1]})
    assert un.status_code == 422 and "au moins 2" in un.json()["detail"]
    mauvaise = client.post("/api/multivarie/tsne", json={"variables": v, "perplexite": "abc"})
    assert mauvaise.status_code == 422 and "nombre" in mauvaise.json()["detail"]
    faible = client.post("/api/multivarie/tsne", json={"variables": v, "perplexite": 1})
    assert faible.status_code == 422 and "perplexité" in faible.json()["detail"]


def test_tsne_code_r(client, dinosaures):
    import exportr_stats
    v = _variables(client)
    code = exportr_stats.tsne(v, "alimentation", 20)["code"]
    assert "Rtsne(scale(x), perplexity = 20" in code and "col = as.integer(groupe)" in code
    assert "set.seed(" in code
    client.post("/api/parametres", json={"graphiques_formes": True})
    try:
        avec = exportr_stats.tsne(v, "alimentation", 20)["code"]
    finally:
        client.post("/api/parametres", json={"graphiques_formes": False})
    assert "pch = c(16, 17" in avec.replace("\n", " ").replace("  ", " ")
    rep = client.post("/api/exploitation/ajouter", json={"lot": [
        {"type": "tsne", "params": {"variables": v, "perplexite": 20}, "elements": ["carte"]}]})
    assert rep.status_code == 200, rep.text


def test_tsne_sans_scikit_learn_message_lisible(client, dinosaures, monkeypatch):
    """Sans l'outil scikit-learn : une phrase claire (pas une erreur interne), page et code R."""
    import sys
    import pytest
    import exportr_stats
    from donnees import ErreurImport
    monkeypatch.setitem(sys.modules, "sklearn", None)
    monkeypatch.setitem(sys.modules, "sklearn.manifold", None)
    rep = client.post("/api/multivarie/tsne", json={"variables": _variables(client)})
    assert rep.status_code == 422 and "scikit-learn" in rep.json()["detail"]
    with pytest.raises(ErreurImport, match="scikit-learn"):
        exportr_stats.tsne(_variables(client), None, None)


def test_tsne_colorer_autrement_ne_recalcule_pas(client, dinosaures, monkeypatch):
    """Changer seulement la couleur réutilise les coordonnées déjà calculées."""
    import multivarie
    appels = []
    vrai = multivarie._plonger
    monkeypatch.setattr(multivarie, "_MEMO_TSNE", {})

    def espion(TSNE, Z, perp, cle):
        if multivarie._MEMO_TSNE.get("cle") != cle:
            appels.append(cle)
        return vrai(TSNE, Z, perp, cle)
    monkeypatch.setattr(multivarie, "_plonger", espion)
    v = _variables(client)
    a = client.post("/api/multivarie/tsne", json={"variables": v}).json()
    b = client.post("/api/multivarie/tsne", json={"variables": v, "colorer": "alimentation"}).json()
    c = client.post("/api/multivarie/tsne", json={"variables": v, "colorer": "periode"}).json()
    assert len(appels) == 1
    assert a["individus"]["coord"] == b["individus"]["coord"] == c["individus"]["coord"]
    assert "groupe" in b["individus"] and "groupe" in c["individus"]
    d = client.post("/api/multivarie/tsne", json={"variables": v, "perplexite": 10}).json()
    assert len(appels) == 2 and d["perplexite"] == 10
