"""Génération du code R : chaque fonction renvoie un bloc {titre, section, code}.

Le code reproduit ce que DST a fait, avec des fonctions R courantes et des commentaires en
français. Il n'est jamais exécuté par DST : voir DECISIONS.md dans le dépôt GitHub (H26 et
suivantes) pour ce qui peut différer des résultats affichés dans l'application.
"""
import re
import textwrap

import donnees
import lecture
import reglages as prefs

BARRE = "#" * 32


def rs(texte):
    """Texte littéral R (guillemets et antislashs protégés)."""
    t = str(texte).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{t}"'


def rv(valeurs, largeur=70):
    """Vecteur R de textes ou de nombres, coupé en lignes de `largeur` caractères au plus."""
    items = [rs(v) if isinstance(v, str) else repr(v) for v in valeurs]
    lignes, courante = [], ""
    for it in items:
        if courante and len(courante) + len(it) + 2 > largeur:
            lignes.append(courante)
            courante = ""
        courante += (", " if courante else "") + it
    lignes.append(courante)
    return "c(" + ",\n  ".join(lignes) + ")"


def col(nom):
    return f"df[[{rs(nom)}]]"


def banniere(titre):
    """Bandeau de section : les trois lignes ont toujours exactement la même largeur."""
    largeur = max(len(BARRE), len(titre) + 14)
    milieu = f" {titre} ".center(largeur - 10)
    return f"{'#' * largeur}\n#####{milieu}#####\n{'#' * largeur}"


def aide(titre, legere="", complete=""):
    """Commentaires d'un bloc, en trois niveaux (#@T titre, #@L description légère, #@C explication
    complète) : `niveau` n'en garde que ceux que l'utilisateur a choisis dans les Paramètres."""
    sortie = [f"#@T {titre}"]
    for marque, texte in (("#@L", legere), ("#@C", complete)):
        for para in texte.strip().split("\n"):
            ligne = textwrap.wrap(para, 92) if para.strip() else [""]
            sortie += [f"{marque} {m}".rstrip() for m in ligne]
    return "\n".join(sortie)


def niveau(code, nv=None):
    """Applique le réglage « description du code R » (aucune, titre, légère, complète) :
    les marqueurs deviennent des commentaires, et les commentaires ordinaires du code
    (une courte phrase chacun) sont gardés à partir du niveau « légère ». Les bandeaux de
    section (##...) restent toujours."""
    if nv is None:
        nv = prefs.CHOIX["description_r"][prefs.lire_config()["description_r"]]
    sortie = []
    for ligne in code.split("\n"):
        reste = ligne.lstrip()
        marque = reste[:3]
        if marque in ("#@T", "#@L", "#@C"):
            seuil = {"#@T": 1, "#@L": 2, "#@C": 3}[marque]
            if nv >= seuil:
                texte = reste[4:] if len(reste) > 3 else ""
                sortie.append((ligne[:len(ligne) - len(reste)] + "# " + texte).rstrip())
        elif reste.startswith("#") and not reste.startswith("##") and nv < 2:
            continue
        else:
            sortie.append(ligne)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(sortie)).strip("\n")


def sous_titre(titre):
    return f"########### {titre} ###########"


def paquets(*noms):
    """Appel de la fonction `dst_paquets` (définie en tête du code) : installe puis charge."""
    return "dst_paquets(" + ", ".join(rs(n) for n in noms) + ")"


UTILITAIRES = '''# Pour exécuter ce code, le plus simple est RStudio (gratuit) :
#   https://posit.co/download/rstudio-desktop/
# Sans RStudio, R en invite de commande (Rscript) marche aussi, mais il faut d'abord choisir
# un miroir de téléchargement des paquets, une fois, en ajoutant en tête :
#   options(repos = c(CRAN = "https://cloud.r-project.org"))
# Pour garder la trace des versions de R et des paquets utilisés : sessionInfo()
# Fonctions utilitaires de DST (code produit par Data Science Toolbox, version V1)
dst_paquets <- function(...) {   # installe les paquets manquants, puis les charge
  for (p in c(...)) {
    if (!requireNamespace(p, quietly = TRUE)) install.packages(p)
    library(p, character.only = TRUE)
  }
}'''

