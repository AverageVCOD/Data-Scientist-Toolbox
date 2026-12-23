"""Réglages communs : types de colonnes, préférences (config.json) et découpage
entraînement / validation / test. Rien ici ne lit de fichier de données."""
import importlib.util
import json
import time
from pathlib import Path


ESPACE = Path(__file__).resolve().parent.parent / "espace"
DOSSIER = ESPACE / "projet"
CONFIG = ESPACE / "config.json"
EXTENSIONS = {".csv": "csv", ".txt": "csv", ".tsv": "csv", ".xlsx": "excel",
              ".sav": "spss", ".dta": "stata", ".parquet": "parquet"}
TYPES = ["quantitative continue", "quantitative discrète", "qualitative nominale",
         "qualitative ordinale", "date", "coordonnée", "texte", "identifiant"]
DEFINITIONS = {
    "quantitative continue": "Une mesure qui peut prendre n'importe quelle valeur dans un "
                             "intervalle : taille, prix, température.",
    "quantitative discrète": "Un comptage, avec des valeurs entières : nombre d'enfants, de "
                             "visites, de pièces.",
    "qualitative nominale": "Des catégories sans ordre : couleur, ville, oui/non.",
    "qualitative ordinale": "Des catégories qui ont un ordre : faible / moyen / élevé, ou une "
                            "note de 1 à 5.",
    "date": "Un jour, une heure ou une date.",
    "coordonnée": "Une latitude ou une longitude : elle sert à la Carte, pas aux statistiques.",
    "texte": "Du texte libre (phrases, commentaires). Pas encore utilisé par les modèles.",
    "identifiant": "Un code propre à chaque ligne (numéro de client). Les modèles l'ignorent."}
# Familles de traitement utilisées par les modèles (le type choisi décide du prétraitement)
FAMILLES = {"quantitative continue": "numérique", "quantitative discrète": "numérique",
            "qualitative nominale": "catégorielle", "qualitative ordinale": "catégorielle",
            "date": "date", "coordonnée": "numérique", "texte": "texte",
            "identifiant": "identifiant"}
ANCIENS = {"numérique": "quantitative continue", "catégorielle": "qualitative nominale"}


def canon(type_):
    """Nom actuel d'un type (les projets créés avant cette version utilisaient d'autres noms)."""
    return ANCIENS.get(type_, type_)


def famille(colonne):
    """Famille de traitement d'une colonne décrite par `etat()` : numérique, catégorielle…
    Une ordinale déjà numérique (note de 1 à 5), ou dont l'utilisateur a donné l'ordre des
    modalités (lundi, mardi…), devient numérique (rang 1, 2, 3…) pour garder son ordre."""
    t = canon(colonne["type"])
    if t == "qualitative ordinale" and (colonne.get("numerique") or colonne.get("ordre")):
        return "numérique"
    return FAMILLES[t]


class ErreurImport(Exception):
    """Erreur d'import dont le message est destiné à l'utilisateur."""


def _pandas():
    try:
        try:
            import pandas as pd
        except ImportError:
            # chargement simultané par le préchauffage : on laisse l'autre finir, puis on réessaie
            time.sleep(2)
            importlib.invalidate_caches()
            import pandas as pd
    except ImportError as e:
        if importlib.util.find_spec("pandas") is None:
            raise ErreurImport("Il manque l'outil pandas. Sur l'Accueil, clique sur « Installer "
                               "l'essentiel » (ou « Tout installer » dans « Mon ordinateur »).")
        raise ErreurImport("L'outil pandas est installé mais ne se charge pas (" + str(e)[:200]
                           + "). Si tu viens de l'installer, de le désinstaller ou de le "
                           "réinstaller, "
                           "ferme et relance DST : un outil changé pendant que DST tourne n'est vu "
                           "qu'au redémarrage. Si ça persiste, une autre bibliothèque (souvent "
                           "numpy) n'est pas à la bonne version : réinstalle pandas et numpy dans "
                           "« Mon ordinateur », puis relance DST.")
    return pd


