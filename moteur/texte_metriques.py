"""Les mesures de l'analyse de texte : ce qu'on calcule, avec quoi, et comment le lire.

Trois natures de mesures :
  * « taux »   : un comptage rapporté à la longueur du texte (« virgules pour 1 000 mots »).
                 On le garde ici « pour 1 mot » : la page le multiplie par le diviseur choisi ;
  * « part »   : une proportion entre 0 et 1 (« part des mots qui sont des verbes ») ;
  * « valeur » : un nombre qui se lit tel quel (« mots par phrase »).
"""
import math
import re
import statistics
from collections import Counter

import numpy as np

import reglages as prefs
import texte_lexiques as lexiques

lim = prefs.limite

# (identifiant, libellé, nature, ce que ça mesure)
TAILLE = [
    ("caracteres", "Caractères", "valeur", "Longueur du texte, espaces compris."),
    ("mots", "Mots", "valeur",
     "Nombre de mots repérés par spaCy (« l'enfant » compte pour 2)."),
    ("phrases", "Phrases", "valeur", "Nombre de phrases."),
    ("paragraphes", "Paragraphes", "valeur", "Blocs séparés par une ligne vide."),
    ("mots_par_phrase", "Mots par phrase", "valeur",
     "Longueur moyenne d'une phrase : de longues phrases demandent plus d'effort au lecteur."),
    ("ecart_phrases", "Écart-type des phrases", "valeur",
     "À quel point la longueur des phrases varie (0 = toutes pareilles)."),
    ("phrase_max", "Plus longue phrase", "valeur", "Nombre de mots de la phrase la plus longue."),
    ("lettres_par_mot", "Lettres par mot", "valeur", "Longueur moyenne d'un mot."),
    ("mots_longs", "Mots longs", "part", "Part des mots d'au moins N lettres (N est réglable)."),
    ("phrases_courtes", "Phrases courtes", "part", "Part des phrases très brèves."),
    ("phrases_longues", "Phrases longues", "part", "Part des phrases très étirées."),
    ("rafales", "Irrégularité des phrases", "valeur",
     "(σ − μ) / (σ + μ) sur la longueur des phrases : −1 = toutes pareilles, 0 = hasard, "
     "+1 = alternance de très courtes et de très longues."),
]
VOCABULAIRE = [
    ("ttr", "Richesse (TTR)", "valeur",
     "Mots différents ÷ mots. Baisse quand le texte s'allonge : compare des textes de longueur "
     "proche, ou utilise le vocabulaire glissant."),
    ("mattr", "Richesse glissante (MATTR)", "valeur",
     "Même idée, mesurée sur des fenêtres de N mots qui glissent : peu sensible à la longueur, "
     "à condition que les textes soient plus longs que la fenêtre (réglable dans Paramètres)."),
    ("mtld", "Richesse (MTLD)", "valeur",
     "Longueur moyenne d'une suite de mots qui garde une richesse (TTR) de 0,72. Reste stable "
     "quand le texte s'allonge : bonne mesure pour comparer des textes de longueurs différentes."),
    ("guiraud", "Indice de Guiraud", "valeur",
     "Mots différents ÷ √(mots). Plus haut = plus riche."),
    ("hapax", "Mots uniques", "part", "Part des mots qui n'apparaissent qu'une seule fois."),
    ("repetitions", "Expressions répétées", "part",
     "Part des couples de mots consécutifs qui reviennent dans le texte."),
    ("mots_vides", "Mots-outils", "part",
     "Part des petits mots grammaticaux (le, de, que, à…) : empreinte discrète du style."),
]
POS_TAUX = [("noms", "Noms", "NOUN"), ("propres", "Noms propres", "PROPN"),
            ("verbes", "Verbes", "VERB"), ("auxiliaires", "Auxiliaires (être, avoir)", "AUX"),
            ("adjectifs", "Adjectifs", "ADJ"), ("adverbes", "Adverbes", "ADV"),
            ("pronoms", "Pronoms", "PRON"), ("determinants", "Déterminants", "DET"),
            ("prepositions", "Prépositions", "ADP"), ("nombres", "Nombres", "NUM"),
            ("interjections", "Interjections", "INTJ")]