DECOUPE_R = '''
# Le découpage exact de DST : les numéros de ligne de `d` viennent de l'entraînement fait dans DST
# (le tirage de R serait différent, donc les chiffres aussi). `d` doit être le tableau complet.
decoupe_dst <- function(d, test, val = integer(0)) {
  hors <- c(test, val)
  list(train = d[-hors, , drop = FALSE], val = d[val, , drop = FALSE],
       test = d[test, , drop = FALSE])
}'''


def plages_r(nombres):
    """[1, 2, 3, 7, 9, 10] -> « c(1:3, 7, 9:10) » : une liste de numéros de ligne lisible."""
    morceaux, debut, prec = [], None, None
    for n in sorted(nombres) + [None]:
        if debut is not None and (n is None or n != prec + 1):
            morceaux.append(str(debut) if debut == prec else f"{debut}:{prec}")
            debut = None
        if n is not None and debut is None:
            debut = n
        prec = n
    return "c(" + ", ".join(morceaux) + ")"


def lignes_decoupage(split):
    """Appel R `decoupe_dst(...)` pour les numéros de ligne enregistrés par DST."""
    val = f", val = {plages_r(split['val'])}" if split.get("val") else ""
    return f"parts <- decoupe_dst(d, test = {plages_r(split['test'])}{val})"


# ------------------------------------------------------------------ import et nettoyage
FORMATS_LECTURE = [("%Y-%m-%d", r"^\d{4}-\d{1,2}-\d{1,2}"), ("%Y/%m/%d", r"^\d{4}/\d{1,2}/\d{1,2}"),
                   ("%d/%m/%Y", r"^\d{1,2}/\d{1,2}/\d{4}"), ("%d-%m-%Y", r"^\d{1,2}-\d{1,2}-\d{4}"),
                   ("%d.%m.%Y", r"^\d{1,2}\.\d{1,2}\.\d{4}")]
ENCODAGES_R = {"utf-8": "UTF-8", "utf-8-sig": "UTF-8-BOM", "cp1252": "windows-1252",
               "windows-1252": "windows-1252", "latin-1": "latin1", "iso-8859-1": "latin1"}


def _format_date(textes):
    """Format `strptime` (compris par R) qui lit ces dates, avec l'heure si elle est présente."""
    echant = [t for t in textes if isinstance(t, str)][:300]
    if not echant:
        return None
    gauche = FORMATS_LECTURE
    if not prefs.CHOIX["lecture_dates"][prefs.lire_config()["lecture_dates"]]:
        gauche = [("%m/%d/%Y", r"^\d{1,2}/\d{1,2}/\d{4}")] + FORMATS_LECTURE
    for fmt, motif in gauche:
        if sum(bool(re.match(motif, t.strip())) for t in echant) >= 0.9 * len(echant):
            heure = any(":" in t for t in echant)
            if heure:
                secondes = any(re.search(r":\d{2}:\d{2}", t) for t in echant)
                sep = "T" if any("T" in t for t in echant) else " "
                return fmt + sep + ("%H:%M:%S" if secondes else "%H:%M")
            return fmt
    return None


FONCTION_DATE = '''# Lit des dates écrites de plusieurs façons : chaque valeur essaie les formats
dst_date <- function(x, formats) {
  x <- trimws(as.character(x))
  r <- as.Date(rep(NA_character_, length(x)))
  for (f in formats) {
    k <- which(is.na(r) & !is.na(x))
    r[k] <- as.Date(x[k], format = f)
  }
  r
}'''


def _formats_presents(textes):
    """Formats de date (sans heure) vus dans les valeurs, dans l'ordre d'essai."""
    echant = [t.strip() for t in textes if isinstance(t, str)][:3000]
    gauche = FORMATS_LECTURE
    if not prefs.CHOIX["lecture_dates"][prefs.lire_config()["lecture_dates"]]:
        gauche = [("%m/%d/%Y", r"^\d{1,2}/\d{1,2}/\d{4}")] + FORMATS_LECTURE
    return [fmt for fmt, motif in gauche if any(re.match(motif, t) for t in echant)]


LECTEURS_R = {"spss": ("haven", "read_sav"), "stata": ("haven", "read_dta"),
              "parquet": ("arrow", "read_parquet")}


