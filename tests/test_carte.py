"""Page Carte : colonnes reconnues, lignes écartées, couleurs, échantillon, code R."""
import numpy as np
import pandas as pd
import pytest


def _faux_jeu(monkeypatch, df):
    import carte
    types = {c: "numérique" if df[c].dtype.kind in "fi" else "catégorielle" for c in df.columns}
    monkeypatch.setattr(carte.univarie, "jeu_actif", lambda: (df, types, False, {}))
    return carte


def test_candidats_reconnait_latitude_et_longitude(client, dinosaures):
    c = client.get("/api/carte/candidats").json()
    assert c["lat"] == "latitude" and c["lon"] == "longitude"
    assert "continent" in [x["nom"] for x in c["cats"]]


def test_points_dinosaures_tous_valides(client, dinosaures):
    r = client.post("/api/carte", json={"lat": "latitude", "lon": "longitude",
                                        "couleur": "continent"}).json()
    assert r["n_total"] == len(dinosaures) == r["n_bons"]
    assert sum(e["n"] for e in r["legende"]) + r["manquants"] == r["n_affiches"]
    assert len(r["x"]) == len(r["y"]) == len(r["c"]) == len(r["l"]) == r["n_affiches"]
    assert max(r["x"]) <= 180 and min(r["y"]) >= -90


def test_legende_de_taille(client, dinosaures):
    base = {"lat": "latitude", "lon": "longitude"}
    assert client.post("/api/carte", json=base).json()["legende_taille"] == []
    r = client.post("/api/carte", json={**base, "taille": "longueur_m"}).json()
    repere = r["legende_taille"]
    assert [e["t"] for e in repere] == [0.0, 0.5, 1.0]
    assert [e["borne"] for e in repere] == ["≤", "", "≥"]
    assert repere[0]["valeur"] < repere[1]["valeur"] < repere[2]["valeur"]
    assert min(r["t"]) == 0 and max(r["t"]) == 1


def test_demande_incomplete_ou_mauvaise(client, dinosaures):
    assert client.post("/api/carte", json={"lat": "latitude"}).status_code == 400
    r = client.post("/api/carte", json={"lat": "latitude", "lon": "latitude"})
    assert r.status_code == 422 and "différentes" in r.json()["detail"]
    r = client.post("/api/carte", json={"lat": "latitude", "lon": "continent"})
    assert r.status_code == 422 and "quantitative" in r.json()["detail"]


def test_lignes_ecartees_et_inversion(monkeypatch):
    df = pd.DataFrame({"la": [48.8, np.nan, 95.0, 0.0, 10.0, 120.0],
                       "lo": [2.3, 5.0, 10.0, 0.0, np.nan, 40.0]})
    carte = _faux_jeu(monkeypatch, df)
    r = carte.points("la", "lo")
    assert r["ecartes"]["vides"] == 2 and r["ecartes"]["zero"] == 1
    assert r["ecartes"]["hors_plage"] == 2 and r["n_bons"] == 1
    assert r["ecartes"]["inverses"] == 2
    assert any("inversées" in a for a in r["avis"]) and any("(0 ; 0)" in a for a in r["avis"])


def test_echantillon_stable_et_limite(monkeypatch):
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"la": rng.uniform(-60, 60, 300), "lo": rng.uniform(-170, 170, 300)})
    carte = _faux_jeu(monkeypatch, df)
    monkeypatch.setattr(carte, "lim", lambda cle: 100 if cle == "max_points_carte" else 12)
    a, b = carte.points("la", "lo"), carte.points("la", "lo")
    assert a["echantillon"] and a["n_affiches"] == 100 and a["n_bons"] == 300
    assert a["l"] == b["l"]                                   # toujours les mêmes points


def test_couleur_numerique_sept_classes_et_manquants(monkeypatch):
    n = 140
    df = pd.DataFrame({"la": np.linspace(-30, 30, n), "lo": np.linspace(-60, 60, n),
                       "v": np.arange(n, dtype=float)})
    df.loc[:9, "v"] = np.nan
    carte = _faux_jeu(monkeypatch, df)
    r = carte.points("la", "lo", couleur="v")
    assert len(r["legende"]) == 7 and r["manquants"] == 10
    assert sum(e["n"] for e in r["legende"]) == n - 10
    assert [c for c in r["c"] if c == -1] == [-1] * 10


