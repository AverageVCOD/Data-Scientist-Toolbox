"""Ajouter un fichier (empiler, jointure USING, jointure ON), fusionner deux colonnes, tableau."""
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ARTICLES = RACINE / "exemples" / "articles_archeologues.csv"
OPERATION = "/api/verification/operation"


def _envoyer(client, contenu, nom):
    return client.post(f"/api/projet/fichier?nom={nom}&mode=ajouter", content=contenu)


def _projet(client, nom, csv):
    client.post("/api/projets/nouveau", json={"nom": nom})
    rep = client.post("/api/projet/fichier?nom=base.csv", content=csv.encode("utf-8"))
    assert rep.status_code == 200, rep.text


def test_propose_la_jointure_sur_la_cle_commune(client, dinosaures):
    rep = _envoyer(client, ARTICLES.read_bytes(), "articles.csv")
    assert rep.status_code == 200, rep.text
    p = rep.json()["proposition"]
    assert p["propose"]["mode"] == "using" and p["propose"]["cles"] == ["id_fossile"]
    assert "id_fossile" in p["communes"] and p["part_commune"] < 50
    ap = p["apercu"]
    assert ap["lignes"] and ap["info"]["garder"] == "left"
    url = "/api/projet/ajout/apercu"
    interne = client.post(url, json={**p["propose"], "garder": "inner"}).json()["lignes"]
    ext = client.post("/api/projet/ajout/apercu", json={**p["propose"], "garder": "outer"}).json()
    assert ext["lignes"] > interne          # l'externe garde aussi les lignes sans correspondance
    gauche = client.post(url, json={**p["propose"], "garder": "left"}).json()
    droite = client.post(url, json={**p["propose"], "garder": "right"}).json()
    # gauche : tout le jeu actuel ; droite : tout le fichier ajouté ; externe : au moins les deux
    assert gauche["info"]["lignes"][0] <= gauche["lignes"]
    assert droite["info"]["lignes"][1] <= droite["lignes"]
    assert interne <= gauche["lignes"] <= ext["lignes"]
    assert interne <= droite["lignes"] <= ext["lignes"]
    choix = {**p["propose"], "garder": "inner"}
    etat = client.post("/api/projet/ajout/appliquer", json=choix).json()
    noms = [c["nom"] for c in etat["colonnes"]]
    assert "texte" in noms and "longueur_m" in noms and noms.count("id_fossile") == 1
    assert etat["lignes"] == interne and etat["fusion"]["mode"] == "using"
    client.post("/api/projets/exemple/brut")      # les autres fichiers de tests repartent du brut


def test_propose_d_empiler_quand_les_colonnes_sont_les_memes(client):
    _projet(client, "essai empiler", "a;b;c\n1;x;3\n2;y;4\n")
    p = _envoyer(client, b"a;b;c\n5;z;6\n", "suite.csv").json()["proposition"]
    assert p["propose"]["mode"] == "empiler"
    etat = client.post("/api/projet/ajout/appliquer", json=p["propose"]).json()
    assert etat["lignes"] == 3


def test_jointure_on_avec_deux_noms_et_gardes_fous(client):
    _projet(client, "essai on", "code;val\nA;1\nB;2\nC;3\nC;4\n")
    p = _envoyer(client, b"ref;prix\nA;10\nB;20\nZ;30\n", "prix.csv").json()["proposition"]
    assert p["propose"]["mode"] == "on"
    assert (p["propose"]["gauche"], p["propose"]["droite"]) == ("code", "ref")
    apercu = "/api/projet/ajout/apercu"
    interne = client.post(apercu, json={**p["propose"], "garder": "inner"}).json()
    assert interne["lignes"] == 2 and any("perdues" in a for a in interne["avertissements"])
    ext = client.post(apercu, json={**p["propose"], "garder": "outer"}).json()
    assert ext["lignes"] == 5                    # A, B, C, C, Z
    sans = client.post(apercu, json={"mode": "on", "garder": "inner"}).json()
    assert sans["lignes"] is None and sans["avertissements"]     # choix incomplet : on explique
    client.delete("/api/projet/ajout")
    assert client.post(apercu, json={**p["propose"], "garder": "inner"}).status_code == 422


