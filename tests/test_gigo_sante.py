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
