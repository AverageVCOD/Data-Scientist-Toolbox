"""La valeur d'une taille d'effet doit rester dans son intervalle, et 0 doit rester possible
quand il n'y a aucun effet (relecture du 22/12, point T01)."""
import numpy as np
import pytest
from scipy import stats


@pytest.mark.parametrize("graine", range(30))
def test_sans_effet_la_valeur_reste_dans_l_intervalle(graine):
    import intervalles
    rng = np.random.default_rng(graine)
    n = 300
    a, b = rng.integers(0, 5, n), rng.integers(0, 6, n)
    table = np.zeros((5, 6))
    np.add.at(table, (a, b), 1)
    khi = stats.chi2_contingency(table, correction=False)[0]
    v = np.sqrt(khi / (n * 4))
    lo, hi = intervalles.cramer(khi, 20, n, 5)
    assert lo <= v <= hi
    gs = [rng.normal(size=40) for _ in range(3)]
    tout = np.concatenate(gs)
    entre = sum(len(g) * (g.mean() - tout.mean()) ** 2 for g in gs)
    eta = entre / ((tout - tout.mean()) ** 2).sum()
    lo_e, hi_e = intervalles.eta2(eta, 2, 117)
    assert lo_e <= eta <= hi_e
    h = stats.kruskal(*gs).statistic
    lo_h, hi_h = intervalles.epsilon2(h, 3, 120)
    assert lo_h <= h / 119 <= hi_h
    if stats.chi2.sf(khi, 20) > 0.05:
        assert lo == 0
    if stats.f_oneway(*gs).pvalue > 0.05:
        assert lo_e == 0
    if stats.kruskal(*gs).pvalue > 0.05:
        assert lo_h == 0


def test_effet_net_et_grands_effectifs():
    import intervalles
    lo, hi = intervalles.eta2(0.150, 2, 2397)       # le relecteur trouvait [0,136 ; 0,166]
    assert 0.10 < lo < 0.150 < hi < 0.20
    for args in ((60000.0, 20, 200000, 5), (90000.0, 4, 200000, 3)):
        lo, hi = intervalles.cramer(*args)
        v = np.sqrt(args[0] / (args[2] * (args[3] - 1)))
        assert 0 < lo <= v <= hi <= 1 and hi - lo < 0.02
    lo, hi = intervalles.eta2(0.3, 3, 199996)
    assert 0.29 < lo < 0.3 < hi < 0.31