# ------------------------------------------------------------------ réglages
FORMATS_DATE = {"JJ/MM/AAAA": "%d/%m/%Y", "JJ-MM-AAAA": "%d-%m-%Y", "JJ.MM.AAAA": "%d.%m.%Y",
                "JJ/MM/AA": "%d/%m/%y", "AAAA-MM-JJ": "%Y-%m-%d", "AAAA/MM/JJ": "%Y/%m/%d",
                "AAAAMMJJ": "%Y%m%d", "MM/JJ/AAAA": "%m/%d/%Y", "MM-JJ-AAAA": "%m-%d-%Y"}
# date avec heure = heure choisie + format de date choisi : (format de l'heure, heure avant ?)
FORMATS_HEURE = {"Date + HH:mm": ("%H:%M", False), "Date + HH:mm:ss": ("%H:%M:%S", False),
                 "HH:mm + Date": ("%H:%M", True), "HH:mm:ss + Date": ("%H:%M:%S", True)}
SEPARATEURS = {";": ";", ",": ",", "tabulation": "\t"}
CHOIX = {"format_date": FORMATS_DATE, "format_heure": FORMATS_HEURE,
         "separateur": SEPARATEURS, "decimale": {",": ",", ".": "."},
         "lecture_dates": {"jour d'abord": True, "mois d'abord": False},
         "description_r": {"aucune": 0, "titre": 1, "legere": 2, "complete": 3}}
PARAMETRES_DEFAUT = {"taille_max_go": 10, "format_date": "JJ/MM/AAAA",
                     "format_heure": "HH:mm + Date", "separateur": ";", "decimale": ",",
                     "lecture_dates": "jour d'abord", "optuna": True, "optuna_essais": 15,
                     "optuna_secondes": 60, "axes_max": 5, "gigo": True, "masquer_inutiles": True,
                     "signature_r": True, "forcer_graphiques": False, "graphiques_formes": False,
                     "cah_max_lignes": 5000,
                     "decimales_max": 4, "description_r": "legere",
                     "forcer_types": False, "types_techniques": False, "groupes_max": 12,
                     "tableau_defaut": "100"}


