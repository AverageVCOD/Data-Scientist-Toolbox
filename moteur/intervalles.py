"""Intervalles de confiance à 95 % des tailles d'effet qui ne peuvent pas être négatives
(V de Cramér, η², ε²).

Un rééchantillonnage (bootstrap) ne convient pas à ces mesures : chaque tirage ajoute du hasard,
la mesure ne peut que monter, et l'intervalle finit par exclure la valeur observée et le zéro. On
utilise donc la loi « non centrée » de la statistique du test : on cherche les forces d'effet
compatibles avec le khi-deux ou le F observé. La borne basse vaut 0 quand rien n'indique un effet,
et la valeur observée reste dans l'intervalle. La borne haute est prise un peu large (prudente)."""
import numpy as np


def _noncentralite(repartition, depart, niveau):
    """Le paramètre de non-centralité tel que repartition(paramètre) = niveau (0 s'il n'y en a
    pas). `repartition` décroît quand le paramètre grandit ; `depart` : un premier ordre de
    grandeur."""
    from scipy.optimize import brentq
    if repartition(0.0) <= niveau:
        return 0.0
    haut = max(depart, 1.0) * 2 + 20
    for _ in range(60):
        v = repartition(haut)
        if not np.isfinite(v):
            return None
        if v < niveau:
            return brentq(lambda x: repartition(x) - niveau, 0.0, haut, xtol=1e-6)
        haut *= 2
    return None


def _bornes_khi2(x, ddl):
    """(bas, haut) du paramètre de non-centralité compatible avec un khi-deux observé."""
    from scipy.stats import chi2, ncx2
    if x > 5000:        # très grand effectif : approximation normale, la loi exacte est instable
        marge = 1.96 * np.sqrt(2 * ddl + 4 * (x - ddl))
        return max(0.0, x - ddl - marge), x - ddl + marge

    def repartition(nc):
        return float(chi2.cdf(x, ddl) if nc == 0 else ncx2.cdf(x, ddl, nc))

    return (_noncentralite(repartition, x, 0.975), _noncentralite(repartition, x, 0.025))


def cramer(khi2, ddl, n, k):
    """Intervalle du V de Cramér ; k = le plus petit nombre de modalités des deux variables."""
    bas, haut = _bornes_khi2(float(khi2), ddl)
    if bas is None or haut is None:
        return None
    v = np.sqrt(khi2 / (n * (k - 1)))
    lo, hi = np.sqrt(bas / (n * (k - 1))), np.sqrt((haut + ddl) / (n * (k - 1)))
    return [float(min(lo, v, 1.0)), float(min(max(hi, v), 1.0))]


def eta2(valeur, ddl1, ddl2):
    """Intervalle de η² d'une ANOVA à un facteur (ddl entre groupes, ddl dans les groupes)."""
    from scipy.stats import f, ncf
    if valeur >= 1 or ddl1 < 1 or ddl2 < 1:
        return None
    stat = (valeur / ddl1) / ((1 - valeur) / ddl2)
    n = ddl1 + ddl2 + 1
    if stat * ddl1 > 5000:
        bornes = _bornes_khi2(stat * ddl1, ddl1)
    else:
        def repartition(nc):
            return float(f.cdf(stat, ddl1, ddl2) if nc == 0 else ncf.cdf(stat, ddl1, ddl2, nc))

        bornes = (_noncentralite(repartition, stat * ddl1, 0.975),
                  _noncentralite(repartition, stat * ddl1, 0.025))
    bas, haut = bornes
    if bas is None or haut is None:
        return None
    lo, hi = bas / (bas + n), (haut + ddl1) / (haut + n)
    return [float(min(lo, valeur)), float(min(max(hi, valeur), 1.0))]


def epsilon2(h, groupes, n):
    """Intervalle de ε² = H / (n − 1), H (Kruskal-Wallis) suivant à peu près un khi-deux."""
    ddl = groupes - 1
    bas, haut = _bornes_khi2(float(h), ddl)
    if bas is None or haut is None:
        return None
    v = h / (n - 1)
    return [float(min(bas / (n - 1), v)), float(min(max((haut + ddl) / (n - 1), v), 1.0))]
