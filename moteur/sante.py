"""« Bilan de santé » du projet : ce qui mérite un coup d'œil, par page du menu.

Un point est signalé quand une page a quelque chose à régler : un type de colonne douteux à
l'Import, un modèle à réentraîner (données ou découpage modifiés), un modèle cassé (une variable
qu'il utilisait n'existe plus), un résultat de régression ou de clustering périmé.
Rien n'est signalé tant qu'aucun jeu de données n'est importé."""
import carte
import donnees
import groupes
import modeles
import reglages as prefs
import regression

CLASSIFICATIONS = ("logreg", "mlp", "cart", "rf", "boost", "nb", "knn", "svm")
PAGES_REGRESSION = {"lineaire": "lineaire", "ridge": "ridge", "lasso": "lasso", "mlp": "mlpreg"}


def _manquantes(variables, cible, noms):
    return [v for v in [*variables, cible] if v and v not in noms]


def _indisponibles(etat):
    """Les pages du menu qui ne peuvent rien faire avec ce jeu de données : [{"id", "texte"}]."""
    if not prefs.lire_config()["masquer_inutiles"]:
        return []
    cols = [c for c in etat["colonnes"] if not c["supprimee"]]
    fam = [(c, donnees.famille(c)) for c in cols]
    # les coordonnées sont des nombres, mais seule la Carte les analyse
    nums = [c for c, f in fam if f == "numérique" and c["type"] != "coordonnée"]
    cats = [c for c, f in fam if f == "catégorielle"]
    dates = [c for c, f in fam if f == "date"]
    textes = [c for c, f in fam if f == "texte"]
    utiles = len(nums) + len(cats) + len(dates)
    # mêmes règles que les pages de modèles (regression.colonnes, modeles.colonnes)
    classes = [c for c in cats + nums if 2 <= c.get("uniques", 0) <= 50
               and (donnees.famille(c) == "catégorielle" or c.get("uniques", 0) <= 20)]
    cibles_reg = [c for c in nums if c.get("uniques", 0) >= 10]
    manque = {
        "univarie": (not utiles, "Il n'y a aucune variable à décrire."),
        "bivarie": (len(nums) + len(cats) < 2, "Il faut au moins 2 variables quantitatives ou "
                                                "qualitatives."),
        "multiples": (len(nums) + len(cats) < 3, "Il faut au moins 3 variables quantitatives ou "
                                                  "qualitatives."),
        "acp": (len(nums) < 2, "Il faut au moins 2 variables quantitatives."),
        "corr": (len(nums) < 2, "Il faut au moins 2 variables quantitatives."),
        "afcm": (len(cats) < 2, "Il faut au moins 2 variables qualitatives."),
        "serie": (not (dates and nums), "Il faut une variable de dates et une variable "
                                        "quantitative."),
        "carte": (not carte.possible(), "Il faut deux variables de nombres : une latitude "
                                        "(entre −90 et 90) et une longitude (entre −180 et 180)."),
        "texte": (not textes, "Il faut une variable de texte (des phrases, des avis…)."),
        "kmeans": (len(nums) < 2, "Il faut au moins 2 variables quantitatives."),
        "cah": (len(nums) < 2, "Il faut au moins 2 variables quantitatives."),
        "archi": (not (classes and utiles > 1), "Il faut une variable qualitative à prédire "
                                                 "(2 à 50 modalités) et une autre variable."),
        "decoupage": (not utiles, "Il n'y a aucune variable utilisable.")}
    for k in PAGES_REGRESSION.values():
        manque[k] = (not (cibles_reg and utiles > 1),
                     "Il faut une variable quantitative à prédire (au moins 10 valeurs "
                     "différentes) et au moins une autre variable.")
    for k in CLASSIFICATIONS:
        manque[k] = (not (classes and utiles > 1), "Il faut une variable qualitative à prédire "
                                                   "(2 à 50 modalités) et une autre variable.")
    return [{"id": k, "texte": f"Page inutilisable avec ce jeu de données : {t}"}
            for k, (hors, t) in manque.items() if hors]