# --------------------------------------------------------------------- limites et seuils
# (clé, groupe, nom, explication, défaut, minimum, maximum, entier)
LIMITES = [
    ("seuil_na_pct", "Données", "Variable signalée au-delà de (% de valeurs vides)",
     "Une variable avec plus de valeurs vides est marquée d'un avertissement.", 25, 1, 100, True),
    ("perte_lignes_pct", "Analyses", "Avertir si une analyse écarte plus de (% des lignes)",
     "Les modèles et le clustering ignorent les lignes où une valeur manque : au-delà de cette "
     "part, un avertissement s'affiche avec les résultats.", 30, 1, 100, True),
    ("seuil_nombres_pct", "Données", "Variable lue comme des nombres à partir de (%)",
     "Part minimale de valeurs numériques pour qu'une variable soit proposée quantitative.",
     90, 50, 100, True),
    ("max_categories_num", "Données", "Modalités d'une qualitative codée en nombres (max)",
     "Une mesure qui prend plus de valeurs différentes n'est pas proposée comme qualitative.",
     50, 3, 1000, True),
    ("max_modalites", "Données", "Modalités d'une variable qualitative (max)",
     "Au-delà, la variable n'est plus proposée comme ordinale ou à remplacer, et les graphiques "
     "et modèles regroupent les plus rares.", 30, 5, 500, True),
    ("max_valeurs_remplacer", "Données", "Valeurs distinctes à remplacer ou regrouper (max)",
     "Au-delà, la variable n'est plus proposée dans « Remplacer des valeurs » "
     "(un identifiant n'a pas de valeurs à regrouper).", 200, 30, 5000, True),
    ("fusion_ecart_pct", "Données", "Fusion de variables : écart jugé trop grand (%)",
     "Quand on fusionne deux variables remplies sur les mêmes lignes, DST avertit si l'écart "
     "typique entre les deux dépasse ce pourcentage (la conversion d'unité est-elle faite ?).",
     20, 1, 100, True),
    ("fusion_facteur", "Données", "Fusion de variables : ordres de grandeur trop différents",
     "DST avertit si la valeur typique d'une variable est plus de ce nombre de fois celle de "
     "l'autre "
     "(par exemple des mètres face à des centimètres).", 3, 2, 1000, True),
    ("tableau_lignes_max", "Données", "Tableau : lignes affichées au maximum",
     "Au-delà, le tableau de la page Import n'affiche plus que ce nombre de lignes à la fois "
     "(un navigateur ralentit avec trop de cellules).", 2000, 100, 20000, True),
    ("empilement_min_pct", "Données", "Empiler deux fichiers à partir de (% de colonnes communes)",
     "Quand on ajoute un fichier : si au moins cette part des variables a le même nom des deux "
     "côtés, "
     "DST propose d'empiler les lignes ; sinon il propose une jointure.", 80, 50, 100, True),
    ("proximite_ecriture_pct", "Données", "Deux écritures « proches » à partir de (%)",
     "Ressemblance minimale pour que « Regrouper les écritures proches » rapproche une faute de "
     "frappe (Tyrannnosaurus) d'une valeur bien plus fréquente (Tyrannosaurus).", 85, 70, 99, True),
    ("similarite_min_pct", "Données", "Deux variables « se ressemblent » à partir de (%)",
     "Part de lignes ayant la même valeur dans les deux variables (Vérification).", 90, 50, 100,
     True),
    ("lignes_partiel", "Données", "Lecture partielle au-delà de (lignes)",
     "Un fichier plus grand est analysé sur ses premières lignes seulement.", 200000, 1000,
     10000000, True),
    ("seuil_alpha", "Analyses", "Seuil de significativité α",
     "Un test est dit significatif quand sa p-value est sous ce seuil.", 0.05, 0.001, 0.2, False),
    ("max_barres", "Analyses", "Barres affichées au maximum (Univariée)",
     "Au-delà, les valeurs les plus rares sont regroupées.", 100, 10, 1000, True),
    ("min_lignes_bivarie", "Analyses", "Lignes minimum pour comparer deux variables",
     "En dessous, l'analyse Bivariée refuse de calculer.", 8, 3, 1000, True),
    ("gros_groupe", "Analyses", "Groupe « gros » à partir de (lignes)",
     "Un test de moyennes résiste mieux à une forme non normale quand les groupes sont gros.",
     100, 20, 10000, True),
    ("max_variables_multiples", "Analyses", "Variables des tests multiples (max)",
     "Nombre maximal de variables comparées deux à deux.", 12, 3, 60, True),
    ("max_var_corr", "Analyses", "Variables de la matrice de corrélations (max)",
     "Au-delà, la matrice devient illisible.", 40, 5, 200, True),
    ("seuil_corr_forte", "Analyses", "Corrélation dite forte à partir de |r| =",
     "Seuil des mises en évidence de la matrice de corrélations.", 0.7, 0.3, 0.99, False),
    ("min_points_serie", "Analyses", "Points minimum d'une série temporelle",
     "En dessous, la décomposition et la prévision n'ont pas de sens.", 12, 6, 1000, True),
    ("max_points_serie", "Analyses", "Points d'une série avant regroupement",
     "Au-delà, la période est agrandie (jours, semaines, mois...).", 2000, 100, 100000, True),
    ("max_points_carte", "Analyses", "Points affichés sur la carte (max)",
     "Au-delà, la carte tire des points au hasard (toujours les mêmes) pour rester fluide.",
     5000, 200, 100000, True),
    ("max_modalites_carte", "Analyses", "Couleurs distinctes de la carte (max)",
     "Au-delà, les modalités les plus rares sont regroupées dans « Autres ».", 12, 3, 12, True),
    ("max_acf", "Analyses", "Décalages de l'autocorrélation (max)",
     "Nombre de décalages calculés pour les courbes d'autocorrélation.", 40, 10, 500, True),
    ("min_lignes_clustering", "Analyses", "Lignes minimum du clustering",
     "En dessous, K-means refuse de calculer.", 20, 5, 1000, True),
    ("k_max", "Analyses", "Nombre de groupes essayés au maximum (K-means, CAH)",
     "Les courbes de silhouette et du coude vont de 2 à cette valeur.", 10, 3, 30, True),
    ("max_silhouette", "Analyses", "Lignes de la silhouette (max)",
     "Au-delà, la silhouette est calculée sur un tirage (même graine).", 3000, 200, 50000, True),
    ("seuil_silhouette", "Analyses", "Silhouette « faible » en dessous de",
     "Sous ce seuil, DST avertit que les groupes se chevauchent.", 0.25, 0.05, 0.9, False),
    ("points_max", "Analyses", "Points dessinés dans un nuage (max)",
     "Au-delà, le nuage montre un tirage ; les calculs utilisent toutes les lignes.", 1000, 100,
     20000, True),
    ("tsne_max", "Analyses", "Lignes utilisées par le t-SNE (max)",
     "Le t-SNE devient lent sur beaucoup de lignes : au-delà, il travaille sur un tirage au hasard "
     "(même graine).", 4000, 200, 20000, True),
    ("bootstrap_n", "Analyses", "Rééchantillonnages pour les intervalles de confiance",
     "Nombre de tirages avec remise qui servent à encadrer d et r (plus il y en a, "
     "plus l'encadrement est stable, mais plus le calcul est long).", 1000, 200, 10000, True),
    ("seuil_fuite", "Modèles", "Alerte « fuite de données » à partir de",
     "Corrélation (valeur absolue) ou pureté entre une variable et la cible.", 0.98, 0.5, 1.0,
     False),
    ("seuil_copie", "Modèles", "Alerte « tricher » (copie de la cible) à partir de",
     "Corrélation des rangs au-delà de laquelle une variable est considérée comme une copie de "
     "la cible (même valeur dans une autre unité) ; en dessous, simple lien très fort.", 0.995,
     0.9, 1.0, False),
    ("min_lignes_modele", "Modèles", "Lignes complètes minimum pour un modèle",
     "En dessous, un modèle refuse de s'entraîner.", 30, 10, 10000, True),
    ("max_classes", "Modèles", "Classes de la cible (max)",
     "Une cible avec plus de valeurs différentes n'est pas une classification.", 50, 3, 500, True),
    ("min_par_classe", "Modèles", "Lignes minimum par classe",
     "Chaque classe doit pouvoir être répartie entre entraînement, validation et test.", 5, 3,
     500, True),
    ("plis", "Modèles", "Plis de validation croisée",
     "Nombre de plis pour choisir Ridge, Lasso et pour les prédictions hors-plis.", 5, 3, 20,
     True),
    ("patience_reseau", "Modèles", "Patience du réseau de régression (passages)",
     "Le réseau s'arrête quand la validation n'a pas progressé pendant ce nombre de passages.",
     25, 3, 500, True),
    ("part_validation_pct", "Modèles", "Part de validation du réseau de régression (%)",
     "Part de l'entraînement qui sert à arrêter le réseau.", 15, 5, 40, True),
    ("historique_max", "Système", "Entraînements gardés dans l'historique",
     "Pour chaque modèle, nombre d'anciens résultats conservés.", 20, 1, 200, True),
    ("conserve_jours", "Système", "Durée de conservation des journaux (jours)",
     "Les opérations plus anciennes sont supprimées.", 30, 1, 3650, True),
    ("conserve_max", "Système", "Opérations gardées dans le journal (max)",
     "Au-delà, les plus anciennes sont supprimées.", 100, 10, 10000, True),
    ("max_blocs", "Système", "Blocs d'un export R (max)",
     "Nombre maximal d'analyses assemblées dans un même script.", 300, 10, 5000, True),
    ("texte_mot_long", "Texte", "Mot « long » à partir de (lettres)",
     "Sert à la part de mots longs, un indice de lecture plus ou moins dense.", 7, 4, 20, True),
    ("texte_phrase_courte", "Texte", "Phrase « courte » jusqu'à (mots)",
     "Sert à la part de phrases courtes.", 5, 1, 30, True),
    ("texte_phrase_longue", "Texte", "Phrase « longue » à partir de (mots)",
     "Sert à la part de phrases longues.", 25, 10, 200, True),
    ("texte_fenetre_mattr", "Texte", "Fenêtre du vocabulaire glissant (mots)",
     "Taille de la fenêtre qui glisse sur le texte pour mesurer la richesse du vocabulaire "
     "sans dépendre de la longueur du texte. Les textes plus courts que la fenêtre "
     "reçoivent leur TTR simple.", 50, 10, 1000, True),
    ("texte_max_caracteres", "Texte", "Longueur d'un texte analysé (caractères, max)",
     "Un texte plus long est coupé (pour protéger la mémoire de l'ordinateur).",
     30000, 1000, 1000000, True),
    ("texte_min_textes", "Texte", "Nombre minimal de textes à analyser",
     "En dessous, les statistiques n'auraient pas de sens.", 5, 2, 1000, True),
    ("texte_mots_min", "Texte", "Mots en moyenne pour proposer une variable",
     "Les variables de texte plus courtes (codes, identifiants, un mot par ligne) ne sont pas "
     "proposées : il n'y a rien à lire.", 3, 1, 100, True),
    ("texte_lignes_tableau", "Texte", "Textes montrés dans le tableau (max)",
     "Le téléchargement CSV contient toujours tous les textes.", 200, 10, 5000, True),
    ("texte_mots_affiches", "Texte", "Mots affichés dans les classements",
     "Mots fréquents, expressions et mots typiques d'un groupe.", 30, 5, 200, True),
    ("texte_min_groupe", "Texte", "Textes minimum par groupe pour comparer",
     "Un groupe plus petit est ignoré dans la comparaison.", 5, 2, 1000, True),
    ("texte_freq_min", "Texte", "Fréquence minimale d'un mot « typique »",
     "Un mot vu moins souvent n'est pas jugé caractéristique d'un groupe.", 3, 1, 1000, True),
]
LIMITES_DEFAUT = {c[0]: c[4] for c in LIMITES}
PARAMETRES_DEFAUT.update(LIMITES_DEFAUT)