def _lecture(proj, noms_orig):
    """Lignes R qui lisent le fichier d'origine et rendent aux colonnes leur nom d'origine."""
    r = proj["reglages"]
    chemin = f"data/{proj['fichier']}"
    manquants = rv(lecture.MANQUANTS, 60).replace("\n  ", "\n    ")
    if proj["genre"] == "excel":
        feuille = r.get("feuille") or 1
        haut = int(r.get("ligne_entete") or 1) - 1
        lire = (f"df <- as.data.frame(readxl::read_excel({rs(chemin)}, sheet = "
                f"{rs(feuille) if isinstance(feuille, str) else feuille},\n"
                f"  col_names = {'TRUE' if r['entete'] else 'FALSE'}, na = {manquants}"
                f"{f', skip = {haut}' if haut else ''}))")
        pre = paquets("readxl")
    elif proj["genre"] in LECTEURS_R:
        paquet, fonction = LECTEURS_R[proj["genre"]]
        lire = (f"df <- as.data.frame({paquet}::{fonction}({rs(chemin)}))"
                if paquet == "arrow" else
                f"df <- as.data.frame(haven::as_factor(haven::{fonction}({rs(chemin)})))")
        pre = paquets(paquet)
    else:
        sep = "\\t" if r["sep"] == "\t" else r["sep"]
        enc = ENCODAGES_R.get(str(r["encodage"]).lower(), r["encodage"])
        lire = (f"df <- read.table({rs(chemin)}, header = {'TRUE' if r['entete'] else 'FALSE'}, "
                f"sep = {rs(sep)}, dec = {rs(r['decimal'])},\n  fileEncoding = {rs(enc)}, "
                f"na.strings = {manquants},\n  quote = \"\\\"\", comment.char = \"\", "
                "check.names = FALSE, stringsAsFactors = FALSE)")
        pre = ""
    totaux = ""
    if r.get("sans_total"):
        totaux = ("# Lignes « Total » du fichier, ignorées dans DST\n"
                  "df <- df[!apply(df, 1, function(l) any(grepl(\n"
                  "  \"^\\\\s*(sous[- ]?total|total(\\\\s+g[ée]n[ée]ral)?)\\\\s*:?\\\\s*$\", l, "
                  "ignore.case = TRUE))), ]")
    return "\n".join(x for x in [pre, lire, f"names(df) <- {rv(noms_orig)}", totaux] if x)


FONCTION_NOMBRE = '''# Lit « 1 200 € », « 12,5 kg », « 1.234,5 »… comme un nombre (règle de DST)
dst_nombre <- function(x) {
  x <- trimws(as.character(x))
  motif <- "^-?([0-9]{1,3}([ .,][0-9]{3})+([.,][0-9]+)?|[0-9]+([.,][0-9]+)?)"
  m <- regmatches(x, regexpr(motif, x))
  txt <- rep(NA_character_, length(x))
  txt[which(regexpr(motif, x) > 0)] <- m
  txt <- gsub("[[:space:]]", "", txt)
  both <- grepl(",", txt) & grepl("\\\\.", txt)
  txt[both] <- ifelse(
    regexpr(",[^,]*$", txt[both]) > regexpr("\\\\.[^.]*$", txt[both]),
    gsub(",", ".", gsub("\\\\.", "", txt[both])), gsub(",", "", txt[both]))
  multi <- !both & (lengths(regmatches(txt, gregexpr(",", txt))) > 1)
  txt[multi] <- gsub(",", "", txt[multi])
  multi <- !both & (lengths(regmatches(txt, gregexpr("\\\\.", txt))) > 1)
  txt[multi] <- gsub("\\\\.", "", txt[multi])
  as.numeric(gsub(",", ".", txt))
}'''


