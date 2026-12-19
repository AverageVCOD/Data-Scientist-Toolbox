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