def test_modalites_rares_regroupees(monkeypatch):
    n = 60
    df = pd.DataFrame({"la": np.linspace(-30, 30, n), "lo": np.linspace(-60, 60, n),
                       "g": [f"m{i % 20}" for i in range(n)]})
    carte = _faux_jeu(monkeypatch, df)
    monkeypatch.setattr(carte, "lim", lambda cle: 5 if cle == "max_modalites_carte" else 5000)
    r = carte.points("la", "lo", couleur="g")
    assert len(r["legende"]) == 6 and r["legende"][-1]["nom"].startswith("Autres (15")


def test_cadre_auto_entoure_les_points():
    import carte
    x0, y0, x1, y1 = carte.cadre_auto([2.0, 3.0], [48.0, 49.0])
    assert x0 < 2.0 and x1 > 3.0 and y0 < 48.0 and y1 > 49.0
    assert carte.cadre_auto([], []) == [-180.0, -60.0, 180.0, 85.0]


def test_recalcul_sur_la_zone_visible(client, dinosaures):
    import exploitation
    base = {"lat": "latitude", "lon": "longitude", "couleur": "continent", "taille": "longueur_m"}
    tout = client.post("/api/carte", json=base).json()
    zone = [-130, 20, -60, 60]
    r = client.post("/api/carte", json={**base, "zone": zone}).json()
    assert 0 < r["n_affiches"] < tout["n_affiches"]
    assert r["hors_zone"] == tout["n_bons"] - r["n_bons"] > 0
    assert all(zone[0] <= x <= zone[2] and zone[1] <= y <= zone[3] for x, y in zip(r["x"], r["y"]))
    assert sum(e["n"] for e in r["legende"]) < sum(e["n"] for e in tout["legende"])
    assert r["legende_taille"] != tout["legende_taille"] and tout["zone"] is None
    assert r["n_total"] == tout["n_total"] == len(dinosaures)      # le jeu garde toutes ses lignes
    p = {**base, "zone": zone}
    code = exploitation.generer("carte", p, None)["code"]
    assert "d$lon >= -130.0 & d$lon <= -60.0 & d$lat >= 20.0 & d$lat <= 60.0" in code
    assert "d$lon >= -130.0" not in exploitation.generer("carte", base, None)["code"]
    for mauvaise in ([1, 2, 3], [10, 0, 5, 20], ["a", "b", "c", "d"]):
        assert client.post("/api/carte", json={**base, "zone": mauvaise}).status_code == 422
    vide = client.post("/api/carte", json={**base, "zone": [-179, -89, -178, -88]})
    assert vide.status_code == 422 and "Aucun point" in vide.json()["detail"]


def test_code_r_carte_et_retouche(client, dinosaures):
    import exploitation
    p = {"lat": "latitude", "lon": "longitude", "couleur": "continent", "cadre": [-20, -40, 60, 55]}
    code = exploitation.generer("carte", p, None)["code"]
    assert "coord_quickmap(xlim = c(-20.0, 60.0), ylim = c(-40.0, 55.0)" in code
    assert '"Amérique du Nord" = "#e9872c"' in code and 'title = "Carte des points"' in code
    client.put("/api/graphiques", json={"cle": "carte|Carte des points", "spec": {
        "titre": "Mes fossiles", "couleurs": {"#e9872c": "#112233"}}})
    code = exploitation.generer("carte", p, None)["code"]
    client.put("/api/graphiques", json={"cle": "carte|Carte des points", "spec": None})
    assert 'title = "Mes fossiles"' in code and '"Amérique du Nord" = "#112233"' in code


def test_code_r_exige_les_deux_colonnes(client, dinosaures):
    import exploitation
    from reglages import ErreurImport
    with pytest.raises(ErreurImport):
        exploitation.generer("carte", {"lat": "latitude"}, None)


def test_pays_et_continent_calcules_d_apres_les_coordonnees(client, dinosaures):
    r = client.post("/api/carte", json={"lat": "latitude", "lon": "longitude",
                                        "couleur": "@pays"}).json()
    noms = {e["nom"] for e in r["legende"]}
    assert {"États-Unis", "Canada", "Mongolie", "Allemagne", "Maroc"} <= noms
    assert r["calculee"] and r["nom_couleur"].startswith("Pays")
    r = client.post("/api/carte", json={"lat": "latitude", "lon": "longitude",
                                        "couleur": "@continent"}).json()
    noms = {e["nom"] for e in r["legende"]}
    assert noms == {"Amérique du Nord", "Amérique du Sud", "Europe", "Asie", "Afrique", "Océanie"}
    assert sum(e["n"] for e in r["legende"]) + r["manquants"] == r["n_affiches"]