def _types_colonnes(proj, resume, source_brute):
    """Lignes R des types choisis (nombres, dates, ordre des modalités) et types finaux."""
    converties = {e["col"] for e in donnees._operations_actives() if e["op"] == "nombre"}
    nombres, ordinales, dates, finaux = [], [], [], []
    for c in resume["colonnes"]:
        corr = proj["colonnes"].get(c["orig"], {})
        nom = corr.get("nom") or c["orig"]
        type_ = prefs.canon(corr.get("type") or c["type_auto"])
        fam = prefs.famille({"type": type_, "numerique": c.get("numerique", False),
                               "ordre": corr.get("ordre")})
        if nom in converties:
            fam = "numérique"
        finaux.append((nom, type_, fam))
        if nom in converties:
            continue
        if corr.get("ordre") and fam == "numérique":
            ordinales.append(f"{col(nom)} <- match(trimws(as.character({col(nom)})),\n  "
                             f"{rv(corr['ordre'])})   # ordinale : rang des modalités (1, 2, 3…)")
        elif fam == "numérique":
            nombres.append(nom)
        elif fam == "date":
            fmt = _format_date(source_brute[c["orig"]].tolist() if c["orig"] in source_brute
                               else [])
            brutes = source_brute[c["orig"]].tolist() if c["orig"] in source_brute else []
            plusieurs = _formats_presents(brutes) if not (fmt and ":" in fmt) else []
            dates.append((nom, plusieurs if len(plusieurs) > 1 else fmt))
    lignes = ordinales
    if nombres:
        lignes.append(f"for (v in {rv(nombres)}) {{\n  if (!is.numeric(df[[v]])) df[[v]] <- "
                      "suppressWarnings(as.numeric(\n    gsub(\",\", \".\", "
                      "gsub(\"[[:space:]]\", \"\", df[[v]]))))\n}")
    for nom, fmt in dates:
        if isinstance(fmt, list):
            lignes.append(f"if (is.character({col(nom)})) {col(nom)} <- dst_date("
                          f"{col(nom)}, {rv(fmt)})   # dates écrites de plusieurs façons")
        elif fmt and ":" in fmt:
            lignes.append(f"if (is.character({col(nom)})) {col(nom)} <- as.POSIXct("
                          f"{col(nom)}, format = {rs(fmt)}, tz = \"UTC\")")
        elif fmt:
            lignes.append(f"if (is.character({col(nom)})) {col(nom)} <- as.Date("
                          f"{col(nom)}, format = {rs(fmt)})")
        else:
            lignes.append(f"{col(nom)} <- as.Date({col(nom)})   # vérifie le format des dates")
    avec_heure = {nom for nom, fmt in dates if isinstance(fmt, str) and ":" in fmt}
    return lignes, finaux, avec_heure


