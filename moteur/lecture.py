"""Lecture des fichiers (CSV, TXT, Excel) et détection des types de colonnes.
On lit sans rien modifier : les types ne sont que des propositions (CONTEXTE §5, §6)."""
import codecs
import csv
import importlib.util
import re
import warnings
import reglages as prefs
from reglages import CHOIX, ErreurImport, _pandas, lire_config

lim = prefs.limite


MANQUANTS = ["", "NA", "N/A", "n/a", "NaN", "nan", "NULL", "null", "None", "?", "-", "#N/A"]
RE_ID = re.compile(r"(^|[^a-zà-ÿ])(id|uuid|guid)([^a-zà-ÿ]|$)|identifiant", re.I)
RE_DATE = re.compile(r"^\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}([ T]\d{1,2}:\d{2}(:\d{2})?)?\s*$")
# un nombre, avec ou sans séparateur de milliers (espace, point, virgule), puis une unité éventuelle
_NOMBRE = r"-?(?:\d{1,3}(?:[\s.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
RE_UNITE = re.compile(rf"^\s*({_NOMBRE})\s*([^\d\s.,][^\d]*?)?\s*$")
# séparateur de milliers sans ambiguïté : une espace, ou plusieurs séparateurs, ou les deux types
RE_MILLIERS = re.compile(r"^-?\d{1,3}(?:\s\d{3})+(?:[.,]\d+)?$|^-?\d{1,3}(?:[.,]\d{3}){2,}$"
                         r"|^-?\d{1,3}(?:,\d{3})+\.\d+$|^-?\d{1,3}(?:\.\d{3})+,\d+$")
SEUIL_TEXTE, SEUIL_CATEGORIE = 0.65, 0.30   # part de valeurs différentes (H22)
RE_NOMBRE = re.compile(r"^\s*-?\d+([.,]\d+)?\s*$")



# ------------------------------------------------------- détection de format
def detecter_encodage(chemin):
    with open(chemin, "rb") as f:
        brut = f.read(1_000_000)
    if brut.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    try:
        codecs.getincrementaldecoder("utf-8")().decode(brut, final=False)
        return "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        brut.decode("cp1252")
        return "cp1252"
    except UnicodeDecodeError:
        return "latin-1"


def _echantillon(chemin, encodage, n=30):
    lignes = []
    with open(chemin, encoding=encodage, errors="replace", newline="") as f:
        for ligne in f:
            if ligne.strip():
                lignes.append(ligne.rstrip("\r\n"))
            if len(lignes) >= n:
                break
    return lignes


def detecter_csv(chemin):
    """Renvoie séparateur, virgule décimale, encodage et présence d'en-têtes."""
    with open(chemin, "rb") as f:
        if b"\x00" in f.read(4096):
            raise ErreurImport("Ce fichier ne ressemble pas à un fichier texte (CSV). "
                               "Vérifie que tu as choisi le bon fichier.")
    encodage = detecter_encodage(chemin)
    lignes = _echantillon(chemin, encodage)
    if not lignes:
        raise ErreurImport("Le fichier est vide.")
    meilleur = (",", 0.0, 0)
    for sep in [";", "\t", ",", "|"]:
        comptes = [len(ligne) - 1 for ligne in csv.reader(lignes, delimiter=sep)]
        frequent = max(set(comptes), key=comptes.count)
        part = comptes.count(frequent) / len(comptes)
        if frequent > 0 and (part, frequent) > meilleur[1:]:
            meilleur = (sep, part, frequent)
    sep = meilleur[0]
    champs = [c.strip() for ligne in csv.reader(lignes, delimiter=sep) for c in ligne]
    virgules = sum(bool(re.fullmatch(r"-?\d+,\d+", c)) for c in champs)
    points = sum(bool(re.fullmatch(r"-?\d+\.\d+", c)) for c in champs)
    decimal = "," if sep != "," and virgules > points else "."
    premiere = [c.strip() for c in next(csv.reader(lignes[:1], delimiter=sep))]
    valeurs = [c for c in premiere if c]
    sans_entete = bool(valeurs) and all(RE_NOMBRE.match(c) for c in valeurs)
    return {"sep": sep, "decimal": decimal, "encodage": encodage, "entete": not sans_entete,
            "feuille": None}