GRAMMAIRE = [(i, n, "taux", f"Combien de mots sont de nature « {n.lower()} ».")
             for i, n, _ in POS_TAUX] + [
    ("conjonctions", "Conjonctions", "taux", "Mots qui relient (et, mais, que, parce que…)."),
    ("densite_lexicale", "Densité lexicale", "part",
     "Part des mots « pleins » (noms, verbes, adjectifs, adverbes) : un texte dense en dit "
     "beaucoup en peu de mots."),
    ("nom_verbe", "Noms par verbe", "valeur",
     "Un texte nominal (administratif, scientifique) a beaucoup de noms par verbe."),
    ("adjectif_nom", "Adjectifs par nom", "valeur", "Un texte descriptif en compte davantage."),
    ("present", "Verbes au présent", "taux", "Le présent ancre le texte dans le moment."),
    ("passe", "Verbes au passé", "taux", "Participes passés et passé simple."),
    ("imparfait", "Verbes à l'imparfait", "taux", "Temps du décor et des habitudes."),
    ("futur", "Verbes au futur", "taux", "Projets, promesses, prévisions."),
    ("subjonctif", "Subjonctif", "taux", "Mode du souhait, du doute, de l'obligation."),
    ("conditionnel", "Conditionnel", "taux", "Mode de l'hypothèse."),
    ("imperatif", "Impératif", "taux", "Ordres et consignes."),
    ("passif", "Voix passive", "taux",
     "« Le chat est mangé » : celui qui agit passe au second plan."),
    ("negation", "Mots de négation", "taux", "ne, pas, jamais, rien, aucun…"),
    ("personne1", "Je / nous", "taux",
     "Pronoms de première personne : le locuteur se met en scène."),
    ("personne2", "Tu / vous", "taux",
     "Pronoms de deuxième personne : le locuteur s'adresse à l'autre."),
]
ENTITES = [("entites", "Noms propres reconnus", "taux", "Personnes, lieux et organisations."),
           ("personnes", "Personnes", "taux", "Prénoms, noms de personnes."),
           ("lieux", "Lieux", "taux", "Villes, pays, régions…"),
           ("organisations", "Organisations", "taux", "Entreprises, institutions.")]
LISIBILITE = [
    ("syllabes_par_mot", "Syllabes par mot", "valeur",
     "Estimation : les mots courts se lisent vite."),
    ("lix", "Indice LIX", "valeur",
     "Mots par phrase + 100 × part des mots longs. Moins de 30 : très facile ; plus de 55 : très "
     "difficile."),
    ("lisibilite", "Facilité de lecture", "valeur",
     "Formule de Kandel et Moles (français) ou de Flesch (anglais) : 100 = très facile, "
     "0 = très difficile. Les syllabes sont estimées, donc le résultat est approximatif."),
]
PONCTUATION = [
    ("virgules", "Virgules", "taux", "Phrases construites en plusieurs temps."),
    ("points_virgules", "Points-virgules", "taux", "Ponctuation soignée, plutôt écrite."),
    ("deux_points", "Deux-points", "taux", "Annonce, explication, énumération."),
    ("tirets", "Tirets longs", "taux", "Incises et dialogues (— et –)."),
    ("exclamations", "Points d'exclamation", "taux", "Émotion, emphase."),
    ("interrogations", "Points d'interrogation", "taux", "Questions."),
    ("suspension", "Points de suspension", "taux", "Phrases laissées ouvertes."),
    ("guillemets", "Guillemets", "taux", "Citations, mots mis à distance."),
    ("parentheses", "Parenthèses", "taux", "Précisions glissées au passage."),
    ("majuscules", "Lettres majuscules", "part", "Part des lettres en majuscule."),
    ("mots_majuscules", "Mots TOUT EN MAJUSCULES", "taux", "Cris, sigles, titres."),
    ("chiffres", "Nombres en chiffres", "taux", "Données chiffrées dans le texte."),
    ("emojis", "Émojis", "taux", "Registre informel."),
    ("liens", "Adresses web", "taux", "Liens http ou www."),
    ("mentions", "Mentions et #hashtags", "taux", "Écriture des réseaux sociaux."),
    ("puces", "Lignes à puces", "taux", "Texte structuré en listes."),
]
RE_PONCT = {
    "virgules": re.compile(r","), "points_virgules": re.compile(r";"),
    "deux_points": re.compile(r":"), "tirets": re.compile(r"[—–]"),
    "exclamations": re.compile(r"!"), "interrogations": re.compile(r"\?"),
    "suspension": re.compile(r"…|\.{3}"), "guillemets": re.compile(r"[«»“”\"]"),
    "parentheses": re.compile(r"\("), "mots_majuscules": re.compile(r"\b[A-ZÀ-ÖØ-Þ]{2,}\b"),
    "chiffres": re.compile(r"\d+(?:[.,]\d+)?"),
    "emojis": re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]"),
    "liens": re.compile(r"https?://\S+|www\.\S+"), "mentions": re.compile(r"(?<!\w)[@#]\w+"),
    "puces": re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+", re.M)}