def _operation(e, ids):
    """Code R d'une opération de la Vérification (la même que dans DST)."""
    op, nom = e["op"], e.get("col")
    if op == "doublons":
        return ("# Lignes en double retirées (identifiants ignorés), on garde la première\n"
                f"utiles <- setdiff(names(df), c(\".ligne\", {', '.join(rs(i) for i in ids)}))\n"
                "df <- df[!duplicated(df[, utiles, drop = FALSE]), ]").replace(", )", ")")
    if op == "supprimer":
        return f"{col(nom)} <- NULL   # colonne supprimée"
    if op == "echelle":
        a, b = e["a"], e["b"]
        suite = f" + ({b:g})" if b else ""
        return (f"{col(nom)} <- {col(nom)} * ({a:g}){suite}"
                f"   # changement d'échelle : x × {a:g}" + (f" + {b:g}" if b else ""))
    if op == "fusionner":
        a, b = col(nom), col(e["avec"])
        if e.get("prime", "col") == "col":
            garde = (f"{a}[is.na({a})] <- {b}[is.na({a})]   "
                     f"# « {nom} » prime ; « {e['avec']} » la complète")
        else:
            garde = (f"{a}[!is.na({b})] <- {b}[!is.na({b})]   "
                     f"# « {e['avec']} » prime ; « {nom} » la complète")
        return f"# Fusion de « {e['avec']} » dans « {nom} »\n{garde}\n{b} <- NULL"
    if op == "centrer":
        return f"{col(nom)} <- {col(nom)} - mean({col(nom)}, na.rm = TRUE)   # variable centrée"
    if op == "standardiser":
        return (f"{col(nom)} <- as.numeric(scale({col(nom)}))   "
                "# centrée (moyenne 0) et réduite (écart-type 1)")
    if op == "nombre":
        return f"{col(nom)} <- dst_nombre({col(nom)})   # unité ou séparateurs de milliers retirés"
    if op == "remplacer":
        table = {a: b for a, b in e["table"].items() if a != b}
        cles = ", ".join(f"{rs(a)} = {rs(b)}" for a, b in table.items())
        return (f"# Valeurs remplacées dans « {nom} »\nrec <- c({cles})\n"
                f"v <- trimws(as.character({col(nom)}))   # DST ignore les espaces autour\n"
                f"{col(nom)} <- ifelse(is.na(v) | !(v %in% names(rec)), v, unname(rec[v]))")
    if op == "combler":
        m = e["methode"]
        x = col(nom)
        if m in ("mediane", "moyenne"):
            fn = "median" if m == "mediane" else "mean"
            return f"{x}[is.na({x})] <- {fn}({x}, na.rm = TRUE)   # {donnees.METHODES_COMBLAGE[m]}"
        if m == "frequente":
            return (f"{x}[is.na({x})] <- names(which.max(table({x})))   # valeur la plus fréquente")
        if m == "tirage":
            return (f"set.seed({e['graine']})   # tirage parmi les valeurs observées "
                    "(≠ tirage de DST)\n"
                    f"manque <- is.na({x})\n{x}[manque] <- sample({x}[!manque], sum(manque), "
                    "replace = TRUE)")
        val = e["valeur"]
        return f"{x}[is.na({x})] <- {val if isinstance(val, (int, float)) else rs(val)}"
    if op == "retirer_na":
        return f"df <- df[!is.na({col(nom)}), ]   # lignes sans valeur pour « {nom} » retirées"
    if op == "retirer_atypiques":
        valides = sorted({v for et in donnees.lire_operations()["etapes"]
                          if et["op"] == "valider" and et["col"] == nom for v in et["valeurs"]})
        return (f"# Lignes atypiques de « {nom} » retirées (règle 1,5 × écart interquartile)\n"
                f"x <- {col(nom)}\nq <- quantile(x, c(0.25, 0.75), na.rm = TRUE)\n"
                "b <- c(q[1] - 1.5 * diff(q), q[2] + 1.5 * diff(q))\n"
                f"valides <- {rv(valides) if valides else 'numeric(0)'}\n"
                "garde <- is.na(x) | (x >= b[1] & x <= b[2]) | round(x, 6) %in% valides\n"
                "df <- df[garde, ]")
    if op == "corriger":
        return (f"{col(nom)}[df[[\".ligne\"]] == {e['ligne']}] <- {e['valeur']}   "
                f"# ligne {e['ligne']} : {e['ancienne']} → {e['valeur']}")
    return f"# validé à la main : {len(e['valeurs'])} valeur(s) atypique(s) de « {nom} »"


def _finaux(finaux, retirees):
    """Types finaux : les variables qualitatives deviennent des facteurs."""
    nominales = [n for n, _t, fam in finaux if fam == "catégorielle" and n not in retirees]
    lignes = ["df[[\".ligne\"]] <- NULL"]
    if nominales:
        lignes.append(f"for (v in {rv(nominales)}) df[[v]] <- factor(df[[v]])")
    return lignes


