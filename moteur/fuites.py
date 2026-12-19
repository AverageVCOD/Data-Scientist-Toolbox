"""Variables « trop belles pour être vraies » : presque identiques à la cible, ou qui la déterminent
presque entièrement. Ce n'est pas une preuve de triche, seulement un signal à regarder avant de
faire confiance au modèle (une copie de la cible, une mesure prise après coup, une unité
différente de la même valeur…)."""
import donnees
import reglages as prefs

lim = prefs.limite



def _liaison(cible, x, num_cible, num_x, pd):
    """(force 0..1, phrase) entre la cible et une variable, ou None si rien d'anormal."""
    d = pd.concat([cible, x], axis=1).dropna()
    if len(d) < lim('min_lignes_modele'):
        return None
    c, v = d.iloc[:, 0], d.iloc[:, 1]
    if num_cible and num_x:
        if c.nunique() < 2 or v.nunique() < 2:
            return None
        r = float(c.astype(float).corr(v.astype(float), method="spearman"))
        if abs(r) >= lim('seuil_fuite'):
            copie = abs(r) >= lim('seuil_copie')
            fin = "presque une copie" if copie else "liaison extrêmement forte"
            texte = f"corrélation des rangs de {r:.2f} avec la cible : {fin}"
            return abs(r), texte.replace(".", ","), copie
    elif not num_cible and not num_x:
        if v.nunique() > len(d) / 5 or c.nunique() < 2:
            return None
        pur = float(d.groupby(v.astype(str))[d.columns[0]].agg(
            lambda s: s.value_counts().iloc[0]).sum() / len(d))
        if pur >= lim('seuil_fuite'):
            return pur, (f"connaître cette variable suffit à deviner la cible dans "
                         f"{100 * pur:.0f} % des cas"), pur >= lim('seuil_copie')
    return None


def chercher(cible, variables):
    """[{"variable", "texte", "copie"}] pour les variables à regarder de près. `copie` : la
    variable est (presque) la cible elle-même ; sinon le lien est seulement très fort, et peut être
    légitime (la longueur d'un fémur pour prédire un poids)."""
    pd = prefs._pandas()
    df, types, _ = donnees.jeu()
    if cible not in df.columns:
        raise prefs.ErreurImport("Cette cible n'existe pas dans le jeu actuel.")
    num_c = types.get(cible) == "numérique"
    sortie = []
    for v in variables:
        if v == cible or v not in df.columns or types.get(v) not in ("numérique", "catégorielle"):
            continue
        res = _liaison(df[cible], df[v], num_c, types[v] == "numérique", pd)
        if res:
            sortie.append({"variable": v, "force": round(res[0], 3), "texte": res[1],
                           "copie": res[2]})
    return sorted(sortie, key=lambda x: -x["force"])