def famille_style():
    """Les mesures « style » : une par liste de mots (les listes peuvent avoir été modifiées)."""
    return [(f"style_{li['id']}", li["nom"], "taux", li["aide"]) for li in lexiques.lues()]


def familles():
    """[{id, nom, aide, entites, metriques:[{id, nom, nature, aide}]}] dans l'ordre."""
    base = [
        ("taille", "Taille et structure", "Combien de texte, et comment il est découpé.", TAILLE),
        ("vocabulaire", "Richesse du vocabulaire", "Un texte répétitif ou varié ?", VOCABULAIRE),
        ("grammaire", "Grammaire", "La nature des mots, les temps, les personnes.", GRAMMAIRE),
        ("entites", "Noms propres", "Personnes, lieux et organisations reconnus.", ENTITES),
        ("ponctuation", "Ponctuation et typographie",
         "Le rythme du texte et ses habitudes d'écriture.", None),
        ("lisibilite", "Lisibilité", "Le texte est-il facile à lire ?", LISIBILITE),
        ("style", "Style : listes de mots",
         "Connecteurs, nuances, intensité… comptés à partir de listes que tu peux modifier.",
         None)]
    res = []
    for ident, nom, aide, mesures in base:
        if ident == "ponctuation":
            mesures = PONCTUATION
        elif ident == "style":
            mesures = famille_style()
        res.append({"id": ident, "nom": nom, "aide": aide, "entites": ident == "entites",
                    "metriques": [{"id": i, "nom": n, "nature": nat, "aide": a}
                                  for i, n, nat, a in mesures]})
    return res


# ------------------------------------------------------------------ à partir des fiches
def _burstiness(longueurs):
    if len(longueurs) < 2:
        return None
    mu, sd = statistics.mean(longueurs), statistics.pstdev(longueurs)
    return (sd - mu) / (sd + mu) if sd + mu else 0.0


def _mattr(lemmes, fenetre):
    if not lemmes:
        return None
    if len(lemmes) <= fenetre:
        return len(set(lemmes)) / len(lemmes)
    comptes, distincts, total = {}, 0, 0
    for i, m in enumerate(lemmes):
        comptes[m] = comptes.get(m, 0) + 1
        distincts += comptes[m] == 1
        if i >= fenetre:
            sortant = lemmes[i - fenetre]
            comptes[sortant] -= 1
            distincts -= comptes[sortant] == 0
        if i >= fenetre - 1:
            total += distincts
    return total / (fenetre * (len(lemmes) - fenetre + 1))


def _mtld_sens(lemmes, seuil=0.72):
    """Nombre de « facteurs » : suites de mots dont la richesse (TTR) descend jusqu'au seuil."""
    facteurs, vus, n = 0.0, set(), 0
    for m in lemmes:
        vus.add(m)
        n += 1
        if len(vus) / n <= seuil:
            facteurs += 1
            vus, n = set(), 0
    if n:
        facteurs += (1 - len(vus) / n) / (1 - seuil)
    return facteurs


def _mtld(lemmes, seuil=0.72):
    """MTLD (McCarthy et Jarvis) : moyenne de la lecture avant et de la lecture arrière."""
    if len(lemmes) < 10:
        return None
    avant, arriere = _mtld_sens(lemmes, seuil), _mtld_sens(lemmes[::-1], seuil)
    if not avant or not arriere:
        return None
    return (len(lemmes) / avant + len(lemmes) / arriere) / 2


def _rapport(a, b):
    return a / b if b else None