def test_les_cles_vides_ne_s_associent_pas_et_la_casse_est_signalee(client):
    _projet(client, "essai vides", "k;v\na;1\n;2\nB;3\n")
    p = _envoyer(client, b"k;w\na;10\n;20\nb;30\n", "k.csv").json()["proposition"]
    assert p["propose"]["mode"] == "using"
    r = client.post("/api/projet/ajout/apercu", json={**p["propose"], "garder": "inner"}).json()
    assert r["lignes"] == 1            # seul « a » correspond ; deux vides ne se joignent pas
    assert any("majuscules" in a for a in r["avertissements"])
    assert any("pas de valeur pour la clé" in a for a in r["avertissements"])
    client.delete("/api/projet/ajout")


def test_fusion_de_deux_colonnes(client):
    cm = "".join(f"{150 + 3 * i};;x\n" for i in range(20))
    m = "".join(f";{1.5 + 0.04 * i:.2f};y\n".replace(".", ",") for i in range(20))
    _projet(client, "essai colonnes", "taille_cm;taille_m;nom\n" + cm + m + "160;1,6;c\n;;d\n")
    fus = "/api/verification/fusion-colonnes?a=taille_cm&b=taille_m"
    d = client.get(fus).json()
    assert d["seul_a"] == 20 and d["seul_b"] == 20 and d["deux"] == 1 and d["aucune"] == 1
    assert any("médiane" in a for a in d["avertissements"])   # cm contre m : unités pas harmonisées
    client.post(OPERATION, json={"op": "echelle", "col": "taille_m", "a": 100, "b": 0})
    d = client.get(fus).json()
    assert d["conflits"] == 0 and not any("médiane" in a for a in d["avertissements"])
    rep = client.post(OPERATION, json={"op": "fusionner", "col": "taille_cm", "avec": "taille_m"})
    assert rep.status_code == 200, rep.text
    colonnes = client.get("/api/projet").json()["colonnes"]
    noms = [c["nom"] for c in colonnes if not c["supprimee"]]
    assert "taille_m" not in noms and "taille_cm" in noms
    lot = [{"type": "univarie", "params": {"variable": "taille_cm"}}]
    assert client.post("/api/exploitation/ajouter", json={"lot": lot}).status_code == 200
    assert 'df[[\\"taille_m\\"]] <- NULL' in client.get("/api/exploitation/apercu").text


def test_fusion_de_colonnes_en_conflit_demande_la_priorite(client):
    _projet(client, "essai conflit", "a;b\n1;2\n3;\n;5\n")
    ko = client.post(OPERATION, json={"op": "fusionner", "col": "a", "avec": "b"})
    assert ko.status_code == 422 and "prime" in ko.json()["detail"]
    ok = client.post(OPERATION, json={"op": "fusionner", "col": "a", "avec": "b", "prime": "avec"})
    assert ok.status_code == 200
    assert ok.json()["operations"]["etapes"][-1]["prime"] == "avec"
    bad = client.post(OPERATION, json={"op": "fusionner", "col": "a", "avec": "a"})
    assert bad.status_code == 422


def test_double_clic_refuse_par_le_serveur(client):
    _projet(client, "essai double clic", "t\n" + "".join(f"{i}\n" for i in range(30)))
    une = {"op": "echelle", "col": "t", "a": 2, "b": 0, "attendu": 0}
    assert client.post(OPERATION, json=une).status_code == 200
    deux = client.post(OPERATION, json=une)      # la page n'avait pas vu la première étape
    assert deux.status_code == 422 and "deux fois" in deux.json()["detail"]


def test_tableau_tri_taille_et_ligne(client):
    lignes = "".join(f"{(i * 7) % 40 + 1};{'AB'[i % 2]}x;{i}\n" for i in range(40))
    _projet(client, "essai tableau", "mesure;lettre;rang\n" + lignes)
    t = client.post("/api/tableau", json={"taille": "5", "tri": "mesure", "sens": "asc"}).json()
    assert len(t["lignes"]) == 5 and t["total"] == 40
    v = [r["valeurs"][0] for r in t["lignes"]]
    assert v == sorted(v) and v[0] == 1
    d = client.post("/api/tableau", json={"taille": "5", "tri": "mesure", "sens": "desc"}).json()
    assert d["lignes"][0]["valeurs"][0] == 40
    p = client.post("/api/tableau", json={"taille": "25 %"}).json()
    assert len(p["lignes"]) == 10 and p["voulu"] == 10
    # le pourcentage se compte sur le jeu entier, même quand un filtre réduit le résultat
    pf = client.post("/api/tableau", json={"taille": "25 %", "filtres": {"mesure": ">30"}}).json()
    assert pf["voulu"] == 10 and pf["total"] < pf["total_jeu"]
    assert client.post("/api/tableau", json={"taille": "30000"}).status_code == 422
    f = client.post("/api/tableau", json={"taille": "100", "filtres": {"mesure": ">30"}}).json()
    assert f["total"] == 10 and all(r["valeurs"][0] > 30 for r in f["lignes"])
    g = client.post("/api/tableau", json={"taille": "100", "recherche": "bx"}).json()
    assert g["total"] == 20
    n = t["lignes"][0]["ligne"]
    fiche = client.get(f"/api/tableau/ligne?n={n}").json()
    assert fiche["ligne"] == n and len(fiche["colonnes"]) == 3
    mesure = fiche["colonnes"][0]
    assert mesure["position"] <= 5 and mesure["mediane"] == 20.5
    assert client.get("/api/tableau/ligne?n=999999").status_code == 422
    assert client.post("/api/parametres", json={"tableau_defaut": "15 %"}).status_code == 200
    assert client.post("/api/parametres", json={"tableau_defaut": "abc"}).status_code == 422
    client.post("/api/parametres", json={"tableau_defaut": "100"})


