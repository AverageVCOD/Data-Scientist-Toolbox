"""Le jeu de données comme un tableur (tri, recherche, filtres) et la fiche d'une ligne
comparée à l'ensemble. Travaille sur le jeu modifié ; le numéro de ligne est celui du fichier."""
import re

import donnees
import reglages as prefs
from lecture import _cle
from reglages import ErreurImport, _pandas, taille_tableau

lim = prefs.limite
COMPARAISON = re.compile(r"^\s*(>=|<=|>|<|=)\s*(-?\d+(?:[.,]\d+)?)\s*$")
INTERVALLE = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(?:\.\.|;|à)\s*(-?\d+(?:[.,]\d+)?)\s*$")


def _x(texte):
    return float(texte.replace(",", "."))


def _filtre_colonne(serie, texte, numerique):
    """Masque des lignes qui répondent au filtre d'une colonne : « >12 », « 10..20 », ou un mot."""
    texte = texte.strip()
    if numerique:
        m, i = COMPARAISON.match(texte), INTERVALLE.match(texte)
        x = serie.astype(float)
        if m:
            v, op = _x(m.group(2)), m.group(1)
            return {">": x > v, "<": x < v, ">=": x >= v, "<=": x <= v, "=": x == v}[op]
        if i:
            a, b = sorted((_x(i.group(1)), _x(i.group(2))))
            return x.between(a, b)
    cle = _cle(texte)
    if texte.lower() in ("vide", "manquant", "manquante"):
        return serie.isna()
    return serie.map(lambda v: "" if v != v or v is None else _cle(str(v))).str.contains(
        cle, regex=False)


def _valeur(v, pd):
    if v is None or v is pd.NaT or (isinstance(v, float) and v != v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%d/%m/%Y")
    if hasattr(v, "item"):
        v = v.item()
    return v


def tableau(corps):
    """Une page de lignes du jeu modifié : tri, recherche, filtres, nombre de lignes."""
    pd = _pandas()
    df, types, _ = donnees.jeu(garder_lignes=True)
    infos = {c["nom"]: c for c in donnees.etat()["colonnes"]}
    masque = pd.Series(True, index=df.index)
    for nom, texte in (corps.get("filtres") or {}).items():
        if nom in df.columns and str(texte).strip():
            numerique = types.get(nom) == "numérique"
            masque &= _filtre_colonne(df[nom], str(texte), numerique).fillna(False)
    mot = _cle(str(corps.get("recherche") or ""))
    if mot:
        trouve = pd.Series(False, index=df.index)
        for nom in df.columns:
            trouve |= df[nom].map(lambda v: "" if v != v else _cle(str(v))).str.contains(
                mot, regex=False)
        masque &= trouve
    df = df[masque]
    tri, sens = corps.get("tri"), corps.get("sens")
    if tri in df.columns and sens in ("asc", "desc"):
        cle = (lambda s: s.map(lambda v: "" if v != v else _cle(str(v)))) \
            if types.get(tri) != "numérique" and not pd.api.types.is_datetime64_any_dtype(df[tri]) \
            else None
        df = df.sort_values(tri, ascending=sens == "asc", na_position="last", kind="stable",
                            key=cle)
    total = len(df)
    n, est_pct, _ = taille_tableau(corps.get("taille") or prefs.lire_config()["tableau_defaut"])
    # un pourcentage se compte sur le jeu entier, pas sur le résultat d'un filtre
    voulu = max(1, round(int(masque.size) * n / 100)) if est_pct else n
    plafond = lim("tableau_lignes_max")
    n_aff = min(voulu, plafond, max(total, 1))
    debut = max(0, int(corps.get("debut") or 0))
    if debut >= total:
        debut = 0
    page = df.iloc[debut:debut + n_aff]
    colonnes = [{"nom": c, "type": types.get(c), "dec": infos.get(c, {}).get("dec", 2)}
                for c in df.columns]
    return {"colonnes": colonnes, "total_jeu": int(masque.size), "total": total,
            "debut": debut, "voulu": voulu, "plafond": plafond, "tronque": voulu > plafond,
            "lignes": [{"ligne": int(i), "valeurs": [_valeur(v, pd) for v in r]}
                       for i, r in zip(page.index, page.itertuples(index=False))]}


def _position(x, v):
    """Part des valeurs de la colonne qui sont inférieures ou égales à v."""
    return float((x <= v).mean())


def ligne(numero):
    """Une ligne du jeu modifié, colonne par colonne, face à l'ensemble des lignes."""
    pd = _pandas()
    df, types, _ = donnees.jeu(garder_lignes=True)
    if numero not in df.index:
        raise ErreurImport(f"La ligne n° {numero} n'est pas dans le jeu modifié : elle n'existe "
                           "pas dans le fichier, ou une opération de la Vérification l'a retirée.")
    infos = {c["nom"]: c for c in donnees.etat()["colonnes"]}
    sortie, manquantes, atypiques, rares = [], 0, 0, 0
    for nom in df.columns:
        v, x = df.at[numero, nom], df[nom]
        fiche = {"nom": nom, "type": types.get(nom), "dec": infos.get(nom, {}).get("dec", 2),
                 "valeur": _valeur(v, pd), "manquantes_pct": round(100 * float(x.isna().mean()), 1)}
        if fiche["valeur"] is None:
            manquantes += 1
        elif types.get(nom) == "numérique":
            y = x.dropna().astype(float)
            b = donnees._bornes(y)
            fiche.update(mediane=float(y.median()), moyenne=float(y.mean()),
                         minimum=float(y.min()), maximum=float(y.max()),
                         position=round(100 * _position(y, float(v)), 1),
                         z=round((float(v) - float(y.mean())) / float(y.std()), 2)
                         if len(y) > 1 and y.std() > 0 else None,
                         atypique=bool(b and not b[0] <= float(v) <= b[1]))
            atypiques += fiche["atypique"]
        else:
            part = float((x.map(donnees._etiq) == donnees._etiq(v)).mean())
            fiche.update(frequence_pct=round(100 * part, 1), rare=part < 0.05
                         and x.nunique() <= lim("max_modalites"))
            rares += fiche["rare"]
        sortie.append(fiche)
    place = list(df.index)
    k = place.index(numero)
    return {"ligne": int(numero), "total": len(df), "colonnes": sortie,
            "precedente": int(place[k - 1]) if k else None,
            "suivante": int(place[k + 1]) if k + 1 < len(place) else None,
            "resume": {"manquantes": manquantes, "atypiques": atypiques, "rares": rares}}
