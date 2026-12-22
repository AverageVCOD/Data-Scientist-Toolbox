"""Ne rien perdre : écritures simultanées, jointure sur les valeurs nettoyées, étapes gardées,
Annuler / Rétablir, export R jamais écrasé (relecture du 22/12, T02 à T06)."""
import threading

from test_fusion import OPERATION, _envoyer, _projet

APPLIQUER = "/api/projet/ajout/appliquer"


def _jointure(client, nom, csv, ajout):
    _projet(client, nom, csv)
    rep = _envoyer(client, ajout.encode("utf-8"), "ajout.csv")
    assert rep.status_code == 200, rep.text
    return rep.json()["proposition"]


def _colonnes(client):
    return [c["nom"] for c in client.get("/api/projet").json()["colonnes"]]


def test_la_jointure_utilise_les_valeurs_nettoyees_et_s_annule(client):
    base = "id;taille\nfos-1;10\nFOS-2;20\nFOS-3;30\nFOS-4;40\n"
    ajout = "id;taille\nFOS-1;a\nFOS-2;b\nFOS-3;c\nFOS-4;d\n"
    _jointure(client, "cle propre", base, ajout)
    choix = {"mode": "using", "cles": ["id"], "garder": "left"}
    avant = client.post("/api/projet/ajout/apercu", json=choix).json()
    assert avant["info"]["hors_jeu_actuel"] == 1
    client.delete("/api/projet/ajout")
    groupe = {"op": "remplacer", "col": "id", "table": {"fos-1": "FOS-1"}}
    assert client.post(OPERATION, json=groupe).status_code == 200
    corriger = {"op": "corriger", "col": "taille", "ligne": 3, "valeur": 33}
    assert client.post(OPERATION, json=corriger).status_code == 200
    _envoyer(client, ajout.encode("utf-8"), "ajout.csv")
    apercu = client.post("/api/projet/ajout/apercu", json=choix).json()
    assert apercu["info"]["hors_jeu_actuel"] == 0
    assert client.post(APPLIQUER, json=choix).status_code == 200
    # « taille » est devenue « taille_base » : la correction faite à la main la suit
    assert "taille_base" in _colonnes(client)
    ops = client.get("/api/verification").json()["operations"]["etapes"]
    assert [e["col"] for e in ops] == ["id", "taille_base"] and ops[1]["ligne"] == 3
    assert client.get("/api/historique").json()["jointure"]
    assert client.post("/api/historique/jointure").status_code == 200
    assert _colonnes(client) == ["id", "taille"]
    ops = client.get("/api/verification").json()["operations"]["etapes"]
    assert [e["col"] for e in ops] == ["id", "taille"]
    h = client.get("/api/historique").json()
    assert not h["jointure"] and h["retablir"] == "l'ajout d'un fichier"
    assert client.post("/api/historique/retablir").status_code == 200
    assert "taille_base" in _colonnes(client)


def test_annuler_et_retablir_une_operation(client):
    _projet(client, "annuler", "v;n\na;1\nb;2\nc;3\n")
    assert client.get("/api/historique").json()["annuler"] is None
    assert client.post(OPERATION, json={"op": "supprimer", "col": "n"}).status_code == 200
    assert _colonnes_verif(client) == ["v"]
    assert client.post("/api/historique/annuler").status_code == 200
    assert _colonnes_verif(client) == ["v", "n"]
    assert client.post("/api/historique/retablir").status_code == 200
    assert _colonnes_verif(client) == ["v"]
    assert client.post("/api/historique/retablir").status_code == 422


def _colonnes_verif(client):
    return [c["nom"] for c in client.get("/api/verification").json()["colonnes"]]


def test_ecritures_simultanees(client):
    """Deux modifications au même instant : les deux sont gardées, aucune n'écrase l'autre."""
    _projet(client, "simultane", "a;b;c;d;e;f;g\n" + "1;2;3;4;5;6;7\n" * 30)
    for essai in range(3):
        noms = list("bcdefg")
        codes = []

        def supprimer(col):
            r = client.post(OPERATION, json={"op": "supprimer", "col": col})
            codes.append(r.status_code)

        fils = [threading.Thread(target=supprimer, args=(c,)) for c in noms]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        assert codes == [200] * 6
        ops = client.get("/api/verification").json()["operations"]["etapes"]
        assert sorted(e["col"] for e in ops) == noms, f"essai {essai}"
        for _ in noms:
            client.post("/api/historique/annuler")
        assert not client.get("/api/verification").json()["operations"]["etapes"]


def test_un_export_r_n_en_remplace_jamais_un_autre(client):
    import ouvrir_r
    premier, second = ouvrir_r._dossier_date(), ouvrir_r._dossier_date()
    assert premier != second and premier.is_dir() and second.is_dir()
    assert premier.parent.name == "exports_r" and premier.parent.parent.name == "espace"