def test_ecritures_proches_rapprochent_les_fautes_de_frappe(client, dinosaures):
    client.post("/api/projets/exemple/brut")
    valeurs = client.get("/api/verification/valeurs?col=espece").json()
    cles = {v["valeur"]: v["cle"] for v in valeurs}
    for faute, juste in (("Tyrannnosaurus rex", "Tyrannosaurus rex"), ("Triceratop", "Triceratops"),
                         ("Velociraptr", "Velociraptor"), ("Stegosaure", "Stegosaurus"),
                         ("Tyrannosaurus  rex", "Tyrannosaurus rex")):
        assert cles[faute] == cles[juste], faute
    assert cles["Allosaurus"] != cles["Ankylosaurus"]     # deux vraies espèces restent séparées


def test_code_r_ne_met_pas_en_facteur_une_colonne_absorbee(client):
    a = "".join(f"{'chat' if i % 2 else 'chien'};;{i}\n" for i in range(20))
    b = "".join(f";{'oiseau' if i % 2 else 'poisson'};{i}\n" for i in range(20))
    _projet(client, "essai facteurs", "espece;espece_ajout;n\n" + a + b)
    rep = client.post(OPERATION, json={"op": "fusionner", "col": "espece", "avec": "espece_ajout"})
    assert rep.status_code == 200, rep.text
    lot = [{"type": "univarie", "params": {"variable": "n"}}]
    assert client.post("/api/exploitation/ajouter", json={"lot": lot}).status_code == 200
    code = client.get("/api/exploitation/apercu").text
    assert "espece_ajout" in code and 'df[[\\"espece_ajout\\"]] <- NULL' in code
    liste = code.split("Types finaux")[1].split("factor(df[[v]])")[0]
    assert "espece" in liste and "espece_ajout" not in liste


def test_jointure_dit_qu_elle_repete_des_lignes():
    import fusion
    import pandas as pd
    avant = pd.DataFrame({"id": [1, 2, 3]})
    apres = pd.DataFrame({"id": [1, 1, 2], "v": [5, 6, 7]})
    _, _, avert = fusion._jointure({"mode": "using", "cles": ["id"], "garder": "left"},
                                   avant, apres, pd)
    assert any("1 ligne(s) du jeu actuel ont plusieurs correspondances" in a for a in avert)


def test_pas_de_faux_cent_pour_cent():
    import lecture
    assert lecture._pct_uniques(2403 / 2413) == "99,5"
    assert lecture._pct_uniques(0.99999) == "99,9"
    assert lecture._pct_uniques(0.5) == "50"


def test_on_peut_retirer_des_doublons_apparus_apres_un_premier_retrait(client):
    """Relecture du 22/12 (X01) : regrouper des écritures crée de nouveaux doublons, qui doivent
    pouvoir être retirés eux aussi."""
    _projet(client, "impasse doublons",
            "ville;n\nParis;1\nparis;1\nLyon;2\nLyon;2\nNice;3\nLille;4\nBrest;5\nMetz;6\n")
    etape = {"op": "doublons", "col": "*"}
    assert client.post(OPERATION, json=etape).status_code == 200
    groupe = {"op": "remplacer", "col": "ville", "table": {"paris": "Paris"}}
    assert client.post(OPERATION, json=groupe).status_code == 200
    rep = client.post(OPERATION, json=etape)
    assert rep.status_code == 200, rep.text
    assert client.post(OPERATION, json=etape).status_code == 422          # plus aucun doublon
    code = client.post("/api/projets/exemple/brut")
    assert code.status_code == 200
