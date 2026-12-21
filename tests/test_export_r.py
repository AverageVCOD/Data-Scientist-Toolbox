"""Le code R généré : ce qu'il doit contenir, ce qu'il ne doit plus contenir."""
import exportr_stats


def test_taille_d_effet_dans_le_code_r():
    assert "d de Cohen" in "\n".join(exportr_stats._taille_effet("Test t de Welch"))
    assert "η²" in "\n".join(exportr_stats._taille_effet("ANOVA à un facteur"))
    assert "η²" in "\n".join(exportr_stats._taille_effet("ANOVA de Welch (variances inégales)"))
    assert "ε²" in "\n".join(exportr_stats._taille_effet("Test de Kruskal-Wallis"))
    assert "r :" in "\n".join(exportr_stats._taille_effet("Test de Mann-Whitney"))


def test_pas_d_ancienne_fonction_decouper():
    import exportr
    assert "decouper <- function" not in exportr.UTILITAIRES
    assert "dst_paquets" in exportr.UTILITAIRES


def test_en_tete_du_code_r_explique_comment_l_executer():
    """Le code R exporté dit comment l'exécuter (RStudio, ou Rscript avec un miroir)."""
    import exportr
    assert "rstudio-desktop" in exportr.UTILITAIRES and "options(repos" in exportr.UTILITAIRES


def test_holt_winters_du_code_r_accepte_les_saisons_longues():
    """`hw()` de forecast refuse plus de 24 périodes par saison (« Frequency too high »)."""
    import exportr_modeles
    assert "hw(" not in exportr_modeles.PREVISION_R["hw"]
    assert "HoltWinters(" in exportr_modeles.PREVISION_R["hw"]


def test_ouvrir_dans_rstudio_ecrit_les_fichiers(client, dinosaures):
    from pathlib import Path
    opt = client.get("/api/exploitation/ouvrir").json()
    assert set(opt) == {"rstudio", "windows", "dossier"}
    # hors Windows ou sans RStudio : une erreur claire, mais les fichiers sont déjà écrits
    rep = client.post("/api/exploitation/ouvrir", json={"avec": "rstudio"})
    if not opt["rstudio"]:
        assert rep.status_code == 422 and "RStudio" in rep.json()["detail"]
    dossiers = [d for d in (Path(opt["dossier"])).iterdir() if d.is_dir()]
    assert dossiers and any(dossiers[0].rglob("*.R*"))
    assert client.post("/api/exploitation/ouvrir", json={"avec": "autre"}).status_code == 422
