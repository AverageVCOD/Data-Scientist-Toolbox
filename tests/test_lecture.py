"""Lecture des fichiers : écriture des nombres, entiers avec cases vides, formats."""
import math

import pandas as pd
import pytest

from lecture import affichable, texte_vers_nombre


def test_entiers_avec_cases_vides_restent_des_entiers():
    s = pd.Series([2013.0, math.nan, 2010.0])
    assert [v for v in affichable(s) if v == v] == [2013, 2010]
    assert all(isinstance(v, int) for v in affichable(s) if v == v)


def test_decimaux_vrais_inchanges():
    s = pd.Series([2013.5, math.nan, 2010.0])
    assert list(affichable(s))[0] == 2013.5


def test_colonne_deja_entiere_inchangee():
    s = pd.Series([1, 2, 3])
    assert list(affichable(s)) == [1, 2, 3]


def test_texte_vers_nombre_virgule_et_milliers():
    assert texte_vers_nombre("12,5") == 12.5
    assert texte_vers_nombre("1 200") == 1200
    assert texte_vers_nombre("21 640") == 21640


def test_formats_stata_et_parquet(client, tmp_path):
    pytest.importorskip("pyarrow")
    pyreadstat = pytest.importorskip("pyreadstat")
    client.post("/api/projets/nouveau", json={"nom": "essai formats"})   # n'abîme pas l'exemple
    df = pd.DataFrame({"x": [1.5, 2.5, 3.0, 4.0] * 5, "groupe": ["a", "b", "a", "b"] * 5})
    for nom, ecrire in (("t.dta", lambda p: df.to_stata(p, write_index=False)),
                        ("t.parquet", lambda p: df.to_parquet(p)),
                        ("t.sav", lambda p: pyreadstat.write_sav(df, str(p)))):
        fichier = tmp_path / nom
        ecrire(fichier)
        r = client.post(f"/api/projet/fichier?nom={nom}", content=fichier.read_bytes())
        assert r.status_code == 200, r.text
        etat = client.get("/api/projet").json()
        assert etat["lignes"] == 20 and [c["nom"] for c in etat["colonnes"]] == ["x", "groupe"]
