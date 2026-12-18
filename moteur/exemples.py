"""Jeu d'exemple « dinosaures » : la version nettoyée est fabriquée ici à partir du jeu brut.

Elle n'est donc pas livrée à part : un seul fichier brut, et une recette lisible. C'est UNE façon
de nettoyer parmi d'autres (garder ou non une colonne, que faire d'une valeur étrange, comment
combler les vides relèvent du regard du data scientist)."""
import difflib

import reglages as prefs

ORDRES = {"periode": ["Trias", "Jurassique", "Crétacé"],
          "etat_conservation": ["mauvais", "moyen", "bon", "excellent"],
          "taille_categorie": ["petit", "moyen", "grand", "géant"],
          "statut_fossile": ["fragment", "partiel", "complet"]}
RETIREES = ["longueur_m_copie", "poids_kg_copie", "longueur_pouces", "pays_publication",
            "commentaire_interne"]
AGES = {"Trias": (201, 252), "Jurassique": (145, 201), "Crétacé": (66, 145)}
LIMITES = {"longueur_m": (0.3, 40), "hauteur_hanche_m": (0.1, 10), "poids_kg": (0.1, 120000),
           "vitesse_kmh": (0, 80), "solidite_os": (1, 5)}


def _nombre(serie, pd):
    lus = serie.astype("string").str.replace(",", ".", regex=False)
    return pd.to_numeric(lus.str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce").astype(float)


def dinosaures_propre(brut, sortie):
    """Écrit dans `sortie` le jeu dinosaures nettoyé ; renvoie le nombre de lignes retirées."""
    pd = prefs._pandas()
    df = pd.read_csv(brut, sep=";", dtype=str, encoding="utf-8-sig")
    n0 = len(df)
    df = df.drop(columns=RETIREES)
    # nombres écrits avec une unité : « 12,5m », « 21 640 € »
    df["profondeur_fouille_m"] = _nombre(df.pop("profondeur_fouille"), pd)
    df["cout_fouille_eur"] = _nombre(df.pop("cout_fouille").astype("string")
                                     .str.replace(r"[\s\u202f\u00a0]", "", regex=True), pd)
    df["age_millions_annees"] = _nombre(df["age_millions_annees"], pd)
    # libellés : mêmes catégories écrites différemment, puis fautes de frappe sur les espèces
    for c in ("alimentation", "continent"):
        df[c] = df[c].str.strip().str.lower()
    df["continent"] = df["continent"].str.capitalize().replace({
        "Amérique du nord": "Amérique du Nord", "Amérique du sud": "Amérique du Sud"})
    df["periode"] = df["periode"].replace({"Cretace": "Crétacé"})
    df["espece"] = df["espece"].str.split().str.join(" ").str.capitalize()
    connues = df["espece"].value_counts()
    sures = list(connues[connues >= 5].index)
    df["espece"] = df["espece"].map(lambda e: (difflib.get_close_matches(e, sures, 1, 0.8)
                                               or [e])[0])
    # dates écrites de deux façons -> JJ/MM/AAAA
    dates = pd.to_datetime(df["date_decouverte"], format="mixed", dayfirst=True, errors="coerce")
    df["date_decouverte"] = dates.dt.strftime("%d/%m/%Y")
    # les colonnes de nombres (parfois écrites avec une virgule) deviennent de vrais nombres
    for c in df.columns:
        lu = _nombre(df[c], pd) if not pd.api.types.is_numeric_dtype(df[c]) else None
        if lu is not None and lu.notna().sum() >= 0.98 * df[c].notna().sum() > 0 \
                and not df[c].str.contains("[A-Za-z/]", regex=True).any():
            df[c] = lu
    # valeurs impossibles : la ligne est retirée (on ne devine pas la bonne valeur)
    mauvaises = pd.Series(False, index=df.index)
    for col, (bas, haut) in LIMITES.items():
        x = _nombre(df[col], pd)
        mauvaises |= (x < bas) | (x > haut)
    for periode, (bas, haut) in AGES.items():
        x = df["age_millions_annees"]
        mauvaises |= (df["periode"] == periode) & ((x < bas - 5) | (x > haut + 5))
    df = df[~mauvaises]
    df = df.drop_duplicates()
    # valeurs manquantes : médiane de l'espèce (nombres), valeur la plus fréquente (catégories)
    for c in df.columns:
        if not df[c].isna().any():
            continue
        x = df[c] if pd.api.types.is_numeric_dtype(df[c]) else pd.to_numeric(
            df[c].str.replace(",", ".", regex=False), errors="coerce")
        if x.notna().sum() >= 0.9 * df[c].notna().sum():
            df[c] = x.fillna(x.groupby(df["espece"]).transform("median")).fillna(x.median())
            df[c] = df[c].round(2)
        elif c == "remarques":
            df[c] = df[c].fillna("aucune")
        else:
            df[c] = df[c].fillna(df[c].mode().iloc[0])
    for c in df.columns:      # un nombre toujours entier s'écrit sans « .0 »
        if pd.api.types.is_float_dtype(df[c]) and (df[c] % 1 == 0).all():
            df[c] = df[c].astype("Int64")
    df.to_csv(sortie, sep=";", index=False, encoding="utf-8-sig", lineterminator="\n")
    return n0 - len(df)


def declarer_ordres(donnees):
    """Déclare les colonnes ordinales et leur ordre, comme le ferait un utilisateur à l'Import."""
    for nom, ordre in ORDRES.items():
        donnees.modifier_colonne(nom, type_="qualitative ordinale")
        donnees.enregistrer_ordre(nom, ordre)
    for c in donnees.etat()["colonnes"]:
        if c["indice"] and not c["valide"]:
            donnees.valider_colonne(c["orig"])
    return donnees.etat()