def importer(mode_propre=False, decoupage=False):
    """Bloc d'import et de nettoyage : lecture du fichier, types, opérations de la Vérification.
    `decoupage` : un bloc utilise la fonction `decoupe_dst` (régression, classification)."""
    pd = prefs._pandas()
    proj = donnees._lire_json(prefs.DOSSIER / "projet.json")
    resume = donnees._lire_json(prefs.DOSSIER / "resume.json")
    if not proj or not resume:
        raise prefs.ErreurImport("Aucun jeu de données n'est chargé : commence par l'Import.")
    source = donnees._source()
    brut = lecture.lire(source, proj["genre"], proj["reglages"], nrows=2000).astype(object) \
        if source else pd.DataFrame()
    brut = brut.where(brut.notna(), None)
    noms_orig = [c["orig"] for c in resume["colonnes"]]
    renom = [(c["orig"], proj["colonnes"].get(c["orig"], {}).get("nom") or c["orig"])
             for c in resume["colonnes"]]
    lignes_types, finaux, avec_heure = _types_colonnes(proj, resume, brut)
    ops = donnees._operations_actives()
    ids = [n for n, t, _f in finaux if t == "identifiant"]
    retirees = {e["col"] for e in ops if e["op"] == "supprimer"} \
        | {e["avec"] for e in ops if e["op"] == "fusionner"}      # la colonne absorbée disparaît
    code = [UTILITAIRES]
    if decoupage:
        code += [DECOUPE_R]
    if any(e["op"] == "nombre" for e in ops):
        code += ["", FONCTION_NOMBRE]
    if any("dst_date(" in ligne for ligne in lignes_types):
        code += ["", FONCTION_DATE]
    code.append("")
    if mode_propre:
        code += _lecture_propre(finaux, retirees, avec_heure)
    else:
        code += ["# Ton fichier d'origine n'est jamais modifié : tout se passe dans `df`.",
                 _lecture(proj, noms_orig), "df[[\".ligne\"]] <- seq_len(nrow(df))   # n° de ligne"]
        code += [f"names(df)[names(df) == {rs(a)}] <- {rs(b)}" for a, b in renom if a != b]
        code += ["", "# Types des variables"] + lignes_types
        if ops:
            code += ["", "# Opérations de la Vérification, dans l'ordre"]
            for e in ops:
                code += [_operation(e, ids), ""]
        code += ["# Types finaux : les variables qualitatives deviennent des facteurs"]
        code += _finaux(finaux, retirees)
    ordinales = {nom: ordre for nom, ordre in donnees._ordres_export().items()
                 if nom not in retirees}
    if ordinales:
        liste = ",\n  ".join(f"{rs(n)} = {rv(o)}" for n, o in ordinales.items())
        code += ["", "# Modalités des variables ordinales : le rang est stocké dans df ;",
                 "# on garde ici, une seule fois, de quoi le retraduire (tableaux, graphiques).",
                 f"niveaux <- list({liste})",
                 "ordinale <- function(v) factor(df[[v]], levels = seq_along(niveaux[[v]]),",
                 "                               labels = niveaux[[v]])"]
    code += ["", "cat(nrow(df), \"lignes,\", ncol(df), \"colonnes\\n\")", "str(df)"]
    return {"titre": "Import et nettoyage", "section": "IMPORT ET NETTOYAGE",
            "code": "\n".join(code), "type": "import"}


def _lecture_propre(finaux, retirees, avec_heure):
    """Lecture du CSV de données propres produit par DST, puis retour aux bons types."""
    cfg = prefs.lire_config()
    sep = prefs.SEPARATEURS[cfg["separateur"]].replace("\t", "\\t")
    code = ["# Les données ont déjà été nettoyées dans DST (jeu modifié, voir Vérification).",
            f"df <- read.table(\"data/donnees_propres.csv\", header = TRUE, sep = {rs(sep)},\n"
            f"  dec = {rs(cfg['decimale'])}, fileEncoding = \"UTF-8-BOM\", na.strings = \"\",\n"
            "  quote = \"\\\"\", check.names = FALSE, stringsAsFactors = FALSE)"]
    vivantes = [(n, f) for n, _t, f in finaux if n not in retirees]
    nominales = [n for n, f in vivantes if f == "catégorielle"]
    if nominales:
        code.append(f"for (v in {rv(nominales)}) df[[v]] <- factor(df[[v]])")
    fmt_date = prefs.FORMATS_DATE[cfg["format_date"]]
    heure, avant = prefs.FORMATS_HEURE[cfg["format_heure"]]
    fmt_heure = f"{heure} {fmt_date}" if avant else f"{fmt_date} {heure}"
    for nom, fam in vivantes:
        if fam == "date" and nom in avec_heure:
            code.append(f"{col(nom)} <- as.POSIXct({col(nom)}, format = {rs(fmt_heure)},"
                        " tz = \"UTC\")")
        elif fam == "date":
            code.append(f"{col(nom)} <- as.Date({col(nom)}, format = {rs(fmt_date)})")
    for nom, ordre in donnees._ordres_export().items():
        if nom not in retirees:
            code.append(f"{col(nom)} <- match({col(nom)},\n  {rv(ordre)})   # ordinale : rang")
    return code