def limite(cle):
    """Valeur actuelle d'une limite ou d'un seuil (modifiable dans les Paramètres)."""
    return lire_config()[cle]


# ----------------------------------------------------------------- découpage des données
DECOUPAGE_FICHIER = ESPACE / "decoupage.json"
DECOUPAGE_DEFAUT = {"mode": "tt", "test": 0.20, "val": 0.15, "graine": 123}


def _decoupage_brut():
    try:
        lu = json.loads(DECOUPAGE_FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lu = {}
    return {**DECOUPAGE_DEFAUT, **{k: v for k, v in lu.items() if k in DECOUPAGE_DEFAUT}}


def lire_decoupage():
    """Découpage du projet, le même pour tous les modèles : mode « tt » (entraînement + test)
    ou « tvt » (avec validation), parts de test et de validation, graine du tirage.

    Renvoie aussi les parts réellement utilisées (`train`, `val`, `test`, qui font 1)."""
    d = _decoupage_brut()
    val = d["val"] if d["mode"] == "tvt" else 0.0
    return {**d, "val": val, "train": round(1 - d["test"] - val, 4)}


def graine():
    return lire_decoupage()["graine"]


def ecrire_decoupage(corps):
    d = _decoupage_brut()
    mode = corps.get("mode", d["mode"])
    if mode not in ("tt", "tvt"):
        raise ErreurImport("Choisis « entraînement + test » ou « avec validation ».")
    test = _nombre(corps.get("test", d["test"] * 100), "La part de test (%)", 5, 50) / 100
    val = _nombre(corps.get("val", d["val"] * 100), "La part de validation (%)", 5, 40) / 100
    graine_ = int(_nombre(corps.get("graine", d["graine"]), "La graine", 0, 999999))
    if 1 - test - (val if mode == "tvt" else 0) < 0.4:
        raise ErreurImport("Il faut garder au moins 40 % des lignes pour l'entraînement.")
    ESPACE.mkdir(parents=True, exist_ok=True)
    DECOUPAGE_FICHIER.write_text(json.dumps(
        {"mode": mode, "test": test, "val": val, "graine": graine_}), encoding="utf-8")
    return lire_decoupage()


def lire_config():
    """Paramètres de l'utilisateur, complétés par les valeurs par défaut."""
    try:
        lus = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lus = {}
    config = {**PARAMETRES_DEFAUT, **{k: v for k, v in lus.items() if k in PARAMETRES_DEFAUT}}
    for cle, options in CHOIX.items():      # une valeur qui n'existe plus (ancienne version) repart
        if config[cle] not in options:      # de la valeur par défaut
            config[cle] = PARAMETRES_DEFAUT[cle]
    return config


def taille_tableau(texte):
    """Taille du tableau (page Import) : « 100 » lignes ou « 15 % » des lignes.
    Renvoie (nombre, est un pourcentage, texte normalisé) ; refuse ce qui n'a pas de sens."""
    brut = str(texte).strip().replace(" ", "").replace("\u202f", "").replace(",", ".")
    pct = brut.endswith("%")
    try:
        v = float(brut.rstrip("%"))
    except ValueError:
        raise ErreurImport("Écris un nombre de lignes (100) ou un pourcentage (15 %).")
    if pct and not 0 < v <= 100:
        raise ErreurImport("Un pourcentage de lignes est compris entre 0 et 100.")
    if not pct and not 1 <= v <= limite("tableau_lignes_max"):
        raise ErreurImport("Un nombre de lignes est compris entre 1 et "
                           f"{limite('tableau_lignes_max')} (réglable dans « Limites et seuils »).")
    v = round(v, 2) if pct else int(v)
    return v, pct, (f"{v:g} %" if pct else str(v))


def _nombre(valeur, nom, bas, haut):
    try:
        v = float(valeur)
    except (TypeError, ValueError):
        raise ErreurImport(f"« {nom} » doit être un nombre.")
    if not bas <= v <= haut:
        raise ErreurImport(f"« {nom} » doit être compris entre {bas} et {haut}.")
    return v


def ecrire_config(corps):
    """Enregistre les paramètres reçus (les autres restent inchangés) après vérification."""
    actuel = lire_config()
    for cle, valeur in corps.items():
        if cle not in PARAMETRES_DEFAUT:
            continue
        if cle in CHOIX:
            if valeur not in CHOIX[cle]:
                raise ErreurImport(f"Valeur inconnue pour « {cle} » : {valeur}.")
        elif cle == "taille_max_go":
            valeur = _nombre(valeur, "Taille maximale (Go)", 0.01, 1000)
        elif cle == "optuna_essais":
            valeur = int(_nombre(valeur, "Essais Optuna", 2, 100))
        elif cle == "axes_max":
            valeur = int(_nombre(valeur, "Nombre d'axes", 2, 50))
        elif cle == "tableau_defaut":
            valeur = taille_tableau(valeur)[2]
        elif cle == "groupes_max":
            valeur = int(_nombre(valeur, "Nombre de groupes comparés", 3, 100))
        elif cle in LIMITES_DEFAUT:
            _, _, nom, _, _, mini, maxi, entier = next(c for c in LIMITES if c[0] == cle)
            valeur = _nombre(valeur, nom, mini, maxi)
            valeur = int(valeur) if entier else float(valeur)
        elif cle == "decimales_max":
            valeur = int(_nombre(valeur, "Décimales affichées", 1, 8))
        elif cle == "cah_max_lignes":
            valeur = int(_nombre(valeur, "Lignes maximum de la CAH", 100, 50000))
        elif cle == "optuna_secondes":
            valeur = int(_nombre(valeur, "Temps Optuna (secondes)", 5, 3600))
        else:
            valeur = bool(valeur)
        actuel[cle] = valeur
    ESPACE.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(actuel), encoding="utf-8")
    return actuel


def taille_max_octets():
    return int(float(lire_config().get("taille_max_go", 10)) * 1e9)