def mesures_fiche(f, vocab, langue, entites):
    """Les mesures d'un texte calculables depuis sa fiche : {id: valeur}. Les « taux » sont
    ici par mot ; la page les met à l'échelle du diviseur choisi."""
    n, ph = f["n"], f["phrases"]
    if not n:
        return {}
    lemmes = [vocab[i][0] for i in f["seq"]]
    types = len(set(lemmes))
    uniques = sum(1 for v in Counter(lemmes).values() if v == 1)
    paires = list(zip(lemmes, lemmes[1:]))
    pos, tr, ent = f["pos"], f["traits"], f["ent"]
    longs = sum(c for lg, c in f["lg"].items() if lg >= lim('texte_mot_long'))
    asl, asw = n / len(ph), f["syll"] / n
    plein = sum(pos.get(p, 0) for p in ("NOUN", "PROPN", "VERB", "ADJ", "ADV"))
    res = {"caracteres": f["caracteres"], "mots": n, "phrases": len(ph),
           "paragraphes": f["paragraphes"], "mots_par_phrase": asl,
           "ecart_phrases": statistics.pstdev(ph) if len(ph) > 1 else 0.0,
           "phrase_max": max(ph), "lettres_par_mot": f["lettres"] / n, "mots_longs": longs / n,
           "phrases_courtes": sum(p <= lim('texte_phrase_courte') for p in ph) / len(ph),
           "phrases_longues": sum(p >= lim('texte_phrase_longue') for p in ph) / len(ph),
           "rafales": _burstiness(ph), "ttr": types / n,
           "mattr": _mattr(lemmes, lim('texte_fenetre_mattr')), "mtld": _mtld(lemmes),
           "guiraud": types / math.sqrt(n),
           "hapax": uniques / n,
           "repetitions": _rapport(len(paires) - len(set(paires)), len(paires)),
           "mots_vides": sum(vocab[i][2] for i in f["seq"]) / n,
           "conjonctions": (pos.get("CCONJ", 0) + pos.get("SCONJ", 0)) / n,
           "densite_lexicale": plein / n, "nom_verbe": _rapport(pos.get("NOUN", 0),
                                                                  pos.get("VERB", 0)),
           "adjectif_nom": _rapport(pos.get("ADJ", 0), pos.get("NOUN", 0)),
           "syllabes_par_mot": asw,
           "lix": asl + 100 * longs / n,
           "lisibilite": (207 - 1.015 * asl - 73.6 * asw) if langue == "fr"
           else (206.835 - 1.015 * asl - 84.6 * asw) if langue == "en" else None}
    for ident, _, code in POS_TAUX:
        res[ident] = pos.get(code, 0) / n
    for ident in ("present", "passe", "imparfait", "futur", "subjonctif", "conditionnel",
                  "imperatif", "passif", "negation", "personne1", "personne2"):
        res[ident] = tr.get(ident, 0) / n
    if langue not in ("fr", "en"):
        res["negation"] = None      # pas de liste de mots de négation pour cette langue
    if entites:
        res["entites"] = sum(ent.values()) / n
        for ident in ("personnes", "lieux", "organisations"):
            res[ident] = ent.get(ident, 0) / n
    return res


# ------------------------------------------------------------------ à partir du texte brut
def mesures_brutes(textes, mots, listes, perso):
    """{id: [valeur par texte]} : ponctuation, listes de mots et listes personnelles.
    `mots` : nombre de mots de chaque texte (None pour un texte vide)."""
    motifs = {f"style_{li['id']}": lexiques.motif(li["mots"]) for li in listes}
    motifs.update({p["id"]: lexiques.motif(p["mots"]) for p in perso})
    res = {k: [] for k in [*RE_PONCT, "majuscules", *motifs]}
    for t, n in zip(textes, mots):
        if not t or not n:
            for k in res:
                res[k].append(None)
            continue
        bas = lexiques.normaliser(t)
        for k, motif in RE_PONCT.items():
            res[k].append(len(motif.findall(t)) / n)
        lettres = [c for c in t if c.isalpha()]
        res["majuscules"].append(sum(c.isupper() for c in lettres) / len(lettres)
                                 if lettres else None)
        for k, motif in motifs.items():
            res[k].append(len(motif.findall(bas)) / n if motif else 0.0)
    return res


# ------------------------------------------------------------------ résumé d'une mesure
def resume(valeurs, classes=20):
    """Statistiques d'une mesure (None ignorés) et histogramme ; None si rien à résumer."""
    v = np.array([x for x in valeurs if x is not None], dtype=float)
    if not len(v):
        return None
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    comptes, bornes = np.histogram(v, bins=min(classes, max(1, len(np.unique(v)))))
    return {"n": int(len(v)), "moyenne": float(v.mean()), "mediane": float(med),
            "ecart": float(v.std(ddof=1)) if len(v) > 1 else 0.0, "min": float(v.min()),
            "max": float(v.max()), "q1": float(q1), "q3": float(q3),
            "hist": {"comptes": comptes.tolist(), "bornes": bornes.tolist()}}
