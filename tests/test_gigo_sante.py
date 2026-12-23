"""Le mode GIGO : ce qui bloque, et quelle analyse est bloquée par quoi."""
import sante


def test_les_doublons_ne_bloquent_pas_l_analyse_de_texte(client, dinosaures, monkeypatch):
    fausse = {"vide": False, "pret": False, "conseils": [], "bloquants": [
        {"texte": "il reste 2 lignes en double", "code": "doublons", "page": "Vérification",
         "href": "x"}]}
    monkeypatch.setattr(sante, "preparation", lambda: fausse)
    monkeypatch.setattr(sante.prefs, "lire_config", lambda: {"gigo": True})
    assert sante.gigo() is not None
    assert "il reste 2 lignes en double" in sante.gigo()
    assert sante.gigo(ignorer=("doublons",)) is None


def test_types_non_confirmes_bloquent_aussi_le_texte(client, dinosaures, monkeypatch):
    fausse = {"vide": False, "pret": False, "conseils": [], "bloquants": [
        {"texte": "le type de 3 colonnes n'est pas confirmé", "code": "types",
         "page": "Import", "href": "x"}]}
    monkeypatch.setattr(sante, "preparation", lambda: fausse)
    monkeypatch.setattr(sante.prefs, "lire_config", lambda: {"gigo": True})
    assert sante.gigo(ignorer=("doublons",)) is not None


def test_route_texte_sans_colonne_repond_en_francais(client):
    rep = client.post("/api/texte/analyse", json={})
    assert rep.status_code == 400
    assert "incomplète" in rep.json()["detail"]


def test_latitude_et_longitude_sont_des_coordonnees(client, dinosaures):
    """Elles servent à la Carte et ne sont pas analysées comme des mesures."""
    types = {v["nom"]: v["genre"] for v in client.get("/api/univarie").json()["variables"]}
    assert types["latitude"] == "autre" and types["longitude"] == "autre"
    carte = client.get("/api/carte/candidats").json()
    assert carte["coord"] == ["latitude", "longitude"]


def test_marquer_normal_retire_le_signalement_et_se_decoche(client, dinosaures):
    avant = client.get("/api/verification").json()
    nom = avant["atypiques"][0]["nom"]
    rep = client.post("/api/verification/normal",
                      json={"quoi": "atyp", "cle": nom, "normal": True})
    assert rep.status_code == 200 and nom in rep.json()["normaux"]["atyp"]
    assert rep.json()["operations"] == avant["operations"]          # aucune donnée modifiée
    rep = client.post("/api/verification/normal",
                      json={"quoi": "atyp", "cle": nom, "normal": False})
    assert rep.json()["normaux"]["atyp"] == []


def test_doublons_normaux_ne_bloquent_plus(client, dinosaures):
    codes = lambda: [b["code"] for b in client.get("/api/preparation").json()["bloquants"]]
    assert "doublons" in codes()
    client.post("/api/verification/normal", json={"quoi": "doublons", "normal": True})
    assert "doublons" not in codes()
    client.post("/api/verification/normal", json={"quoi": "doublons", "normal": False})
    assert "doublons" in codes()
