"""Série temporelle : regarder une variable au fil du temps, la décomposer, la prévoir.

Tout est calculé avec numpy et scipy (aucun outil à installer en plus). Les prévisions sont
comparées sur la fin de la série, gardée de côté (jamais mélangée au hasard : l'ordre compte),
et toujours mesurées face à la prévision la plus naïve (DECISIONS T70).
"""
import numpy as np

import univarie
import reglages as prefs
from reglages import ErreurImport
from univarie import _f

lim = prefs.limite

PAS = {"jour": ("D", 7), "semaine": ("W", 52), "mois": ("M", 12), "trimestre": ("Q", 4),
       "année": ("Y", 1)}
AGREGATIONS = {"moyenne": "mean", "somme": "sum", "dernière valeur": "last"}


def candidats():
    df, types, _, ordres = univarie.jeu_actif()
    dates, valeurs = [], []
    for nom in df.columns:
        genre = univarie.genre_de(nom, types, ordres)
        if genre == "date":
            dates.append({"nom": nom, "n": int(df[nom].notna().sum())})
        elif genre == "quanti":
            valeurs.append({"nom": nom, "na_pct": round(100 * float(df[nom].isna().mean()), 1)})
    return {"dates": dates, "valeurs": valeurs, "pas": list(PAS), "agregations": list(AGREGATIONS)}


def _pas_auto(dates):
    """Le pas naturel de la série d'après l'écart habituel entre deux dates."""
    d = np.diff(np.sort(dates.dropna().unique())).astype("timedelta64[h]").astype(float) / 24
    d = d[d > 0]
    ecart = float(np.median(d)) if len(d) else 1.0
    return ("jour" if ecart <= 1.5 else "semaine" if ecart <= 8 else "mois" if ecart <= 40
            else "trimestre" if ecart <= 100 else "année")


def _serie(df, date, valeur, pas, agregation):
    """La série régulière : une valeur par période ; les périodes vides sont comblées."""
    import pandas as pd
    sous = df[[date, valeur]].dropna()
    if len(sous) < lim('min_points_serie'):
        raise ErreurImport(f"Il faut au moins {lim('min_points_serie')} lignes avec une date et "
        f"une valeur ; "
                           f"il y en a {len(sous)}.")
    auto = pas in (None, "", "auto")
    pas = _pas_auto(sous[date]) if auto else pas
    if pas not in PAS:
        raise ErreurImport("Ce pas de temps n'existe pas.")
    if agregation not in AGREGATIONS:
        raise ErreurImport("Cette façon de regrouper n'existe pas.")
    ordre = list(PAS)
    while True:
        code = PAS[pas][0]
        periode = sous[date].dt.to_period(code)
        if periode.nunique() <= lim('max_points_serie') or pas == "année":
            break
        pas = ordre[ordre.index(pas) + 1]
    s = sous[valeur].astype(float).groupby(periode).agg(AGREGATIONS[agregation])
    complet = pd.period_range(s.index.min(), s.index.max(), freq=code)
    vides = int(len(complet) - len(s))
    s = s.reindex(complet)
    return s, pas, vides


def _saison(pas, n, demande):
    m = int(demande) if demande else PAS[pas][1]
    return m if m >= 2 and n >= 2 * m else 0