def feuilles_excel(chemin):
    try:
        import openpyxl

        classeur = openpyxl.load_workbook(chemin, read_only=True)
        noms = list(classeur.sheetnames)
        classeur.close()
        return noms
    except ImportError:
        raise ErreurImport("Il manque l'outil openpyxl pour lire Excel. Sur l'Accueil, clique sur "
                           "« Installer l'essentiel ».")
    except Exception:
        raise ErreurImport("Ce fichier n'est pas un classeur Excel (.xlsx) valide.")


def reperer_excel(chemin, feuille=None):
    """(feuille, numéro de la ligne des noms de colonnes) d'un classeur « réaliste » : la feuille
    la plus remplie (une feuille de notes placée en premier ne compte pas), et la première ligne
    assez large pour être un en-tête (un titre au-dessus du tableau est sauté)."""
    import openpyxl

    classeur = openpyxl.load_workbook(chemin, read_only=True, data_only=True)
    try:
        noms = [feuille] if feuille in classeur.sheetnames else classeur.sheetnames
        meilleur = (-1, noms[0], [])
        for nom in noms:
            page = classeur[nom]
            if not hasattr(page, "iter_rows"):          # feuille de graphique
                continue
            remplies = [sum(v is not None and str(v).strip() != "" for v in ligne)
                        for ligne in page.iter_rows(max_row=200, values_only=True)]
            if sum(remplies) > meilleur[0]:
                meilleur = (sum(remplies), nom, remplies)
    finally:
        classeur.close()
    _, nom, remplies = meilleur
    largeur = max(remplies, default=0)
    seuil = max(2, -(-6 * largeur // 10))       # au moins 60 % de la largeur du tableau
    ligne = next((i for i, n in enumerate(remplies[:30], 1) if n >= seuil), 1)
    return nom, ligne


RE_TOTAL = r"(?i)^\s*(sous[- ]?total|total(\s+g[ée]n[ée]ral)?)\s*:?\s*$"


def lignes_total(df):
    """Masque des lignes dont une case vaut exactement « Total » (ou « Sous-total »…)."""
    marque = None
    for col in df.columns:
        s = df[col]
        if s.dtype == object or str(s.dtype) in ("str", "string"):
            trouve = s.astype("string").str.match(RE_TOTAL).fillna(False).astype(bool)
            marque = trouve if marque is None else marque | trouve
    return marque


def _compter_lignes(chemin):
    total = 0
    with open(chemin, "rb") as f:
        while morceau := f.read(16_000_000):
            total += morceau.count(b"\n")
    return total


def _partiel(taille):
    try:
        import psutil

        dispo = psutil.virtual_memory().available
    except Exception:
        dispo = 2e9
    return taille * 8 > dispo


# ------------------------------------------------------------------- lecture
def _noms_propres(colonnes):
    vus, noms = {}, []
    for i, c in enumerate(colonnes, 1):
        nom = str(c).strip()
        if not nom or nom.startswith("Unnamed:"):
            nom = f"Colonne {i}"
        base = nom
        vus[base] = vus.get(base, 0) + 1
        if vus[base] > 1:
            nom = f"{base}_{vus[base]}"
        noms.append(nom)
    return noms


# formats d'autres logiciels : genre -> (outil à installer, lecture pandas)
FORMATS_STATS = {"spss": "pyreadstat", "stata": None, "parquet": "pyarrow"}


def _lire_stats(pd, chemin, genre, nrows):
    """SPSS (.sav), Stata (.dta) et Parquet : les colonnes à étiquettes (Oui/Non…) sont lues avec
    leurs étiquettes, pas avec leurs codes, comme dans le logiciel d'origine."""
    outil = FORMATS_STATS[genre]
    if outil and importlib.util.find_spec(outil) is None:
        raise ErreurImport(f"Il manque l'outil {outil} pour lire ce format. Ouvre l'Accueil, "
                           "onglet « Mon ordinateur », puis installe-le.")
    if genre == "spss":
        df = pd.read_spss(chemin, convert_categoricals=True)
    elif genre == "stata":
        df = pd.read_stata(chemin, convert_categoricals=True)
    else:
        df = pd.read_parquet(chemin)
    for col in df.columns:
        if str(df[col].dtype) == "category":
            df[col] = df[col].astype(object).where(df[col].notna(), None)
    return df.head(nrows) if nrows else df


def lire(chemin, genre, reg, nrows=None):
    pd = _pandas()
    entete = 0 if reg["entete"] else None
    try:
        if genre == "excel":
            haut = max(int(reg.get("ligne_entete") or 1), 1) - 1   # lignes avant le tableau
            df = pd.read_excel(chemin, sheet_name=reg.get("feuille") or 0,
                               header=haut if reg["entete"] else None,
                               skiprows=None if reg["entete"] else haut,
                               na_values=MANQUANTS, nrows=nrows)
            vides = [c for c in df.columns
                     if str(c).startswith("Unnamed:") and df[c].isna().all()]
            df = df.drop(columns=vides)
        elif genre in FORMATS_STATS:
            df = _lire_stats(pd, chemin, genre, nrows)
        else:
            df = pd.read_csv(chemin, sep=reg["sep"], decimal=reg["decimal"],
                             encoding=reg["encodage"], header=entete, na_values=MANQUANTS,
                             low_memory=False, nrows=nrows)
    except pd.errors.EmptyDataError:
        raise ErreurImport("Le fichier est vide.")
    except pd.errors.ParserError:
        raise ErreurImport("Certaines lignes n'ont pas le même nombre de colonnes. Vérifie le "
                           "séparateur dans « Lecture du fichier ».")
    except UnicodeDecodeError:
        raise ErreurImport("Les accents ne sont pas lisibles avec cet encodage. Essaie un autre "
                           "encodage dans « Lecture du fichier ».")
    except ValueError as e:
        raise ErreurImport(f"Le fichier n'a pas pu être lu : {e}")
    except Exception as e:
        raise ErreurImport(f"Le fichier n'a pas pu être lu : {e}")
    if df.shape[1] == 0 or len(df.columns) == 0:
        raise ErreurImport("Aucune colonne n'a été trouvée dans ce fichier.")
    df.columns = _noms_propres(
        df.columns if entete == 0 else [""] * len(df.columns))
    if reg.get("sans_total"):
        marque = lignes_total(df)
        if marque is not None and marque.any():
            df = df[~marque].reset_index(drop=True)
            df = df.infer_objects()
    return df


# --------------------------------------------------------------------- types
def affichable(serie):
    """La série prête à être écrite : une colonne de nombres entiers qui a des valeurs manquantes
    est stockée en décimaux par pandas (2012.0) ; on la ramène à des entiers (2012)."""
    if serie.dtype.kind == "f":
        x = serie.dropna()
        if len(x) and bool((x == x.round()).all()) and bool((x.abs() < 1e15).all()):
            vals = [v if v != v else int(v) for v in serie.tolist()]
            return serie.__class__(vals, index=serie.index, name=serie.name, dtype=object)
    return serie


def _exemples(serie):
    vus = []
    for v in affichable(serie).dropna().head(200):
        t = str(v)[:30]
        if t not in vus:
            vus.append(t)
        if len(vus) == 3:
            break
    return vus


def _jour_avant():
    """Dates ambiguës lues jour/mois/année (usage français) ou mois/jour/année selon les
    paramètres (`lire_dates` lit à part celles qui commencent par l'année)."""
    return CHOIX["lecture_dates"][lire_config()["lecture_dates"]]


def lire_dates(serie, jour_avant):
    """Lit des dates écrites de façons mélangées : chaque valeur qui commence par l'année
    (2024-03-05) est lue année-mois-jour, les autres selon `jour_avant` (jour/mois/année ou
    mois/jour/année). Une valeur illisible devient vide."""
    pd = _pandas()
    textes = serie.astype("string").str.strip()
    iso = textes.str.match(r"^\d{4}")
    resultat = pd.Series(pd.NaT, index=serie.index, dtype="datetime64[ns]")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for masque, jour in ((iso.fillna(False), False), (~iso.fillna(True), jour_avant)):
            if masque.any():
                resultat[masque] = pd.to_datetime(textes[masque], errors="coerce",
                                                  dayfirst=jour, format="mixed")
    return resultat


def _quanti(nombres):
    """Discrète si toutes les valeurs sont entières (comptage), sinon continue."""
    entiers = bool(len(nombres)) and bool(((nombres % 1) == 0).all())
    return "quantitative discrète" if entiers else "quantitative continue"


def texte_vers_nombre(texte):
    """« 1 200 » → 1200 ; « 1.234,5 » → 1234,5 ; « 1,234,567 » → 1234567 ; « 12,5 » → 12,5.
    Hypothèse (S5) : un seul séparateur suivi de 3 chiffres (« 1,200 ») est lu comme décimal."""
    if not isinstance(texte, str):
        return float("nan")
    t = re.sub(r"\s", "", texte)
    if "," in t and "." in t:
        decimal = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if decimal == "," else ",", "").replace(decimal, ".")
    elif t.count(",") > 1:
        t = t.replace(",", "")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    else:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return float("nan")


def unite_dominante(valeurs):
    """Pour des textes comme « 10m » ou « 5,5 m » : (part de valeurs de la forme nombre + unité,
    unité la plus fréquente). Part 0 s'il n'y a pas d'unité ou si elle varie trop."""
    lus = valeurs.dropna().astype(str).str.extract(RE_UNITE)
    avec = lus[lus[1].notna()]
    if lus.empty:
        return 0.0, ""
    if avec.empty:      # pas d'unité : des milliers séparés (« 1 200 ») se convertissent aussi
        nb_milliers = lus[0].dropna().map(lambda t: bool(RE_MILLIERS.match(t))).sum()
        return (float(lus[0].notna().mean()), "") if nb_milliers else (0.0, "")
    unite = avec[1].str.strip().value_counts()
    if unite.iloc[0] < 0.8 * len(avec):
        return 0.0, ""
    return float(len(avec) / len(lus)), str(unite.index[0])


def _pct_uniques(part):
    """Pourcentage à afficher : jamais « 100 » quand certaines valeurs se répètent."""
    if part < 0.99:
        return str(round(100 * part))
    return f"{int(1000 * part) / 10:.1f}".replace(".", ",")


NOMS_COORD = ("lat", "latitude", "latitudes", "lat_deg", "lon", "lng", "long", "longitude",
              "longitudes", "lon_deg")


def _type(serie, nom, pd):
    """Renvoie (type, pourquoi, indice). L'indice signale une colonne à vérifier."""
    nn = int(serie.notna().sum())
    if nn == 0:
        return "qualitative nominale", "Aucune valeur", \
            "Variable entièrement vide : elle sera inutilisable."
    uniques = int(serie.nunique())
    if pd.api.types.is_bool_dtype(serie):
        return "qualitative nominale", "Vrai ou faux", ""
    if pd.api.types.is_datetime64_any_dtype(serie):
        return "date", "Dates reconnues", ""
    # un identifiant a une valeur différente et renseignée sur chaque ligne : sinon, ce n'est pas
    # un identifiant, même si le nom l'évoque
    par_nom = bool(RE_ID.search(nom)) and uniques == nn == len(serie)
    if pd.api.types.is_numeric_dtype(serie):
        if par_nom:
            return "identifiant", "Le nom évoque un identifiant", ""
        indice = ""
        if pd.api.types.is_integer_dtype(serie) and uniques == nn and nn >= 50:
            indice = "Toutes les valeurs sont différentes : est-ce un identifiant ?"
        if uniques == 2:
            return "qualitative nominale", "Deux valeurs : variable binaire", ""
        if uniques == 1 and nn >= 20:
            indice = "Une seule valeur différente : cette variable ne sert à rien."
        if _cle(nom).replace(" ", "_") in NOMS_COORD and serie.dropna().abs().max() <= 180:
            return "coordonnée", "Le nom et les valeurs évoquent une coordonnée", ""
        return _quanti(serie.dropna()), "Nombres", indice
    valeurs = serie.dropna().astype(str).str.strip()
    echant = valeurs if len(valeurs) <= 2000 else valeurs.sample(2000, random_state=0)
    if par_nom:
        return "identifiant", "Le nom évoque un identifiant", ""
    if echant.map(lambda v: bool(RE_DATE.match(v))).mean() >= 0.9:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            lues = lire_dates(echant, _jour_avant())
        if lues.notna().mean() >= 0.9:
            avec_heure = bool((lues.dropna() != lues.dropna().dt.normalize()).any())
            return "date", "Dates et heures reconnues" if avec_heure else "Dates reconnues", ""
    nombres = valeurs.str.replace(r"\s", "", regex=True).str.replace(",", ".", regex=False)
    lus = pd.to_numeric(nombres, errors="coerce")
    part = float(lus.notna().mean())
    if part == 1.0:
        return _quanti(lus.dropna()), "Nombres écrits avec une virgule", \
            ("Ces valeurs sont des nombres écrits avec une virgule : choisis la virgule "
             "décimale dans « Lecture du fichier ».")
    part_unite, unite = unite_dominante(echant)
    if part_unite >= 0.8:
        quoi = f"suivis d'une unité (« {unite} »)" if unite else "avec un séparateur de milliers"
        return ("qualitative nominale" if uniques <= 50 else "texte"), \
            "Nombres suivis d'une unité" if unite else "Nombres avec séparateur de milliers", \
            (f"Ces valeurs sont des nombres {quoi} : convertis-les en "
             "nombres dans la Vérification, onglet « Convertir en nombre ».")
    if uniques == nn and nn >= 20 and valeurs.str.len().max() <= 40 \
            and (~valeurs.str.contains(" ")).mean() >= 0.95:
        return "identifiant", "Chaque valeur est unique", \
            "Identifiant ou texte ? Corrige-le si besoin."
    indice = ""
    if 0.5 <= part < 1.0:
        faux = valeurs[lus.isna()].unique()[:3]
        indice = "Variable mixte : mélange de nombres et de texte (par exemple " \
                 + ", ".join(f"« {v[:20]} »" for v in faux) + ")."
    if uniques <= max(20, 0.05 * nn) or uniques <= 50:
        if not indice:
            indice = _ecritures_proches(valeurs.unique())
        ordre = ordre_reconnu(valeurs.unique())
        if ordre and not indice:
            indice = (f"Ces modalités semblent ordonnées ({' < '.join(ordre)}) : si c'est le "
                      "cas, choisis « qualitative ordinale ».")
        return "qualitative nominale", f"{uniques} valeur(s) différente(s)", indice
    if valeurs.str.len().mean() > 30:
        return "texte", "Phrases ou textes longs", indice
    part_uniques = uniques / nn
    if part_uniques == 1:
        if nn == len(serie):
            return "identifiant", "Chaque valeur est unique, sans valeur manquante", \
                "Toutes les valeurs sont différentes : identifiant ou texte ?"
        return "texte", "Chaque valeur est unique", indice or "Identifiant ou texte ?"
    if part_uniques > SEUIL_TEXTE:
        return "texte", f"{_pct_uniques(part_uniques)} % de valeurs différentes", indice
    if part_uniques > SEUIL_CATEGORIE:
        return "texte", f"{_pct_uniques(part_uniques)} % de valeurs différentes", \
            indice or "Texte ou catégorie ?"
    return "qualitative nominale", f"{uniques} valeurs différentes", \
        indice or "Beaucoup de modalités : catégorie ou texte ?"




def types_refuses(c, lignes, convertie=False):
    """{type: raison} des types que DST ne propose pas pour la colonne `c` (décrite par
    `decrire`), parce qu'ils n'auraient pas de sens. Le réglage « Forcer les types » les
    autorise."""
    refus = {}
    if not convertie and c.get("nombres", 1.0) < (lim('seuil_nombres_pct') / 100):
        part = round(100 * c["nombres"])
        raison = (f"Cette variable contient surtout du texte (seulement {part} % de valeurs "
                  "qui sont des nombres).")
        refus.update({"quantitative continue": raison, "quantitative discrète": raison,
                      "coordonnée": raison})
    if c.get("dec_brut", 0) > 0:
        refus["quantitative discrète"] = (
            f"Cette variable contient des décimales (jusqu'à {c['dec_brut']}) : ce ne sont pas des "
            "entiers, donc pas une variable discrète.")
    if c["na"] or c["uniques"] != lignes:
        refus["identifiant"] = ("Un identifiant a une valeur différente et renseignée sur chaque "
                                f"ligne : ici {c['uniques']} valeurs différentes pour {lignes} "
                                "lignes" + (" et des valeurs manquantes." if c["na"] else "."))
    if c["uniques"] > lim('max_modalites'):
        refus["qualitative ordinale"] = (f"{c['uniques']} valeurs différentes : trop pour une "
                                         f"échelle ordonnée (maximum {lim('max_modalites')}).")
    if c.get("nombres", 0) >= 1.0 and c["uniques"] > lim('max_categories_num'):
        refus["qualitative nominale"] = (f"Une mesure à {c['uniques']} valeurs différentes ne forme"
                                         " pas des catégories.")
        refus["qualitative ordinale"] = refus["qualitative nominale"]
    return refus


DEBUT_PROCHES = "Certaines modalités ne diffèrent que par"


def _ecritures_proches(modalites):
    """Phrase d'alerte quand des modalités ne diffèrent que par la casse, les accents ou les
    espaces (Carnivore / CARNIVORE), sinon une chaîne vide."""
    groupes = {}
    for m in modalites:
        groupes.setdefault(_cle(m), []).append(str(m))
    for ecritures in groupes.values():
        if len(ecritures) > 1:
            exemple = " / ".join(f"« {e[:20]} »" for e in ecritures[:3])
            return (f"{DEBUT_PROCHES} la casse, les accents ou les espaces ({exemple}) : "
                    "regroupe-les pour ne pas compter plusieurs fois la même catégorie.")
    return ""


# Où régler chaque soupçon : (début de la phrase d'alerte, page, onglet, libellé du lien)
LIENS_INDICES = [("Ces valeurs sont des nombres suivis", "verification.html#nombre",
                  "Convertir en nombre"),
                 ("Ces valeurs sont des nombres avec", "verification.html#nombre",
                  "Convertir en nombre"),
                 ("Variable mixte", "verification.html#nombre", "Convertir en nombre"),
                 (DEBUT_PROCHES, "verification.html#rempl", "Remplacer des valeurs"),
                 ("Variable entièrement vide", "verification.html#supp",
                  "Supprimer des variables"),
                 ("Une seule valeur différente", "verification.html#supp",
                  "Supprimer des variables")]


def lien_indice(indice):
    """(adresse, libellé) de la page de la Vérification qui règle ce soupçon, sinon None."""
    for debut, page, libelle in LIENS_INDICES:
        if indice.startswith(debut):
            return {"page": page, "libelle": libelle}
    return None


def part_nombres(serie, pd):
    """Part des valeurs renseignées qui se lisent comme un nombre (1 pour une colonne numérique)."""
    if pd.api.types.is_numeric_dtype(serie):
        return 1.0
    valeurs = serie.dropna().astype(str)
    if valeurs.empty:
        return 0.0
    texte = valeurs.str.replace(r"\s", "", regex=True).str.replace(",", ".", regex=False)
    return float(pd.to_numeric(texte, errors="coerce").notna().mean())


def _decimales_brutes(s, pd):
    """Plus grand nombre de décimales écrites dans le fichier pour cette colonne (0 si elle ne
    contient pas de nombres à virgule)."""
    textes = s.dropna().astype(str).head(5000).str.strip()
    n = textes.str.extract(r"^-?[\d\s]*[.,](\d+)$")[0].str.len().max()
    return 0 if n != n else int(n)


def decrire(df, lignes_total, partiel):
    pd = _pandas()
    n = len(df)
    colonnes = []
    for nom in df.columns:
        s = df[nom]
        type_auto, pourquoi, indice = _type(s, nom, pd)
        na = int(s.isna().sum())
        colonnes.append({"orig": nom, "type_auto": type_auto, "pourquoi": pourquoi,
                         "indice": indice, "numerique": type_auto.startswith("quantitative")
                         or type_auto == "coordonnée",
                         "na": na, "na_pct": round(100 * na / n, 1) if n else 0.0,
                         "nombres": round(part_nombres(s, pd), 4),
                         "dec_brut": _decimales_brutes(s, pd),
                         "uniques": int(s.nunique()), "exemples": _exemples(s)})
    tete = df.head(20).apply(affichable).astype(object)
    tete = tete.where(tete.notna(), None)
    lignes = [[None if v is None else str(v)[:60] for v in ligne] for ligne in tete.values.tolist()]
    return {"lignes": n, "lignes_total": lignes_total, "partiel": partiel, "colonnes": colonnes,
            "apercu": {"colonnes": list(df.columns), "lignes": lignes},
            "manquants": {"cellules": int(df.isna().sum().sum()),
                          "lignes": int(df.isna().any(axis=1).sum()), "valeurs": MANQUANTS}}



# ------------------------------------------------- ordre des modalités (T37)
REFERENCES = [   # ordres usuels, écrits sans accents ni majuscules
    "lundi mardi mercredi jeudi vendredi samedi dimanche".split(),
    "lun mar mer jeu ven sam dim".split(),
    "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split(),
    "jan fev mar avr mai juin juil aout sep oct nov dec".split(),
    "tres faible;faible;moyen;moyenne;eleve;elevee;tres eleve;tres elevee".split(";"),
    "nul;faible;moyen;fort;tres fort".split(";"),
    "bas;moyen;haut".split(";"),
    "petit;moyen;grand;tres grand;geant".split(";"),
    "xs;s;m;l;xl;xxl".split(";"),
    "jamais;rarement;parfois;souvent;toujours".split(";"),
    "pas du tout d'accord;plutot pas d'accord;plutot d'accord;tout a fait d'accord".split(";"),
    "tres mauvais;mauvais;moyen;bon;tres bon;excellent".split(";"),
    "insuffisant;passable;assez bien;bien;tres bien;excellent".split(";"),
    "non;oui".split(";")]


def _cle(texte):
    import unicodedata
    t = unicodedata.normalize("NFD", str(texte).strip().lower())
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")


def _naturel(texte):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", _cle(texte))]


def ordre_reconnu(valeurs):
    """L'ordre usuel de ces modalités si une liste connue (petit < moyen < grand…) les contient
    toutes ; sinon None. Sert à suggérer « qualitative ordinale » à l'import."""
    cles = {_cle(v) for v in valeurs}
    if not 2 <= len(cles) <= 12:
        return None
    for ref in REFERENCES:
        if len(ref) > 2 and cles <= set(ref):    # oui / non reste nominal (binaire, T42)
            return sorted(valeurs, key=lambda v: ref.index(_cle(v)))
    return None


def proposer_ordre(valeurs):
    """Ordre proposé pour des modalités : une liste usuelle qui les couvre presque toutes,
    sinon l'ordre « naturel » (les nombres comptent comme des nombres : 2 avant 10)."""
    meilleur, couverts = None, 0
    for ref in REFERENCES:
        rang = {m: i for i, m in enumerate(ref)}
        n = sum(1 for v in valeurs if _cle(v) in rang)
        if n > couverts:
            meilleur, couverts = rang, n
    if meilleur and couverts >= max(2, 0.6 * len(valeurs)):
        return sorted(valeurs, key=lambda v: (_cle(v) not in meilleur,
                                              meilleur.get(_cle(v), 0), _naturel(v)))
    return sorted(valeurs, key=_naturel)