def bilan():
    """{"vide": bool, "points": [{"id", "bloc", "texte"}]} ; id = identifiant d'entrée du menu."""
    etat = donnees.etat()
    if etat["vide"]:
        return {"vide": True, "points": [], "indisponibles": []}
    noms = {c["nom"] for c in etat["colonnes"] if not c["supprimee"]}
    points = []
    if not noms:
        points.append({"id": "verification", "bloc": "donnees",
                       "texte": "Le jeu modifié n'a plus aucune variable : annule une suppression "
                                "dans la Vérification."})
    if etat["a_verifier"]:
        n = etat["a_verifier"]
        points.append({"id": "import", "bloc": "donnees",
                       "texte": f"{n} variable{'s' if n > 1 else ''} au type à vérifier."})
    for m in modeles.etat_modeles():
        if m["statut"] == "jamais":
            continue
        if m["statut"] == "obsolete":
            points.append({"id": m["kind"], "bloc": "analyse",
                           "texte": f"« {m['nom']} » est à réentraîner (données, variables ou "
                                    "découpage modifiés)."})
        elif m["problemes"]:
            points.append({"id": m["kind"], "bloc": "analyse",
                           "texte": f"« {m['nom']} » est cassé : {m['problemes'][0]}"})
    for r in regression.resumes():
        if "cible" not in r:
            continue
        absentes = _manquantes(r["variables"], r["cible"], noms)
        if absentes:
            texte = f"{r['nom']} : « {absentes[0]} » n'existe plus dans le jeu de données."
        elif not r["a_jour"]:
            texte = f"{r['nom']} : résultat périmé, à relancer."
        else:
            continue
        points.append({"id": PAGES_REGRESSION[r["kind"]], "bloc": "analyse", "texte": texte})
    for g in groupes.resumes():
        if "variables" not in g:
            continue
        absentes = _manquantes(g["variables"], None, noms)
        if absentes:
            texte = f"{g['nom']} : « {absentes[0]} » n'existe plus dans le jeu de données."
        elif not g["a_jour"]:
            texte = f"{g['nom']} : résultat périmé, à relancer."
        else:
            continue
        points.append({"id": g["kind"], "bloc": "analyse", "texte": texte})
    return {"vide": False, "points": points, "indisponibles": _indisponibles(etat)}


_PREP = {}


def preparation():
    """La jauge unique « prêt à analyser » (Accueil, Import, Vérification, mode GIGO).
    `bloquants` : ce qui empêche d'analyser en mode GIGO (types non confirmés, lignes en double).
    `conseils` : ce qui mérite un coup d'œil sans bloquer (valeurs manquantes, valeurs atypiques :
    rares ne veut pas dire fausses)."""
    etat = donnees.etat()
    if etat.get("vide"):
        return {"vide": True}
    cle = (donnees.signature(), etat.get("a_verifier", 0), str(donnees.lire_normaux()))
    if _PREP.get("cle") != cle:
        _PREP.update(cle=cle, val=_preparation(etat))
    return {**_PREP["val"], "gigo": bool(prefs.lire_config()["gigo"])}


def _preparation(etat):
    bloquants, conseils = [], []
    n = etat.get("a_verifier", 0)
    if n:
        bloquants.append({"texte": f"le type de {n} variable{'s' if n > 1 else ''} n'est pas "
                                   "confirmé", "code": "types", "page": "Import",
                          "href": "importer.html"})
    diag = donnees.diagnostic()
    doublons = diag["doublons"]["n"]
    normaux = diag["normaux"]
    if doublons > normaux["doublons"]:
        phrase = "il reste 1 ligne en double" if doublons == 1 \
            else f"il reste {doublons} lignes en double"
        bloquants.append({"texte": phrase, "code": "doublons", "page": "Vérification et nettoyage",
                          "href": "verification.html#doub"})
    atypiques = [a for a in diag["atypiques"] if a["nom"] not in normaux["atyp"]]
    if atypiques:
        # une valeur rare n'est pas une erreur (une latitude sud, un sauropode) : on le signale
        # sans bloquer, et le graphique de la variable est dans l'Univariée
        conseils.append({"texte": f"{len(atypiques)} variable(s) avec des valeurs "
                                  "atypiques, à regarder : rares ne veut pas dire fausses",
                         "page": "Vérification et nettoyage", "href": "verification.html#atyp"})
    na = sum(1 for c in diag["colonnes"] if c["na"] and c["nom"] not in normaux["na"])
    if na:
        conseils.append({"texte": f"{na} variable(s) avec des valeurs manquantes (chaque analyse "
                                  "ignore seulement les lignes incomplètes dans ses propres "
                                  "variables)", "page": "Vérification et nettoyage",
                         "href": "verification.html#na"})
    return {"vide": False, "pret": not bloquants, "bloquants": bloquants, "conseils": conseils,
            "jeu": {"lignes": diag["lignes"], "colonnes": len(diag["colonnes"])}}


def gigo(ignorer=()):
    """Garbage In, Garbage Out : message de blocage quand le mode GIGO est actif et que les données
    ne sont pas prêtes, sinon None (l'analyse peut se lancer). `ignorer` : codes de blocages sans
    effet sur l'analyse demandée (les doublons ne gênent pas une analyse de texte)."""
    if not prefs.lire_config()["gigo"]:
        return None
    prep = preparation()
    if prep.get("vide") or prep["pret"]:
        return None
    restes = [f"{b['texte']} ({b['page']})" for b in prep["bloquants"]
              if b["code"] not in ignorer]
    if not restes:
        return None
    lien = "tant qu'" if restes[0][:1].lower() in "aeiouhy" else "tant que "
    return (f"Mode GIGO activé : impossible de lancer l'analyse {lien}" + " ; ".join(restes)
            + ". Tu peux aussi retirer le mode GIGO dans les paramètres.")