def _decomposer(y, m, multiplicatif):
    """Décomposition classique : tendance (moyenne mobile centrée), saison, reste."""
    n = len(y)
    if m >= 2:
        noyau = np.ones(m + 1 if m % 2 == 0 else m)
        if m % 2 == 0:
            noyau[0] = noyau[-1] = 0.5
        noyau /= noyau.sum()
        demi = len(noyau) // 2
        tendance = np.full(n, np.nan)
        tendance[demi:n - demi] = np.convolve(y, noyau, mode="valid")
    else:
        t = np.arange(n)
        tendance = np.polyval(np.polyfit(t, y, 1), t)
    ecart = y / tendance if multiplicatif else y - tendance
    saison = np.zeros(n)
    if m >= 2:
        base = np.array([np.nanmean(ecart[i::m]) for i in range(m)])
        base = base / base.mean() if multiplicatif else base - base.mean()
        saison = np.tile(base, n // m + 1)[:n]
    reste = y / (tendance * saison) if multiplicatif else y - tendance - saison
    return tendance, saison, reste


def _acf(x, kmax):
    x = np.asarray(x, float) - np.mean(x)
    c0 = float((x * x).sum())
    return [1.0] + [float((x[k:] * x[:-k]).sum() / c0) for k in range(1, kmax + 1)]


def _pacf(acf):
    """Autocorrélation partielle par la récurrence de Durbin-Levinson."""
    kmax = len(acf) - 1
    phi = np.zeros((kmax + 1, kmax + 1))
    res = [1.0]
    for k in range(1, kmax + 1):
        if k == 1:
            phi[1, 1] = acf[1]
        else:
            num = acf[k] - sum(phi[k - 1, j] * acf[k - j] for j in range(1, k))
            den = 1 - sum(phi[k - 1, j] * acf[j] for j in range(1, k))
            phi[k, k] = num / den if den else 0.0
            for j in range(1, k):
                phi[k, j] = phi[k - 1, j] - phi[k, k] * phi[k - 1, k - j]
        res.append(float(phi[k, k]))
    return res


# ------------------------------------------------------------------- modèles de prévision
def _ses(y, alpha):
    niveau, ajuste = y[0], [y[0]]
    for v in y[1:]:
        ajuste.append(niveau)
        niveau = alpha * v + (1 - alpha) * niveau
    return niveau, np.array(ajuste)


def _holt(y, alpha, beta):
    niveau, pente = y[0], y[1] - y[0]
    ajuste = [y[0]]
    for v in y[1:]:
        ajuste.append(niveau + pente)
        nouveau = alpha * v + (1 - alpha) * (niveau + pente)
        pente = beta * (nouveau - niveau) + (1 - beta) * pente
        niveau = nouveau
    return niveau, pente, np.array(ajuste)


def _hw(y, m, alpha, beta, gamma):
    niveau = y[:m].mean()
    pente = (y[m:2 * m].mean() - y[:m].mean()) / m
    saison = list(y[:m] - niveau)
    ajuste = []
    for t, v in enumerate(y):
        s = saison[t % m]
        ajuste.append(niveau + pente + s)
        nouveau = alpha * (v - s) + (1 - alpha) * (niveau + pente)
        pente = beta * (nouveau - niveau) + (1 - beta) * pente
        saison[t % m] = gamma * (v - nouveau) + (1 - gamma) * s
        niveau = nouveau
    return niveau, pente, saison, np.array(ajuste)


def _optimiser(erreur, nb):
    """Cherche les coefficients de lissage (entre 0 et 1) qui minimisent l'erreur d'ajustement."""
    from scipy.optimize import minimize
    meilleur = None
    for depart in (0.3, 0.7):
        r = minimize(lambda p: erreur(*np.clip(p, 0.01, 0.99)), [depart] * nb,
                     bounds=[(0.01, 0.99)] * nb, method="L-BFGS-B")
        if meilleur is None or r.fun < meilleur.fun:
            meilleur = r
    return [float(v) for v in np.clip(meilleur.x, 0.01, 0.99)]


def _coef(nom, v):
    return f"{nom} = {v:.2f}".replace(".", ",")


def _ajuster(nom, y, m):
    """Ajuste un modèle sur y ; renvoie (prévision à h pas, valeurs ajustées, détail)."""
    n = len(y)
    if nom == "naif":
        return (lambda h: np.full(h, y[-1]), np.r_[y[0], y[:-1]], "")
    if nom == "saisonnier":
        return (lambda h: np.array([y[n - m + (i % m)] for i in range(h)]),
                np.r_[y[:m], y[:-m]], f"saison de {m} périodes")
    if nom == "moyenne":
        w = max(2, min(m if m else 3, n // 2))
        return (lambda h: np.full(h, y[-w:].mean()),
                np.array([y[max(0, t - w):t].mean() if t else y[0] for t in range(n)]),
                f"moyenne des {w} dernières périodes")
    if nom == "ses":
        (a,) = _optimiser(lambda a: float(((y[1:] - _ses(y, a)[1][1:]) ** 2).sum()), 1)
        niveau, ajuste = _ses(y, a)
        return lambda h: np.full(h, niveau), ajuste, _coef("α", a)
    if nom == "holt":
        a, b = _optimiser(lambda a, b: float(((y[1:] - _holt(y, a, b)[2][1:]) ** 2).sum()), 2)
        niveau, pente, ajuste = _holt(y, a, b)
        return (lambda h: niveau + pente * np.arange(1, h + 1), ajuste,
                _coef("α", a) + ", " + _coef("β", b))
    a, b, g = _optimiser(lambda a, b, g: float(((y[m:] - _hw(y, m, a, b, g)[3][m:]) ** 2).sum()),
                         3)
    niveau, pente, saison, ajuste = _hw(y, m, a, b, g)
    return (lambda h: np.array([niveau + pente * (i + 1) + saison[(n + i) % m]
                                for i in range(h)]), ajuste,
            ", ".join((_coef("α", a), _coef("β", b), _coef("γ", g))))


NOMS = {"naif": "Naïf (la dernière valeur)",
        "saisonnier": "Naïf saisonnier (même période l'an dernier)",
        "moyenne": "Moyenne mobile", "ses": "Lissage exponentiel simple",
        "holt": "Lissage de Holt (avec tendance)",
        "hw": "Holt-Winters (tendance et saison)"}


def _modeles_possibles(n_train, m):
    liste = ["naif", "moyenne", "ses", "holt"]
    if m:
        liste.insert(1, "saisonnier")
        if n_train >= 2 * m + 2:
            liste.append("hw")
    return liste


def _erreurs(reel, prevu, echelle):
    e = reel - prevu
    mae = float(np.abs(e).mean())
    zero = bool((reel == 0).any())
    return {"mae": _f(mae), "rmse": _f(np.sqrt((e ** 2).mean())),
            "mape": None if zero else _f(100 * np.abs(e / reel).mean()),
            "mase": _f(mae / echelle) if echelle > 0 else None}


def analyser(date, valeur, pas=None, agregation="moyenne", saison=None, test=None, horizon=None,
             multiplicatif=False):
    df, types, _, ordres = univarie.jeu_actif()
    for v, g in ((date, "date"), (valeur, "quanti")):
        if v not in df.columns or univarie.genre_de(v, types, ordres) != g:
            raise ErreurImport(f"« {v} » n'est pas une variable "
                               f"{'de type date' if g == 'date' else 'quantitative'}.")
    s, pas, vides = _serie(df, date, valeur, pas, agregation)
    n = len(s)
    if n < lim('min_points_serie'):
        raise ErreurImport(f"La série ne compte que {n} période(s) : il en faut au moins "
                           f"{lim('min_points_serie')} (essaie un pas de temps plus fin).")
    manquantes = int(s.isna().sum())
    y = s.interpolate(limit_direction="both").to_numpy(float)
    m = _saison(pas, n, saison)
    multiplicatif = bool(multiplicatif) and bool((y > 0).all())
    tendance, sai, reste = _decomposer(y, m, multiplicatif)
    kacf = min(lim('max_acf'), n // 2 - 1)
    acf = _acf(y, kacf)
    t = np.arange(n)
    from scipy import stats
    tau, p_tau = stats.kendalltau(t, y)
    force = None
    if m:
        r = reste[~np.isnan(reste)]
        base = (y / tendance) if multiplicatif else (y - tendance)
        base = base[~np.isnan(base)]
        if np.var(base) > 0:
            force = _f(max(0.0, 1 - float(np.var(r)) / float(np.var(base))))
    # prévision : la fin de la série est gardée de côté
    h_test = int(test) if test else max(2, min(max(m, 3), n // 4))
    if not 2 <= h_test <= n // 2:
        raise ErreurImport(f"La période de test doit compter de 2 à {n // 2} périodes.")
    h_prev = int(horizon) if horizon else max(2, h_test)
    if not 1 <= h_prev <= max(n, 12):
        raise ErreurImport("L'horizon de prévision est trop grand pour cette série.")
    train, vrai = y[:-h_test], y[-h_test:]
    echelle = float(np.abs(np.diff(train)).mean())
    resultats = []
    for nom in _modeles_possibles(len(train), m):
        try:
            prevoir, _, detail = _ajuster(nom, train, m)
            prevu = prevoir(h_test)
        except (ValueError, FloatingPointError):
            continue
        resultats.append({"id": nom, "nom": NOMS[nom], "detail": detail,
                          "prevu": [_f(v) for v in prevu], **_erreurs(vrai, prevu, echelle)})
    resultats.sort(key=lambda r: r["rmse"] if r["rmse"] is not None else 1e300)
    meilleur = resultats[0]
    naif = next(r for r in resultats if r["id"] == "naif")
    # chaque modèle est ré-ajusté sur toute la série pour prévoir l'avenir (que l'utilisateur peut
    # choisir : le meilleur sur la période de test n'est pas forcément celui qu'il veut)
    suite = s.index[-1] + np.arange(1, h_prev + 1)
    previsions = {}
    for r in resultats:
        try:
            prevoir, ajuste, detail = _ajuster(r["id"], y, m)
            futur = prevoir(h_prev)
        except (ValueError, FloatingPointError):
            continue
        sigma = float(np.std(y[1:] - ajuste[1:])) if n > 2 else 0.0
        largeur = 1.96 * sigma * np.sqrt(np.arange(1, h_prev + 1))
        previsions[r["id"]] = {"nom": r["nom"], "detail": detail,
                               "valeurs": [_f(v) for v in futur],
                               "bas": [_f(v - w) for v, w in zip(futur, largeur)],
                               "haut": [_f(v + w) for v, w in zip(futur, largeur)]}
    avis = []
    if meilleur["id"] != "naif" and naif["rmse"] and meilleur["rmse"] >= 0.9 * naif["rmse"]:
        avis.append("Le meilleur modèle fait à peine mieux que la prévision naïve (la dernière "
                    "valeur répétée) : cette série est difficile à prévoir avec ces méthodes.")
    if meilleur["id"] == "naif":
        avis.append("Aucun modèle ne bat la prévision naïve sur la période de test : à ce stade, "
                    "répéter la dernière valeur est le choix le plus honnête.")
    if h_test < 8:
        avis.append("La période de test est courte : le classement des modèles peut être dû au "
                    "hasard. Allonge-la si la série le permet.")
    if vides:
        avis.append(f"{vides} période(s) sans aucune ligne ont été comblées par interpolation.")
    if manquantes - vides > 0:
        avis.append(f"{manquantes - vides} période(s) n'avaient pas de valeur ; elles ont été "
                    "comblées par interpolation.")
    if not m:
        avis.append("Aucune saison n'a été retenue (série trop courte pour son pas de temps, ou "
                    "saison à 1 période) : ni décomposition saisonnière, ni Holt-Winters.")
    etiq = [str(p) for p in s.index]
    return {"date": date, "valeur": valeur, "pas": pas, "agregation": agregation, "n": n,
            "saison": m, "multiplicatif": multiplicatif, "vides": vides,
            "debut": etiq[0], "fin": etiq[-1], "etiquettes": etiq,
            "y": [_f(v) for v in y], "reel": [None if np.isnan(v) else _f(v) for v in s],
            "tendance": [_f(v) if np.isfinite(v) else None for v in tendance],
            "saisonnalite": [_f(v) for v in sai],
            "reste": [_f(v) if np.isfinite(v) else None for v in reste],
            "force_saison": force, "kendall": {"tau": _f(tau), "p": _f(p_tau)},
            "acf": [_f(v) for v in acf], "pacf": [_f(v) for v in _pacf(acf)],
            "seuil_acf": _f(1.96 / np.sqrt(n)),
            "test": {"n": h_test, "etiquettes": etiq[-h_test:], "modeles": resultats},
            "meilleur": meilleur["id"],
            "prevision": {"horizon": h_prev, "etiquettes": [str(p) for p in suite],
                          "modeles": previsions},
            "avis": avis}
