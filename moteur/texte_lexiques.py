"""Listes de mots de l'analyse de texte (français) : connecteurs, nuances, intensité…

Ces listes sont des POINTS DE DÉPART : chacune se modifie dans la page « Analyse de texte »
(les changements sont gardés dans le projet). Une expression de plusieurs mots est comptée
telle quelle ; les majuscules et les apostrophes typographiques n'ont pas d'importance.
"""
import json
import re

import reglages as prefs
from reglages import ErreurImport

DOSSIER = prefs.ESPACE / "texte"
FICHIER = DOSSIER / "lexiques.json"

# id -> (nom, ce que ça mesure, expressions)
LISTES = {
    "addition": ("Ajouter une idée", "Connecteurs qui prolongent le propos.",
                 ["de plus", "en outre", "par ailleurs", "également", "aussi", "ainsi que",
                  "de surcroît", "en plus"]),
    "opposition": ("S'opposer, nuancer", "Connecteurs qui contredisent ou limitent ce qui précède.",
                   ["cependant", "toutefois", "néanmoins", "en revanche", "pourtant", "mais",
                    "or", "tandis que", "alors que", "certes", "malgré"]),
    "cause": ("Expliquer, conclure", "Connecteurs de cause et de conséquence.",
              ["en effet", "car", "puisque", "par conséquent", "donc", "ainsi", "c'est pourquoi",
               "parce que", "grâce à", "du coup"]),
    "ordre": ("Organiser le discours", "Marqueurs d'ordre et de conclusion.",
              ["tout d'abord", "d'abord", "ensuite", "enfin", "dans un premier temps",
               "en premier lieu", "en conclusion", "en définitive", "en résumé", "finalement",
               "pour finir", "en somme"]),
    "nuance": ("Prudence et nuances", "Le locuteur se garde de trancher.",
               ["peut-être", "sans doute", "probablement", "éventuellement", "il se peut",
                "il est possible", "il semble", "semble-t-il", "en quelque sorte",
                "dans une certaine mesure", "relativement", "plutôt", "à peu près", "un peu"]),
    "intensite": ("Intensité", "Mots qui renforcent ce qui est dit.",
                  ["très", "particulièrement", "extrêmement", "vraiment", "fortement",
                   "tellement", "hautement", "incroyablement", "remarquablement", "totalement",
                   "absolument", "complètement", "énormément", "trop"]),
    "quantite": ("Quantité floue", "Quantificateurs sans chiffre précis.",
                 ["chaque", "plusieurs", "nombreux", "nombreuses", "certains", "certaines",
                  "quelques", "divers", "diverses", "différents", "différentes", "tous", "toutes",
                  "aucun", "aucune", "beaucoup", "peu"]),
    "certitude": ("Certitude", "Le locuteur affirme sans réserve.",
                  ["évidemment", "bien sûr", "clairement", "sans aucun doute", "il est clair",
                   "certainement", "forcément", "toujours", "jamais", "obligatoirement",
                   "incontestablement"]),
    "critiquees": ("Tournures critiquées", "Fautes ou usages que les puristes reprennent.",
                   ["malgré que", "pallier à", "voire même", "au jour d'aujourd'hui",
                    "se rappeler de", "quand à", "après que il", "comme même"]),
}


def normaliser(texte):
    return re.sub(r"\s+", " ", texte.replace("’", "'").strip().lower())


def lues():
    """Les listes actuelles : celles de DST, remplacées par celles que l'utilisateur a changées."""
    perso = {}
    if FICHIER.exists():
        try:
            perso = json.loads(FICHIER.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            perso = {}
    res = []
    for cle, (nom, aide, defaut) in LISTES.items():
        modifiee = cle in perso
        res.append({"id": cle, "nom": nom, "aide": aide, "modifiee": modifiee,
                    "mots": perso[cle] if modifiee else defaut})
    return res


def expressions(mots):
    """Nettoie une liste saisie à la main : minuscules, sans doublon, sans ligne vide."""
    vus, res = set(), []
    for m in mots:
        m = normaliser(str(m))
        if m and m not in vus:
            vus.add(m)
            res.append(m)
    return res


def enregistrer(cle, mots):
    """Change la liste `cle` ; `mots` vide ou None remet la liste d'origine."""
    if cle not in LISTES:
        raise ErreurImport("Cette liste de mots n'existe pas.")
    perso = {}
    if FICHIER.exists():
        perso = json.loads(FICHIER.read_text(encoding="utf-8"))
    propres = expressions(mots or [])
    if propres:
        perso[cle] = propres
    else:
        perso.pop(cle, None)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    FICHIER.write_text(json.dumps(perso, ensure_ascii=False, indent=1), encoding="utf-8")
    return lues()


def motif(mots):
    """L'expression régulière qui retrouve n'importe quel mot ou expression de la liste."""
    propres = sorted((re.escape(normaliser(m)) for m in mots if normaliser(m)), key=len,
                     reverse=True)
    if not propres:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(propres) + r")(?!\w)")