def test_pays_points_connus():
    import carte
    pays = carte._fond_pays()["pays"]
    numero = carte._quel_pays([2.35, 178.4, 170.0, -30.0], [48.85, -17.7, 66.0, 0.0])
    assert [pays[i]["nom"] if i >= 0 else None for i in numero] == ["France", "Fidji", "Russie",
                                                                    None]


def test_code_r_pays_calcule(client, dinosaures):
    import exploitation
    code = exploitation.generer("carte", {"lat": "latitude", "lon": "longitude",
                                          "couleur": "@continent"}, None)["code"]
    assert "ne_countries(scale = 50" in code and "st_nearest_feature" in code
    assert "groupe = df" not in code and '"Africa" = "Afrique"' in code


def test_code_r_formes_en_plus_des_couleurs(client, dinosaures):
    """Les formes (daltonisme) du réglage général ou du graphique se retrouvent dans le code R."""
    import exportr_carte
    params = {"lat": "latitude", "lon": "longitude", "couleur": "alimentation"}
    base = exportr_carte.carte_r(params, ["carte"])["code"]
    assert "scale_shape_manual" not in base
    client.post("/api/parametres", json={"graphiques_formes": True})
    try:
        code = exportr_carte.carte_r(params, ["carte"])["code"]
    finally:
        client.post("/api/parametres", json={"graphiques_formes": False})
    assert "shape = groupe" in code and "scale_shape_manual" in code


def test_code_r_reprend_relief_et_detail(client, dinosaures, monkeypatch):
    """Relief et détail installés dans DST sont relus dans le code R ; sinon, fond de pays."""
    import exportr_carte
    import ressources
    params = {"lat": "latitude", "lon": "longitude", "detail": "regions", "relief": True}
    simple = exportr_carte.carte_r({"lat": "latitude", "lon": "longitude"}, ["carte"])["code"]
    assert "annotation_raster" not in simple and "jsonlite" not in simple
    code = exportr_carte.carte_r(params, ["carte"])["code"]   # relief non installé
    assert "annotation_raster" not in code
    monkeypatch.setattr(ressources, "installee", lambda ident: True)
    code = exportr_carte.carte_r(params, ["carte"])["code"]
    assert "jpeg::readJPEG" in code and "annotation_raster(relief" in code
    assert "jsonlite::fromJSON" in code and "geom_path(data = anneaux" in code
    assert code.index("relief <-") < code.index("ggplot() +")


def test_code_r_respecte_les_infos_masquees(client, dinosaures):
    """Une droite de référence masquée dans DST n'est pas non plus dessinée par le code R."""
    import exportr_stats
    import graphiques
    cle = "univarie|Graphique quantile-quantile de longueur_m"
    sp = {"masquer": {"infos": ["Droite de référence"]}}
    assert exportr_stats.info_masquee(sp, "Droite de référence")
    assert not exportr_stats.info_masquee({}, "Droite de référence")
    avant = exportr_stats.univarie_variable("longueur_m")["code"]
    assert "qqline" in avant
    graphiques.ecrire(cle, sp)
    try:
        assert "qqline" not in exportr_stats.univarie_variable("longueur_m")["code"]
    finally:
        graphiques.ecrire(cle, None)


def test_cadre_dense_ignore_les_points_lointains():
    import carte
    x = [2.0 + i * 0.01 for i in range(100)] + [150.0]
    y = [48.0 + i * 0.01 for i in range(100)] + [-30.0]
    large, serre = carte.cadre_auto(x, y), carte.cadre_dense(x, y)
    assert large[2] > 140 and serre[2] < 10 and serre[3] < 60
    assert carte.cadre_dense(x[:5], y[:5]) == carte.cadre_auto(x[:5], y[:5])


def test_liste_des_regions_d_un_pays(monkeypatch, tmp_path):
    import json
    import ressources
    carre = {"type": "Polygon", "c": [[[6.3, 49.1], [7.4, 49.1], [7.4, 49.6], [6.3, 49.6]]]}
    f = tmp_path / "regions.json"
    f.write_text(json.dumps([{"n": "Sarre", "o": "Saarland", "p": "Germany", "g": carre},
                             {"n": "Moselle", "p": "France", "g": carre}]), encoding="utf-8")
    monkeypatch.setattr(ressources, "installee", lambda i: True)
    monkeypatch.setattr(ressources, "chemin", lambda i: f)
    ressources._cache_regions.clear()
    liste = ressources.liste_regions()
    assert liste["DE"][0]["n"] == "Sarre" and liste["DE"][0]["o"] == "Saarland"
    assert liste["FR"][0]["boite"] == [6.3, 49.1, 7.4, 49.6]
    monkeypatch.setattr(ressources, "installee", lambda i: False)
    assert ressources.liste_regions() == {}
